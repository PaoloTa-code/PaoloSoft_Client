"""Modulo `ui/settings/scheduler_widget.py` dedicato a scheduler widget grafico (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import importlib.util
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from PyQt6.QtCore import Qt, QTime
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QApplication,
    QFileDialog,
    QMessageBox,
    QTableWidgetItem,
    QWidget,
)

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import get_active_server_profile, is_http_thin_client
from core.config import get_service_endpoint
from core.paths import app_dir
from core.win32_session import get_desktop_session_state
from microservices.clients import (
    CoreApiClient,
    MessagingServiceClient,
    PmsServiceClient,
)
from ui.shell.async_runner import BackgroundTask, TaskManager, stop_background_task
from .scheduler_editor_panel import build_scheduler_widget_ui

logger = logging.getLogger(__name__)

def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza la presenza di `services.scheduler` escludendo cartelle vuote/namespace (`_has_module_spec`).

    Args:
        module_name (str): Nome del modulo da verificare.

    Returns:
        bool: `True` se disponibile come modulo reale (non namespace package residuo) nel runtime corrente.
    """
    try:
        spec = importlib.util.find_spec(module_name)
        return spec is not None and bool(getattr(spec, "origin", None))
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


_HAS_SCHEDULER = _has_module_spec("services.scheduler")
SYSTEM_REPORT_JOB_KEYS: frozenset[str] = frozenset({"options.check_expired", "db.backup"})


@dataclass
class ScheduledTaskSpec:
    """Rappresentazione pure-Python compatibile con i task schedulati lato Server (`ScheduledTaskSpec`)."""

    task_id: str
    task_name: str
    display_name: str
    description: str
    job_key: str
    trigger_kind: str = "daily"
    time_of_day: str = "08:00"
    interval_minutes: int = 10
    days_of_week: tuple[str, ...] = ("Sunday",)
    enabled: bool = True
    run_whether_logged_on: bool = False
    options: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScheduledTaskSpec":
        """Costruisce `ScheduledTaskSpec` da un dizionario JSON restituito da Core API (`from_dict`).

        Args:
            data (dict[str, Any]): Payload serializzato del task pianificato.

        Returns:
            ScheduledTaskSpec: Nuova specifica ricostruita dal payload Server.
        """
        return cls(
            task_id=str(data.get("task_id") or ""),
            task_name=str(data.get("task_name") or ""),
            display_name=str(data.get("display_name") or data.get("task_id") or ""),
            description=str(data.get("description") or ""),
            job_key=str(data.get("job_key") or ""),
            trigger_kind=str(data.get("trigger_kind") or "daily"),
            time_of_day=str(data.get("time_of_day") or "08:00"),
            interval_minutes=int(data.get("interval_minutes") or 10),
            days_of_week=tuple(data.get("days_of_week") or ("Sunday",)),
            enabled=bool(data.get("enabled", True)),
            run_whether_logged_on=bool(data.get("run_whether_logged_on", False)),
            options=dict(data.get("options") or {}),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serializza `ScheduledTaskSpec` in dizionario JSON (`to_dict`).

        Returns:
            dict[str, Any]: Rappresentazione JSON del task pianificato.
        """
        return {
            "task_id": self.task_id,
            "task_name": self.task_name,
            "display_name": self.display_name,
            "description": self.description,
            "job_key": self.job_key,
            "trigger_kind": self.trigger_kind,
            "time_of_day": self.time_of_day,
            "interval_minutes": self.interval_minutes,
            "days_of_week": list(self.days_of_week),
            "enabled": self.enabled,
            "run_whether_logged_on": self.run_whether_logged_on,
            "options": dict(self.options or {}),
        }


@dataclass
class WindowsTaskStatus:
    """Stato leggero compatibile per tabella task schedulati (`WindowsTaskStatus`).

    Attributes:
        task_name (str): Nome del task pianificato Windows/Server.
        registered (bool): Indica se il task è registrato.
        enabled (bool): Indica se il task è abilitato.
        state (str): Stato descrittivo corrente.
        next_run_time (str): Prossima esecuzione prevista formattata.
        last_result (str): Esito dell'ultima esecuzione nota.
    """

    task_name: str
    registered: bool = False
    enabled: bool = False
    state: str = "Server"
    next_run_time: str = "-"
    last_result: str = "-"


def _get_scheduler_pkg() -> Any:
    """Carica in modo lazy `services.scheduler` quando disponibile sulla workstation Server (`_get_scheduler_pkg`).

    Returns:
        Any: Modulo `services.scheduler` completo se presente, altrimenti `None`.
    """
    if not _HAS_SCHEDULER:
        return None
    try:
        import services.scheduler as _pkg

        if not hasattr(_pkg, "normalize_delivery_channel") or not hasattr(_pkg, "load_saved_task_specs"):
            return None
        return _pkg
    except ImportError:
        return None


def _normalize_channel(value: Any, *, allow_none: bool = False, allow_empty: bool = False) -> str:
    """Normalizza canale di recapito senza richiedere `services.scheduler` (`_normalize_channel`).

    Args:
        value (Any): Valore grezzo del canale (`email`, `whatsapp`, `both`, `none`).
        allow_none (bool): Consente il valore `'none'`.
        allow_empty (bool): Consente una stringa vuota come risultato.

    Returns:
        str: Codice canale normalizzato.
    """
    pkg = _get_scheduler_pkg()
    norm_fn = getattr(pkg, "normalize_delivery_channel", None) if pkg is not None else None
    if callable(norm_fn):
        return norm_fn(value, allow_none=allow_none, allow_empty=allow_empty)
    raw = str(value or "").strip().lower()
    if not raw and allow_empty:
        return ""
    valid = {"email", "whatsapp", "both"} | ({"none"} if allow_none else set())
    if raw in valid:
        return raw
    return "" if allow_empty else ("none" if allow_none else "email")


def load_saved_task_specs() -> list[ScheduledTaskSpec]:
    """Carica le configurazioni pianificate tramite `services.scheduler` in modo lazy (`load_saved_task_specs`).

    Returns:
        list[ScheduledTaskSpec]: Elenco delle configurazioni task disponibili, oppure lista vuota su Client HTTP.
    """
    pkg = _get_scheduler_pkg()
    if pkg is None:
        return []
    return pkg.load_saved_task_specs()


def list_paolosoft_tasks(specs: Optional[list[Any]] = None) -> list[WindowsTaskStatus]:
    """Interroga lo stato dei task Windows tramite `services.scheduler` in modo lazy (`list_paolosoft_tasks`).

    Args:
        specs (Optional[list[Any]]): Specifiche task opzionali da interrogare su Windows Task Scheduler.

    Returns:
        list[WindowsTaskStatus]: Stato corrente dei task pianificati, oppure lista vuota su Client HTTP.
    """
    pkg = _get_scheduler_pkg()
    if pkg is None:
        return []
    return pkg.list_paolosoft_tasks(specs)


_WEEKDAY_CHOICES: tuple[tuple[str, str], ...] = (
    ("Monday", "Lunedì"),
    ("Tuesday", "Martedì"),
    ("Wednesday", "Mercoledì"),
    ("Thursday", "Giovedì"),
    ("Friday", "Venerdì"),
    ("Saturday", "Sabato"),
    ("Sunday", "Domenica"),
)

_REPORT_KEY_BY_JOB_KEY: dict[str, str] = {
    "breakfast.send_daily": "breakfast.daily",
    "breakfast.send_forecast": "breakfast.forecast",
    "breakfast.send_weekly": "breakfast.weekly",
    "housekeeping.send_daily": "housekeeping.daily",
}

_REPORT_KEY_LABELS: dict[str, str] = {
    "breakfast.daily": "Colazioni Giornaliero",
    "breakfast.forecast": "Forecast Colazioni 7 Giorni",
    "breakfast.weekly": "Colazioni Settimanale",
    "housekeeping.daily": "Situazione Governante",
}

_JOB_OPTIONS_PAGE_INDEX: dict[str, int] = {
    "breakfast.send_daily": 0,
    "options.check_expired": 1,
    "housekeeping.send_daily": 2,
    "breakfast.send_weekly": 3,
    "db.backup": 4,
    "breakfast.send_forecast": 5,
}


class SchedulerSettingsWidget(QWidget):
    """Componente grafico PyQt6 `SchedulerSettingsWidget` dedicato a scheduler impostazioni widget grafico (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        _specs (list[ScheduledTaskSpec]): Parametro relativo a specifiche (`_specs`).
        _statuses (dict[str, WindowsTaskStatus]): Parametro relativo a stati (`_statuses`).
        _current_task_id (Optional[str]): Identificativo univoco relativo a corrente task asincrono / schedulato (`_current_task_id`).
        _current_defaults (dict[str, Any]): Parametro relativo a corrente valori predefiniti (`_current_defaults`).
        _remote_scheduler_state (dict[str, Any]): Stato live e di configurazione dello scheduler remoto sul Server.
        _is_loading_editor: Parametro relativo a verifica caricamento editor (`_is_loading_editor`).
        _run_worker (Optional[BackgroundTask]): Parametro relativo a esecuzione thread worker (`_run_worker`).
        _outbox_worker (Optional[BackgroundTask]): Parametro relativo a coda di invio outbox thread worker (`_outbox_worker`).
        _diag_worker (Optional[BackgroundTask]): Parametro relativo a diag thread worker (`_diag_worker`).
        _toggle_sched_worker (Optional[BackgroundTask]): Worker asincrono per avvio/arresto dello scheduler Server.
        _task_manager: Parametro relativo a task asincrono / schedulato gestore (`_task_manager`).
    """

    _run_async: bool = True

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Inizializza una nuova istanza di `SchedulerSettingsWidget` configurando lo stato interno e le dipendenze.

        Args:
            parent (Optional[QWidget]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self._specs: list[ScheduledTaskSpec] = []
        self._statuses: dict[str, WindowsTaskStatus] = {}
        self._current_task_id: Optional[str] = None
        self._current_defaults: dict[str, Any] = {}
        self._remote_scheduler_state: dict[str, Any] = {}
        self._is_loading_editor = False
        self._run_worker: Optional[BackgroundTask] = None
        self._outbox_worker: Optional[BackgroundTask] = None
        self._diag_worker: Optional[BackgroundTask] = None
        self._toggle_sched_worker: Optional[BackgroundTask] = None
        self._task_manager = TaskManager(self)
        self._setup_ui()

    def _channel_label(self, channel: str) -> str:
        """Esegue l'operazione di canale etichetta (`_channel_label`) di `SchedulerSettingsWidget`.

        Args:
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        clean = (channel or "").strip().lower()
        if clean == "email":
            return self.tr("Email")
        if clean == "whatsapp":
            return self.tr("WhatsApp")
        if clean == "both":
            return self.tr("Email + WhatsApp")
        if clean == "excel":
            return self.tr("Excel")
        if clean == "print":
            return self.tr("Stampa PDF")
        if clean == "none":
            return self.tr("Disattivato")
        return self.tr("Predefinito")

    def _trigger_source_label(self, source: str) -> str:
        """Esegue l'operazione di innesco (trigger) sorgente etichetta (`_trigger_source_label`) di `SchedulerSettingsWidget`.

        Args:
            source (str): Parametro relativo a sorgente (`source`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        clean = (source or "").strip().lower()
        if clean == "manual_ui":
            return self.tr("Manuale (UI)")
        if clean == "task_scheduler":
            return self.tr("Pianificato (Windows)")
        if clean == "cli":
            return self.tr("CLI")
        if clean == "ui":
            return self.tr("Esegui Ora (Scheduler)")
        return source or "-"

    def _setup_ui(self) -> None:
        """Esegue l'operazione di configurazione interfaccia utente (UI) (`_setup_ui`) di `SchedulerSettingsWidget`.
        """
        build_scheduler_widget_ui(self, _WEEKDAY_CHOICES)
        if is_http_thin_client() or _get_scheduler_pkg() is None:
            self.title_lbl.setText(self.tr("Pianificazione Automatica (Scheduler Server)"))
            self.refresh_btn.setText(self.tr("🔄 Aggiorna Stato Server"))
            self.export_all_btn.setVisible(False)
            self.register_all_btn.setVisible(False)
            self.server_scheduler_toggle_btn.setVisible(True)
            self.scheduler_engine_status_lbl.setVisible(True)
            hdr_item = self.tasks_table.horizontalHeaderItem(3)
            if hdr_item is not None:
                hdr_item.setText(self.tr("Stato Scheduler"))

    def _format_schedule_summary(self, spec: ScheduledTaskSpec) -> str:
        """Formatta e genera l'output per pianificazione riepilogo (`_format_schedule_summary`) di `SchedulerSettingsWidget`.

        Args:
            spec (ScheduledTaskSpec): Parametro relativo a specifica (`spec`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if spec.trigger_kind == "interval":
            return self.tr("Ogni {mins} min").format(mins=spec.interval_minutes)
        if spec.trigger_kind == "weekly":
            day_map = dict(_WEEKDAY_CHOICES)
            day_lbl = ", ".join(day_map.get(d, d) for d in spec.days_of_week)
            return self.tr("{days} alle {time}").format(days=day_lbl, time=spec.time_of_day)
        return self.tr("Ogni giorno alle {time}").format(time=spec.time_of_day)

    def _format_delivery_summary(self, spec: ScheduledTaskSpec) -> str:
        """Formatta e genera l'output per recapito riepilogo (`_format_delivery_summary`) di `SchedulerSettingsWidget`.

        Args:
            spec (ScheduledTaskSpec): Parametro relativo a specifica (`spec`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        opts = spec.options or {}
        pkg = _get_scheduler_pkg()
        if pkg is not None and not is_http_thin_client():
            defaults = pkg.resolve_task_default_delivery(spec.job_key)
        else:
            defaults = dict(self._current_defaults or {"channel": "email", "email_recipients": "", "whatsapp_recipients": ""})
        is_system = spec.job_key in SYSTEM_REPORT_JOB_KEYS
        ov_ch = _normalize_channel(
            opts.get("delivery_channel"),
            allow_none=is_system,
            allow_empty=True,
        )
        eff_ch = ov_ch or str(defaults.get("channel") or ("none" if is_system else "email"))
        ov_email = str(opts.get("recipients") or "").strip()
        ov_wa = str(opts.get("whatsapp_recipients") or "").strip()
        only_changed = bool(opts.get("only_if_changed", False)) and not is_system

        ch_lbl = self._channel_label(eff_ch)
        if eff_ch == "none":
            return ch_lbl

        has_override = bool(ov_ch or ov_email or ov_wa)
        parts: list[str] = [ch_lbl]
        if has_override:
            ov_targets: list[str] = []
            if eff_ch in ("email", "both") and ov_email:
                ov_targets.append(ov_email)
            if eff_ch in ("whatsapp", "both") and ov_wa:
                ov_targets.append(ov_wa)
            if ov_targets:
                joined = " | ".join(ov_targets)
                if len(joined) > 36:
                    joined = joined[:33] + "..."
                parts.append(f"(override: {joined})")
            else:
                parts.append(self.tr("(override canale)"))
        else:
            parts.append(self.tr("(predefinito)"))

        if only_changed:
            parts.append(self.tr("[solo se cambiato]"))
        return " ".join(parts)

    def _load_system_report_defaults(self) -> None:
        """Carica e inizializza sistema report valori predefiniti (`_load_system_report_defaults`) di `SchedulerSettingsWidget`.
        """
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            try:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sys_def = sdk.core.get_scheduler_system_defaults().get("defaults") or {}
                finally:
                    sdk.close()
            except Exception as exc:
                logger.debug("Could not load scheduler system defaults via HTTP: %s", exc)
                sys_def = {}
        else:
            sys_def = pkg.get_system_report_defaults()
        self._current_defaults = dict(sys_def or {})
        idx = self.sys_report_channel_combo.findData(sys_def.get("channel") or "none")
        self.sys_report_channel_combo.setCurrentIndex(max(0, idx))
        self.sys_report_email_edit.setText(sys_def.get("email_recipients") or "")
        self.sys_report_whatsapp_edit.setText(sys_def.get("whatsapp_recipients") or "")

    def _fetch_recent_dispatches(
        self,
        *,
        limit: int = 20,
        report_key: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Recupera e restituisce recenti invii (`_fetch_recent_dispatches`) di `SchedulerSettingsWidget`.

        Args:
            limit (int): Numero massimo di record o messaggi da restituire.
            report_key (Optional[str]): Parametro relativo a report chiave (`report_key`).

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        if is_http_thin_client():
            try:
                return CoreApiClient().list_report_dispatches(limit=limit, report_key=report_key)
            except Exception as exc:
                logger.debug("Core API dispatches unavailable in Thin Client mode: %s", exc)
                return []
        try:
            from core.db.report_dispatches import ReportDispatchStore

            return ReportDispatchStore.list_dispatches(limit=limit, report_key=report_key)
        except ImportError:
            try:
                return CoreApiClient().list_report_dispatches(limit=limit, report_key=report_key)
            except Exception as exc:
                logger.debug("Core API dispatches fallback unavailable: %s", exc)
                return []

    def _refresh_dispatches_table(self) -> None:
        """Aggiorna e sincronizza invii tabella (`_refresh_dispatches_table`) di `SchedulerSettingsWidget`.
        """
        rows = self._fetch_recent_dispatches(limit=25)
        self.dispatches_table.setRowCount(len(rows))
        for idx, rec in enumerate(rows):
            sent_at = str(rec.get("sent_at") or "").replace("T", " ")
            r_key = str(rec.get("report_key") or "")
            r_lbl = _REPORT_KEY_LABELS.get(r_key, r_key)
            r_date = str(rec.get("report_date") or "-")
            ch = self._channel_label(str(rec.get("channel") or ""))
            recip = str(rec.get("recipients") or "-")
            orig = self._trigger_source_label(str(rec.get("trigger_source") or ""))
            for col, val in enumerate((sent_at, r_lbl, r_date, ch, recip, orig)):
                self.dispatches_table.setItem(idx, col, QTableWidgetItem(val))

    def _refresh_last_dispatch_info(self, job_key: str) -> None:
        """Aggiorna e sincronizza ultimo invio informazioni (`_refresh_last_dispatch_info`) di `SchedulerSettingsWidget`.

        Args:
            job_key (str): Parametro relativo a job schedulato chiave (`job_key`).
        """
        report_key = _REPORT_KEY_BY_JOB_KEY.get(job_key)
        if not report_key:
            self.last_dispatch_lbl.setVisible(False)
            self.last_dispatch_lbl.setText("")
            return
        self.last_dispatch_lbl.setVisible(True)
        recs = self._fetch_recent_dispatches(limit=1, report_key=report_key)
        if not recs:
            self.last_dispatch_lbl.setText(self.tr("Ultimo invio registrato: nessuno."))
            return
        last = recs[0]
        when = str(last.get("sent_at") or "").replace("T", " ")
        svc_date = str(last.get("report_date") or "-")
        ch = self._channel_label(str(last.get("channel") or ""))
        recip = str(last.get("recipients") or "-")
        orig = self._trigger_source_label(str(last.get("trigger_source") or ""))
        self.last_dispatch_lbl.setText(
            self.tr("Ultimo invio registrato: {when} | Data: {svc} | {ch} → {recip} ({orig})").format(
                when=when,
                svc=svc_date,
                ch=ch,
                recip=recip,
                orig=orig,
            )
        )

    def _update_server_scheduler_controls(self) -> None:
        """Aggiorna etichetta e pulsante di attivazione/arresto dello scheduler remoto del Server (`_update_server_scheduler_controls`)."""
        if not (is_http_thin_client() or _get_scheduler_pkg() is None):
            return
        self.server_scheduler_toggle_btn.setVisible(True)
        self.scheduler_engine_status_lbl.setVisible(True)
        state = self._remote_scheduler_state or {}
        if not state.get("reachable", True):
            self.scheduler_engine_status_lbl.setText(self.tr("Scheduler Server: ● Non raggiungibile"))
            self.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b91c1c;")
            self.server_scheduler_toggle_btn.setText(self.tr("▶ Attiva Scheduler Server"))
            self.server_scheduler_toggle_btn.setStyleSheet(
                "background-color: #16a34a; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;"
            )
            return

        running = bool(state.get("running", False))
        reason = str(state.get("reason") or "").strip().lower()
        if running:
            self.scheduler_engine_status_lbl.setText(self.tr("Scheduler Server: ● Attivo"))
            self.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #15803d;")
            self.server_scheduler_toggle_btn.setText(self.tr("⏸ Ferma Scheduler Server"))
            self.server_scheduler_toggle_btn.setStyleSheet(
                "background-color: #475569; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;"
            )
            self.server_scheduler_toggle_btn.setToolTip(
                self.tr("Lo scheduler automatico del Server è in esecuzione. Clicca per disabilitarlo.")
            )
            return

        if reason == "disabled_by_env":
            self.scheduler_engine_status_lbl.setText(self.tr("Scheduler Server: ● Bloccato (variabile ENV)"))
            self.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b91c1c;")
        elif reason == "disabled_in_config":
            self.scheduler_engine_status_lbl.setText(
                self.tr("Scheduler Server: ● Spento (scheduler_engine_enabled=false)")
            )
            self.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b45309;")
        else:
            self.scheduler_engine_status_lbl.setText(self.tr("Scheduler Server: ● Spento sul Server"))
            self.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b45309;")

        self.server_scheduler_toggle_btn.setText(self.tr("▶ Attiva Scheduler Server"))
        self.server_scheduler_toggle_btn.setStyleSheet(
            "background-color: #16a34a; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;"
        )
        self.server_scheduler_toggle_btn.setToolTip(
            self.tr("Imposta scheduler_engine_enabled=true sul Server e avvia subito il motore scheduler.")
        )

    def _on_toggle_server_scheduler(self) -> None:
        """Attiva o arresta a caldo il motore scheduler automatico sul Server remoto (`_on_toggle_server_scheduler`)."""
        if self._toggle_sched_worker is not None and self._toggle_sched_worker.isRunning():
            return
        currently_running = bool((self._remote_scheduler_state or {}).get("running", False))
        target_enabled = not currently_running
        if not target_enabled:
            ans = QMessageBox.question(
                self,
                self.tr("Ferma Scheduler Server"),
                self.tr(
                    "Vuoi disabilitare e fermare lo scheduler automatico sul Server?\n"
                    "Finché resta spento i report e controlli automatici non partiranno."
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return

        def _work() -> dict[str, Any]:
            """Invia al Server l'aggiornamento live di `scheduler_engine_enabled` (`_work`).

            Returns:
                dict[str, Any]: Stato amministrativo restituito da `PUT /api/v1/system/admin`.
            """
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                return sdk.core.update_system_admin(scheduler_engine_enabled=target_enabled)
            finally:
                sdk.close()

        def _done(res: dict[str, Any]) -> None:
            """Elabora la risposta del Server e ricarica la tabella task (`_done`).

            Args:
                res (dict[str, Any]): Esito della chiamata `update_system_admin`.
            """
            self._toggle_sched_worker = None
            self.server_scheduler_toggle_btn.setEnabled(True)
            if not res.get("ok", True):
                QMessageBox.warning(
                    self,
                    self.tr("Errore Scheduler Server"),
                    self.tr("Impossibile aggiornare lo stato dello scheduler sul Server:\n{err}").format(
                        err=str(res.get("error") or "Errore sconosciuto")
                    ),
                )
                self.load_data()
                return

            self.load_data()
            if target_enabled:
                if res.get("scheduler_disabled_by_env"):
                    QMessageBox.warning(
                        self,
                        self.tr("Scheduler Bloccato da Ambiente"),
                        self.tr(
                            "Il Server ha la variabile di ambiente PAOLOSOFT_DISABLE_INTERNAL_SCHEDULER=1.\n"
                            "Rimuovila sulla macchina Server e riavvia il Server."
                        ),
                    )
                elif res.get("scheduler_running") is True:
                    QMessageBox.information(
                        self,
                        self.tr("Scheduler Server Attivo"),
                        self.tr(
                            "Scheduler automatico del Server attivato immediatamente.\n"
                            "I task abilitati verranno eseguiti agli orari pianificati."
                        ),
                    )
                else:
                    QMessageBox.warning(
                        self,
                        self.tr("Riavvio Server Richiesto"),
                        self.tr(
                            "Impostazione 'scheduler_engine_enabled: true' salvata in config.json del Server,\n"
                            "ma questa versione del Server richiede un riavvio (Ferma-Server.bat + Avvia-Server.bat)."
                        ),
                    )
            else:
                QMessageBox.information(
                    self,
                    self.tr("Scheduler Server Fermato"),
                    self.tr("Lo scheduler automatico sul Server è stato fermato e disabilitato."),
                )

        if not self._run_async:
            try:
                _done(_work())
            except Exception as exc:
                _done({"ok": False, "error": str(exc)})
            return

        self.server_scheduler_toggle_btn.setEnabled(False)
        worker = BackgroundTask(
            _work,
            error_fallback=lambda exc: {"ok": False, "error": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(_done)
        worker.finished.connect(worker.deleteLater)
        self._toggle_sched_worker = worker
        worker.start()

    def load_data(self) -> None:
        """Carica e inizializza dati (`load_data`) di `SchedulerSettingsWidget`."""
        self._load_system_report_defaults()

        def _fetch_scheduler_snapshot() -> tuple[
            list[ScheduledTaskSpec],
            dict[str, WindowsTaskStatus],
            dict[str, str],
            Optional[dict[str, Any]],
        ]:
            """Recupera e restituisce scheduler snapshot (`_fetch_scheduler_snapshot`) di `SchedulerSettingsWidget`.

            Returns:
                tuple[list[ScheduledTaskSpec], dict[str, WindowsTaskStatus], dict[str, str], Optional[dict[str, Any]]]: Snapshot dei task, stati, ultimi risultati e metadati scheduler remoto.
            """
            pkg = _get_scheduler_pkg()
            if is_http_thin_client() or pkg is None:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    raw_res = sdk.core.list_scheduler_tasks()
                    runs = sdk.core.list_job_runs(limit=100).get("runs") or []
                finally:
                    sdk.close()
                running = bool(raw_res.get("scheduler_running", False))
                cfg_enabled = raw_res.get("scheduler_engine_enabled")
                env_disabled = bool(raw_res.get("scheduler_disabled_by_env", False))
                reason = str(raw_res.get("scheduler_status_reason") or "").strip().lower()
                if not reason:
                    if running:
                        reason = "running"
                    elif env_disabled:
                        reason = "disabled_by_env"
                    elif cfg_enabled is False:
                        reason = "disabled_in_config"
                    else:
                        reason = "stopped"
                remote_info = {
                    "reachable": True,
                    "running": running,
                    "enabled_config": cfg_enabled,
                    "env_disabled": env_disabled,
                    "reason": reason,
                }
                raw_tasks = list(raw_res.get("tasks") or [])
                specs: list[ScheduledTaskSpec] = []
                status_map: dict[str, WindowsTaskStatus] = {}
                latest_map: dict[str, str] = {}
                for raw_task in raw_tasks:
                    sp = ScheduledTaskSpec.from_dict(raw_task)
                    specs.append(sp)
                    if not sp.enabled:
                        state_str = self.tr("Disabilitato")
                    elif running:
                        state_str = self.tr("Server Attivo")
                    elif reason == "disabled_by_env":
                        state_str = self.tr("Scheduler Bloccato (ENV)")
                    elif reason == "disabled_in_config":
                        state_str = self.tr("Scheduler Spento (config)")
                    else:
                        state_str = self.tr("Scheduler Fermo sul Server")
                    status_map[sp.task_name] = WindowsTaskStatus(
                        task_name=sp.task_name,
                        registered=running,
                        enabled=bool(sp.enabled),
                        state=state_str,
                        next_run_time=str(raw_task.get("next_run_time") or "-") or "-",
                    )
                    match = next((lr for lr in runs if lr.get("job_name") == sp.job_key), None)
                    if match:
                        latest_map[sp.task_name] = f"{match.get('status')}: {str(match.get('summary') or '')[:36]}"
                return specs, status_map, latest_map, remote_info

            specs = load_saved_task_specs()
            statuses = list_paolosoft_tasks(specs)
            status_map = {s.task_name: s for s in statuses}
            latest_map = {}
            from core.db.job_runs import JobRunStore

            for sp in specs:
                st = status_map.get(sp.task_name)
                if not st or not st.last_result:
                    latest_runs = JobRunStore.list_runs(job_name=sp.job_key, limit=1)
                    if latest_runs:
                        lr = latest_runs[0]
                        latest_map[sp.task_name] = f"{lr.get('status')}: {str(lr.get('summary') or '')[:36]}"
            return specs, status_map, latest_map, None

        def _apply_snapshot(
            snapshot: tuple[
                list[ScheduledTaskSpec],
                dict[str, WindowsTaskStatus],
                dict[str, str],
                Optional[dict[str, Any]],
            ],
        ) -> None:
            """Esegue la procedura di snapshot (`_apply_snapshot`) di `SchedulerSettingsWidget`.

            Args:
                snapshot (tuple[list[ScheduledTaskSpec], dict[str, WindowsTaskStatus], dict[str, str], Optional[dict[str, Any]]]): Snapshot dei task, stati e metadati scheduler.
            """
            specs, status_map, latest_map, remote_info = snapshot
            self._specs = specs
            self._statuses = status_map
            self._remote_scheduler_state = dict(remote_info or {})
            self._update_server_scheduler_controls()

            selected_id = self._current_task_id or (self._specs[0].task_id if self._specs else None)
            self.tasks_table.blockSignals(True)
            self.tasks_table.setRowCount(len(self._specs))
            selected_row = 0

            remote_reason = str((remote_info or {}).get("reason") or "")
            for idx, spec in enumerate(self._specs):
                st = self._statuses.get(spec.task_name)
                state_txt = st.state if st else self.tr("Non registrato")
                next_txt = st.next_run_time if st and st.next_run_time else "-"
                res_txt = st.last_result if st and st.last_result else "-"
                if res_txt == "-":
                    res_txt = latest_map.get(spec.task_name, "-")

                item_name = QTableWidgetItem(spec.display_name)
                item_name.setData(Qt.ItemDataRole.UserRole, spec.task_id)
                item_sched = QTableWidgetItem(self._format_schedule_summary(spec))
                item_delivery = QTableWidgetItem(self._format_delivery_summary(spec))
                item_state = QTableWidgetItem(state_txt)
                if st and st.registered and st.enabled:
                    item_state.setForeground(QColor("#15803d"))
                elif remote_info is not None and st and (not st.registered) and st.enabled:
                    item_state.setForeground(
                        QColor("#b91c1c" if remote_reason == "disabled_by_env" else "#b45309")
                    )
                    item_state.setToolTip(
                        self.tr(
                            "Il Server è ONLINE, ma il motore scheduler interno è fermo. "
                            "Usa il pulsante '▶ Attiva Scheduler Server' oppure imposta "
                            "'scheduler_engine_enabled': true in config.json del Server."
                        )
                    )
                elif st and st.registered:
                    item_state.setForeground(QColor("#b45309"))
                else:
                    item_state.setForeground(QColor("#64748b"))
                item_next = QTableWidgetItem(next_txt)
                item_res = QTableWidgetItem(res_txt)

                for col, item in enumerate((item_name, item_sched, item_delivery, item_state, item_next, item_res)):
                    self.tasks_table.setItem(idx, col, item)
                if spec.task_id == selected_id:
                    selected_row = idx

            self.tasks_table.blockSignals(False)
            if self._specs:
                self.tasks_table.selectRow(selected_row)
                self._load_spec_into_editor(self._specs[selected_row])
            self._refresh_automation_banner()
            self._refresh_dispatches_table()

        def _on_snapshot_error(err: Any) -> None:
            """Mostra in UI l'eventuale errore di caricamento task dal Server (`_on_snapshot_error`).

            Args:
                err (Any): Messaggio o eccezione ricevuta dal worker asincrono.
            """
            self._remote_scheduler_state = {"reachable": False, "running": False, "reason": "unreachable"}
            self._update_server_scheduler_controls()
            self.desktop_status_lbl.setText(
                self.tr("⚠️ Errore connessione Scheduler Server: {err}").format(err=str(err))
            )
            self.desktop_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b91c1c;")

        if not self._run_async:
            try:
                _apply_snapshot(_fetch_scheduler_snapshot())
            except Exception as exc:
                _on_snapshot_error(exc)
            return

        self._task_manager.start(
            "load_data",
            _fetch_scheduler_snapshot,
            on_result=_apply_snapshot,
            on_error=_on_snapshot_error,
        )

    def _on_table_selection_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a tabella selezione modificato (`_on_table_selection_changed`) di `SchedulerSettingsWidget`.
        """
        rows = self.tasks_table.selectionModel().selectedRows()
        if not rows:
            return
        row_idx = rows[0].row()
        if 0 <= row_idx < len(self._specs):
            self._load_spec_into_editor(self._specs[row_idx])

    def _populate_delivery_channel_combo(self, job_key: str, default_channel: str) -> None:
        """Compila e popola recapito canale menu a tendina (`_populate_delivery_channel_combo`) di `SchedulerSettingsWidget`.

        Args:
            job_key (str): Parametro relativo a job schedulato chiave (`job_key`).
            default_channel (str): Parametro relativo a predefinito canale (`default_channel`).
        """
        self.delivery_channel_combo.blockSignals(True)
        try:
            self.delivery_channel_combo.clear()
            def_lbl = self._channel_label(default_channel)
            self.delivery_channel_combo.addItem(
                self.tr("Predefinito ({channel})").format(channel=def_lbl),
                "",
            )
            self.delivery_channel_combo.addItem(self.tr("Solo Email"), "email")
            self.delivery_channel_combo.addItem(self.tr("Solo WhatsApp"), "whatsapp")
            self.delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")
            if job_key in SYSTEM_REPORT_JOB_KEYS:
                self.delivery_channel_combo.addItem(self.tr("Disattivato (nessun report)"), "none")
        finally:
            self.delivery_channel_combo.blockSignals(False)

    def _effective_delivery_channel(self, job_key: str) -> str:
        """Esegue l'operazione di effettivo recapito canale (`_effective_delivery_channel`) di `SchedulerSettingsWidget`.

        Args:
            job_key (str): Parametro relativo a job schedulato chiave (`job_key`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        sel = str(self.delivery_channel_combo.currentData() or "").strip().lower()
        if sel:
            return sel
        default_ch = str(self._current_defaults.get("channel") or "")
        if default_ch:
            return default_ch
        return "none" if job_key in SYSTEM_REPORT_JOB_KEYS else "email"

    def _sync_delivery_controls_state(self, job_key: Optional[str] = None) -> None:
        """Aggiorna e sincronizza recapito controlli stato (`_sync_delivery_controls_state`) di `SchedulerSettingsWidget`.

        Args:
            job_key (Optional[str]): Parametro relativo a job schedulato chiave (`job_key`).
        """
        active_job_key = job_key
        if not active_job_key:
            base = next((s for s in self._specs if s.task_id == self._current_task_id), None)
            active_job_key = base.job_key if base is not None else ""
        eff_ch = self._effective_delivery_channel(active_job_key)
        self.override_email_edit.setEnabled(eff_ch in ("email", "both"))
        self.override_whatsapp_edit.setEnabled(eff_ch in ("whatsapp", "both"))
        auto_print_on = (
            (active_job_key == "breakfast.send_daily" and self.bf_auto_print_chk.isChecked())
            or (active_job_key == "breakfast.send_forecast" and self.fc_auto_print_chk.isChecked())
        )
        self.bf_printer_name_edit.setEnabled(active_job_key == "breakfast.send_daily" and self.bf_auto_print_chk.isChecked())
        self.fc_printer_name_edit.setEnabled(active_job_key == "breakfast.send_forecast" and self.fc_auto_print_chk.isChecked())
        show_s4u_warn = ((eff_ch in ("whatsapp", "both")) or auto_print_on) and self.s4u_chk.isChecked()
        self.whatsapp_s4u_warning_lbl.setVisible(show_s4u_warn)

    def _on_delivery_controls_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a recapito controlli modificato (`_on_delivery_controls_changed`) di `SchedulerSettingsWidget`.
        """
        if self._is_loading_editor:
            return
        self._sync_delivery_controls_state()
        self._update_cli_preview()

    def _load_job_specific_options_into_editor(self, job_key: str, opts: dict[str, Any]) -> None:
        """Carica e inizializza job schedulato specifico opzioni in editor (`_load_job_specific_options_into_editor`) di `SchedulerSettingsWidget`.

        Args:
            job_key (str): Parametro relativo a job schedulato chiave (`job_key`).
            opts (dict[str, Any]): Parametro relativo a opts (`opts`).
        """
        self.job_options_stack.setCurrentIndex(_JOB_OPTIONS_PAGE_INDEX.get(job_key, 0))
        if job_key == "breakfast.send_daily":
            idx_for = self.bf_for_day_combo.findData(str(opts.get("for_day") or "today"))
            self.bf_for_day_combo.setCurrentIndex(max(0, idx_for))
            self.bf_update_excel_chk.setChecked(bool(opts.get("update_excel", False)))
            self.bf_auto_print_chk.setChecked(bool(opts.get("auto_print", False)))
            self.bf_printer_name_edit.setText(str(opts.get("printer_name") or ""))
        elif job_key == "options.check_expired":
            self.opt_notify_chk.setChecked(bool(opts.get("notify", True)))
            self.opt_report_only_activity_chk.setChecked(bool(opts.get("report_only_on_activity", True)))
        elif job_key == "housekeeping.send_daily":
            idx_hk_for = self.hk_for_day_combo.findData(str(opts.get("for_day") or "tomorrow"))
            self.hk_for_day_combo.setCurrentIndex(max(0, idx_hk_for))
            self.hk_maint_chk.setChecked(bool(opts.get("include_maintenance", True)))
        elif job_key == "db.backup":
            self.db_retention_spin.setValue(int(opts.get("retention_days") or 30))
            self.db_output_dir_edit.setText(str(opts.get("output_dir") or ""))
        elif job_key == "breakfast.send_forecast":
            idx_fc = self.fc_start_day_combo.findData(str(opts.get("start_day") or "tomorrow"))
            self.fc_start_day_combo.setCurrentIndex(max(0, idx_fc))
            self.fc_days_spin.setValue(max(1, min(14, int(opts.get("days_count") or 7))))
            self.fc_auto_print_chk.setChecked(bool(opts.get("auto_print", False)))
            self.fc_printer_name_edit.setText(str(opts.get("printer_name") or ""))

    def _resolve_thin_client_task_defaults(self, job_key: str) -> dict[str, Any]:
        """Risolve i destinatari e il canale predefinito di un job in modalità Thin Client (`_resolve_thin_client_task_defaults`).

        Args:
            job_key (str): Chiave tecnica del job schedulato (es. `'breakfast.send_daily'`, `'db.backup'`).

        Returns:
            dict[str, Any]: Dizionario con `channel`, `email_recipients` e `whatsapp_recipients`.
        """
        key = (job_key or "").strip().lower()
        if key in ("breakfast.send_daily", "breakfast.send_forecast", "breakfast.send_weekly"):
            try:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    bf = sdk.core.get_breakfast_config() or {}
                finally:
                    sdk.close()
                if key in ("breakfast.send_daily", "breakfast.send_forecast"):
                    return {
                        "channel": str(bf.get("breakfast_delivery_channel") or "email"),
                        "email_recipients": str(
                            bf.get("breakfast_recipients") or bf.get("breakfast_email_recipients") or ""
                        ),
                        "whatsapp_recipients": str(bf.get("breakfast_whatsapp_recipients") or ""),
                    }
                return {
                    "channel": str(bf.get("breakfast_weekly_delivery_channel") or "email"),
                    "email_recipients": str(bf.get("breakfast_weekly_summary_recipients") or ""),
                    "whatsapp_recipients": str(bf.get("breakfast_weekly_whatsapp_recipients") or ""),
                }
            except Exception:
                return {"channel": "email", "email_recipients": "", "whatsapp_recipients": ""}
        if key == "housekeeping.send_daily":
            try:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    hk = sdk.core.get_housekeeping_settings() or {}
                finally:
                    sdk.close()
                raw_hk_email = hk.get("email_recipients") or hk.get("housekeeping_email_recipients") or ""
                if isinstance(raw_hk_email, (list, tuple)):
                    hk_email_str = ", ".join(str(x).strip() for x in raw_hk_email if str(x).strip())
                else:
                    hk_email_str = str(raw_hk_email).strip()
                return {
                    "channel": str(
                        hk.get("default_delivery_channel") or hk.get("housekeeping_delivery_channel") or "email"
                    ),
                    "email_recipients": hk_email_str,
                    "whatsapp_recipients": str(
                        hk.get("whatsapp_recipient") or hk.get("housekeeping_whatsapp_recipients") or ""
                    ),
                }
            except Exception:
                return {"channel": "email", "email_recipients": "", "whatsapp_recipients": ""}
        sys_def = getattr(self, "_system_defaults_cache", None)
        if not isinstance(sys_def, dict):
            try:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sys_def = sdk.core.get_scheduler_system_defaults() or {}
                finally:
                    sdk.close()
                self._system_defaults_cache = dict(sys_def)
            except Exception:
                sys_def = {}
        return {
            "channel": str(sys_def.get("channel") or "none"),
            "email_recipients": str(sys_def.get("email_recipients") or ""),
            "whatsapp_recipients": str(sys_def.get("whatsapp_recipients") or ""),
        }

    def _load_delivery_overrides_into_editor(self, spec: ScheduledTaskSpec, opts: dict[str, Any]) -> None:
        """Carica e inizializza recapito sovrascritture in editor (`_load_delivery_overrides_into_editor`) di `SchedulerSettingsWidget`.

        Args:
            spec (ScheduledTaskSpec): Parametro relativo a specifica (`spec`).
            opts (dict[str, Any]): Parametro relativo a opts (`opts`).
        """
        pkg = _get_scheduler_pkg()
        if pkg is not None and not is_http_thin_client():
            defaults = pkg.resolve_task_default_delivery(spec.job_key)
        else:
            defaults = self._resolve_thin_client_task_defaults(spec.job_key)
        def_ch = str(defaults.get("channel") or ("none" if spec.job_key in SYSTEM_REPORT_JOB_KEYS else "email"))
        def_email = str(defaults.get("email_recipients") or "").strip()
        def_wa = str(defaults.get("whatsapp_recipients") or "").strip()
        smtp_note = self.tr(" (mittente SMTP)") if defaults.get("email_from_smtp_fallback") else ""

        self.delivery_defaults_info_lbl.setText(
            self.tr("Predefiniti attivi — Canale: {ch} | Email: {em}{smtp} | WhatsApp: {wa}").format(
                ch=self._channel_label(def_ch),
                em=def_email or self.tr("(non configurato)"),
                smtp=smtp_note,
                wa=def_wa or self.tr("(non configurato)"),
            )
        )
        self._populate_delivery_channel_combo(spec.job_key, def_ch)
        is_system = spec.job_key in SYSTEM_REPORT_JOB_KEYS
        saved_ch = _normalize_channel(
            opts.get("delivery_channel"),
            allow_none=is_system,
            allow_empty=True,
        )
        idx_ch = self.delivery_channel_combo.findData(saved_ch)
        self.delivery_channel_combo.setCurrentIndex(max(0, idx_ch))

        self.override_email_edit.setPlaceholderText(
            self.tr("[Predefinito: {val}]").format(val=def_email)
            if def_email
            else self.tr("[Vuoto = usa destinatari email predefiniti]")
        )
        self.override_whatsapp_edit.setPlaceholderText(
            self.tr("[Predefinito: {val}]").format(val=def_wa)
            if def_wa
            else self.tr("[Vuoto = usa numeri WhatsApp predefiniti]")
        )
        self.override_email_edit.setText(str(opts.get("recipients") or ""))
        self.override_whatsapp_edit.setText(str(opts.get("whatsapp_recipients") or ""))

        is_report_job = spec.job_key in _REPORT_KEY_BY_JOB_KEY
        self.only_if_changed_chk.setVisible(is_report_job)
        self.only_if_changed_chk.setChecked(bool(opts.get("only_if_changed", False)) if is_report_job else False)

    def _load_spec_into_editor(self, spec: ScheduledTaskSpec) -> None:
        """Carica e inizializza specifica in editor (`_load_spec_into_editor`) di `SchedulerSettingsWidget`.

        Args:
            spec (ScheduledTaskSpec): Parametro relativo a specifica (`spec`).
        """
        self._is_loading_editor = True
        try:
            self._current_task_id = spec.task_id
            self.task_desc_lbl.setText(spec.description)
            self.task_name_lbl.setText(spec.task_name)

            idx_trig = self.trigger_kind_combo.findData(spec.trigger_kind)
            self.trigger_kind_combo.setCurrentIndex(max(0, idx_trig))
            day_val = spec.days_of_week[0] if spec.days_of_week else "Sunday"
            idx_day = self.weekday_combo.findData(day_val)
            self.weekday_combo.setCurrentIndex(max(0, idx_day))

            qt_time = QTime.fromString(spec.time_of_day or "05:00", "HH:mm")
            self.time_edit.setTime(qt_time if qt_time.isValid() else QTime(5, 0))
            self.interval_spin.setValue(int(spec.interval_minutes or 10))
            self.enabled_chk.setChecked(bool(spec.enabled))
            self.s4u_chk.setChecked(bool(spec.run_whether_logged_on))

            opts = spec.options or {}
            self._load_job_specific_options_into_editor(spec.job_key, opts)
            self._load_delivery_overrides_into_editor(spec, opts)

            self._sync_trigger_control_visibility()
            self._sync_delivery_controls_state(spec.job_key)
            self._refresh_last_dispatch_info(spec.job_key)
        finally:
            self._is_loading_editor = False
        self._update_cli_preview()

    def _sync_trigger_control_visibility(self) -> None:
        """Aggiorna e sincronizza innesco (trigger) controllo visibility (`_sync_trigger_control_visibility`) di `SchedulerSettingsWidget`.
        """
        kind = self.trigger_kind_combo.currentData()
        self.weekday_combo.setVisible(kind == "weekly")
        self.time_edit.setVisible(kind in ("daily", "weekly"))
        self.interval_spin.setVisible(kind == "interval")

    def _on_trigger_kind_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a innesco (trigger) tipologia modificato (`_on_trigger_kind_changed`) di `SchedulerSettingsWidget`.
        """
        self._sync_trigger_control_visibility()
        self._update_cli_preview()

    def _validate_delivery_fields(self, *, email_raw: str, whatsapp_raw: str) -> bool:
        """Verifica e valida recapito campi (`_validate_delivery_fields`) di `SchedulerSettingsWidget`.

        Args:
            email_raw (str): Parametro relativo a email grezzo (`email_raw`).
            whatsapp_raw (str): Parametro relativo a whatsapp grezzo (`whatsapp_raw`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if email_raw:
            try:
                from services.email.composer import parse_and_validate_recipients

                ok_em, err_em = parse_and_validate_recipients(email_raw, allow_multiple=True)
            except ImportError:
                ok_em = all("@" in p and "." in p for p in re.split(r"[;,]", email_raw) if p.strip())
                err_em = "" if ok_em else "Formato email non valido."
            if not ok_em:
                QMessageBox.warning(
                    self,
                    self.tr("Email non valida"),
                    self.tr("Verifica i destinatari email inseriti:\n{err}").format(err=err_em),
                )
                return False
        if whatsapp_raw:
            try:
                from services.whatsapp import parse_and_validate_whatsapp_recipients

                ok_wa, _, err_wa = parse_and_validate_whatsapp_recipients(whatsapp_raw)
            except ImportError:
                parts = [p.strip() for p in re.split(r"[;,]", whatsapp_raw) if p.strip()]
                ok_wa = bool(parts) and all(len(re.sub(r"\D", "", p)) >= 7 for p in parts)
                err_wa = "" if ok_wa else "Numero WhatsApp non valido."
            if not ok_wa:
                QMessageBox.warning(
                    self,
                    self.tr("Numero WhatsApp non valido"),
                    self.tr("Verifica i numeri WhatsApp inseriti:\n{err}").format(err=err_wa),
                )
                return False
        return True

    def _validate_editor_delivery_inputs(self) -> bool:
        """Verifica e valida editor recapito campi di input (`_validate_editor_delivery_inputs`) di `SchedulerSettingsWidget`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self._validate_delivery_fields(
            email_raw=self.override_email_edit.text().strip(),
            whatsapp_raw=self.override_whatsapp_edit.text().strip(),
        )

    def _collect_job_specific_options(self, job_key: str) -> dict[str, Any]:
        """Analizza ed estrae job schedulato specifico opzioni (`_collect_job_specific_options`) di `SchedulerSettingsWidget`.

        Args:
            job_key (str): Parametro relativo a job schedulato chiave (`job_key`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        if job_key == "breakfast.send_daily":
            return {
                "for_day": self.bf_for_day_combo.currentData() or "today",
                "update_excel": self.bf_update_excel_chk.isChecked(),
                "only_if_changed": self.only_if_changed_chk.isChecked(),
                "auto_print": self.bf_auto_print_chk.isChecked(),
                "printer_name": self.bf_printer_name_edit.text().strip(),
            }
        if job_key == "options.check_expired":
            return {
                "notify": self.opt_notify_chk.isChecked(),
                "report_only_on_activity": self.opt_report_only_activity_chk.isChecked(),
            }
        if job_key == "housekeeping.send_daily":
            return {
                "for_day": self.hk_for_day_combo.currentData() or "tomorrow",
                "include_maintenance": self.hk_maint_chk.isChecked(),
                "only_if_changed": self.only_if_changed_chk.isChecked(),
            }
        if job_key == "breakfast.send_weekly":
            return {"only_if_changed": self.only_if_changed_chk.isChecked()}
        if job_key == "breakfast.send_forecast":
            return {
                "start_day": self.fc_start_day_combo.currentData() or "tomorrow",
                "days_count": int(self.fc_days_spin.value()),
                "only_if_changed": self.only_if_changed_chk.isChecked(),
                "auto_print": self.fc_auto_print_chk.isChecked(),
                "printer_name": self.fc_printer_name_edit.text().strip(),
            }
        if job_key == "db.backup":
            return {
                "retention_days": int(self.db_retention_spin.value()),
                "output_dir": self.db_output_dir_edit.text().strip(),
            }
        return {}

    def build_spec_from_editor(self) -> Optional[ScheduledTaskSpec]:
        """Costruisce e restituisce specifica da editor (`build_spec_from_editor`) di `SchedulerSettingsWidget`.

        Returns:
            Optional[ScheduledTaskSpec]: Istanza di `Optional[ScheduledTaskSpec]` risultante dall'esecuzione.
        """
        base = next((s for s in self._specs if s.task_id == self._current_task_id), None)
        if base is None:
            return None

        is_system = base.job_key in SYSTEM_REPORT_JOB_KEYS
        delivery_channel = _normalize_channel(
            self.delivery_channel_combo.currentData(),
            allow_none=is_system,
            allow_empty=True,
        )
        opts: dict[str, Any] = {
            "delivery_channel": delivery_channel,
            "recipients": self.override_email_edit.text().strip(),
            "whatsapp_recipients": self.override_whatsapp_edit.text().strip(),
            **self._collect_job_specific_options(base.job_key),
        }

        return ScheduledTaskSpec(
            task_id=base.task_id,
            task_name=base.task_name,
            display_name=base.display_name,
            description=base.description,
            job_key=base.job_key,
            trigger_kind=str(self.trigger_kind_combo.currentData() or "daily"),
            time_of_day=self.time_edit.time().toString("HH:mm"),
            interval_minutes=int(self.interval_spin.value()),
            days_of_week=(str(self.weekday_combo.currentData() or "Sunday"),),
            enabled=self.enabled_chk.isChecked(),
            run_whether_logged_on=self.s4u_chk.isChecked(),
            options=opts,
        )

    def _update_cli_preview(self) -> None:
        """Aggiorna e sincronizza CLI anteprima (`_update_cli_preview`) di `SchedulerSettingsWidget`."""
        if self._is_loading_editor:
            return
        spec = self.build_spec_from_editor()
        if spec is None:
            self.cli_preview_edit.setText("")
            return
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            prof = get_active_server_profile()
            base = (prof.server_url or get_service_endpoint("core_api")).rstrip("/")
            self.cli_preview_edit.setText(f"POST {base}/api/v1/scheduler/tasks/{spec.task_id}/run-now")
            return
        cmd, args_str, _ = pkg.resolve_executable_and_args(spec)
        self.cli_preview_edit.setText(f'"{cmd}" {args_str}')

    def _on_copy_cli(self) -> None:
        """Gestisce l'evento o il callback relativo a copia CLI (`_on_copy_cli`) di `SchedulerSettingsWidget`.
        """
        txt = self.cli_preview_edit.text().strip()
        if txt:
            QApplication.clipboard().setText(txt)

    def _on_save_system_defaults(self) -> None:
        """Gestisce l'evento o il callback relativo a salvataggio sistema valori predefiniti (`_on_save_system_defaults`) di `SchedulerSettingsWidget`.
        """
        em = self.sys_report_email_edit.text().strip()
        wa = self.sys_report_whatsapp_edit.text().strip()
        if not self._validate_delivery_fields(email_raw=em, whatsapp_raw=wa):
            return
        ch = str(self.sys_report_channel_combo.currentData() or "none")
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.put_scheduler_system_defaults(
                    channel=ch,
                    email_recipients=em,
                    whatsapp_recipients=wa,
                )
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Salvataggio"),
                    self.tr("Impossibile salvare i predefiniti sul Server:\n{err}").format(err=exc),
                )
                return
            finally:
                sdk.close()
        else:
            pkg.save_system_report_defaults(
                channel=ch,
                email_recipients=em,
                whatsapp_recipients=wa,
            )
        self.load_data()
        QMessageBox.information(
            self,
            self.tr("Predefiniti Salvati"),
            self.tr("Destinatari e canale predefiniti per i report di sistema salvati correttamente."),
        )

    def _on_save_only(self) -> None:
        """Gestisce l'evento o il callback relativo a salvataggio esclusivamente (`_on_save_only`) di `SchedulerSettingsWidget`.
        """
        if not self._validate_editor_delivery_inputs():
            return
        spec = self.build_spec_from_editor()
        if spec is None:
            return
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.update_scheduler_task(spec.task_id, spec.to_dict())
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Salvataggio"),
                    self.tr("Impossibile salvare la pianificazione sul Server:\n{err}").format(err=exc),
                )
                return
            finally:
                sdk.close()
        else:
            pkg.save_task_spec(spec)
        self.load_data()
        QMessageBox.information(
            self,
            self.tr("Configurazione Salvata"),
            self.tr("Pianificazione di '{name}' salvata correttamente.").format(name=spec.display_name),
        )

    def _run_windows_task_action(self, key: str, work_fn, done_fn) -> None:
        """Esegue la procedura di Windows task asincrono / schedulato action (`_run_windows_task_action`) di `SchedulerSettingsWidget`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            work_fn: Funzione callable o callback per work funzione (`work_fn`).
            done_fn: Funzione callable o callback per done funzione (`done_fn`).
        """
        if not self._run_async:
            done_fn(work_fn())
            return
        self._task_manager.start(
            key,
            work_fn,
            on_result=done_fn,
            error_fallback=lambda exc: (False, str(exc)),
        )

    def _on_save_and_apply(self) -> None:
        """Gestisce l'evento o il callback relativo a salvataggio e applicazione (`_on_save_and_apply`) di `SchedulerSettingsWidget`.
        """
        if not self._validate_editor_delivery_inputs():
            return
        spec = self.build_spec_from_editor()
        if spec is None:
            return
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.update_scheduler_task(spec.task_id, spec.to_dict())
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Salvataggio"),
                    self.tr("Impossibile salvare la pianificazione sul Server:\n{err}").format(err=exc),
                )
                return
            finally:
                sdk.close()
            self.load_data()
            QMessageBox.information(
                self,
                self.tr("Configurazione Salvata sul Server"),
                self.tr(
                    "Task '{name}' salvato sullo scheduler centrale del Server.\n"
                    "Le impostazioni avranno effetto immediato sul microservizio Server."
                ).format(name=spec.display_name),
            )
            return
        pkg.save_task_spec(spec)

        def _done(res: tuple[bool, str]) -> None:
            """Esegue l'operazione di done (`_done`) di `SchedulerSettingsWidget`.

            Args:
                res (tuple[bool, str]): Oggetto risultato restituito dall'operazione precedente.
            """
            ok, msg = res
            self.load_data()
            if ok:
                QMessageBox.information(
                    self,
                    self.tr("Windows Task Scheduler"),
                    self.tr("Task '{name}' applicato in Windows Task Scheduler.\n\n{msg}").format(
                        name=spec.task_name,
                        msg=msg,
                    ),
                )
            else:
                QMessageBox.warning(
                    self,
                    self.tr("Errore Registrazione Task"),
                    self.tr("Impossibile registrare il task su Windows:\n{err}").format(err=msg),
                )

        self._run_windows_task_action("save_apply", lambda: pkg.register_windows_task(spec), _done)

    def _on_register_all(self) -> None:
        """Gestisce l'evento o il callback relativo a registrazione tutti gli elementi (`_on_register_all`) di `SchedulerSettingsWidget`.
        """
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("La registrazione di Windows Task Scheduler viene eseguita solo sulla workstation Server."),
            )
            return
        specs = load_saved_task_specs()

        def _work() -> tuple[int, int, list[str]]:
            """Esegue l'operazione di work (`_work`) di `SchedulerSettingsWidget`.

            Returns:
                tuple[int, int, list[str]]: Collezione degli elementi estratti o elaborati.
            """
            errors: list[str] = []
            ok_count = 0
            for sp in specs:
                ok, msg = pkg.register_windows_task(sp)
                if ok:
                    ok_count += 1
                else:
                    errors.append(f"{sp.task_name}: {msg}")
            return ok_count, len(specs), errors

        def _done(res: tuple[int, int, list[str]]) -> None:
            """Esegue l'operazione di done (`_done`) di `SchedulerSettingsWidget`.

            Args:
                res (tuple[int, int, list[str]]): Oggetto risultato restituito dall'operazione precedente.
            """
            ok_count, total_count, errors = res
            self.load_data()
            if errors:
                QMessageBox.warning(
                    self,
                    self.tr("Registrazione Parziale"),
                    self.tr("Registrati {ok} task su {tot}.\nErrori:\n{errs}").format(
                        ok=ok_count,
                        tot=total_count,
                        errs="\n".join(errors),
                    ),
                )
            else:
                QMessageBox.information(
                    self,
                    self.tr("Windows Task Scheduler"),
                    self.tr("Tutti i {tot} task PaoloSoft sono stati registrati con successo.").format(tot=ok_count),
                )

        self._run_windows_task_action("register_all", _work, _done)

    def _on_toggle_windows_task(self) -> None:
        """Gestisce l'evento o il callback relativo a commutazione Windows task asincrono / schedulato (`_on_toggle_windows_task`) di `SchedulerSettingsWidget`.
        """
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            spec = self.build_spec_from_editor()
            if spec is not None:
                spec.enabled = not bool(spec.enabled)
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.update_scheduler_task(spec.task_id, spec.to_dict())
                except Exception as exc:
                    QMessageBox.critical(
                        self,
                        self.tr("Errore Aggiornamento Task"),
                        self.tr("Impossibile aggiornare lo stato del task sul Server:\n{err}").format(err=exc),
                    )
                    return
                finally:
                    sdk.close()
                self.load_data()
            return
        spec = self.build_spec_from_editor()
        if spec is None:
            return
        st = self._statuses.get(spec.task_name)
        if not st or not st.registered:
            QMessageBox.information(
                self,
                self.tr("Task non registrato"),
                self.tr("Il task non risulta ancora registrato in Windows. Usa 'Salva & Applica su Windows' prima."),
            )
            return
        new_state = not st.enabled

        def _work() -> tuple[bool, str]:
            """Esegue l'operazione di work (`_work`) di `SchedulerSettingsWidget`.

            Returns:
                tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
            """
            ok, msg = pkg.set_windows_task_enabled(spec.task_name, new_state)
            if ok:
                spec.enabled = new_state
                pkg.save_task_spec(spec)
            return ok, msg

        def _done(res: tuple[bool, str]) -> None:
            """Esegue l'operazione di done (`_done`) di `SchedulerSettingsWidget`.

            Args:
                res (tuple[bool, str]): Oggetto risultato restituito dall'operazione precedente.
            """
            ok, msg = res
            self.load_data()
            if not ok:
                QMessageBox.warning(self, self.tr("Errore"), msg)

        self._run_windows_task_action("toggle_task", _work, _done)

    def _on_remove_windows_task(self) -> None:
        """Gestisce l'evento o il callback relativo a rimozione Windows task asincrono / schedulato (`_on_remove_windows_task`) di `SchedulerSettingsWidget`.
        """
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("La rimozione dei task di Windows Scheduler va eseguita sulla workstation Server."),
            )
            return
        spec = self.build_spec_from_editor()
        if spec is None:
            return
        res = QMessageBox.question(
            self,
            self.tr("Rimuovi Task"),
            self.tr("Vuoi rimuovere '{name}' da Windows Task Scheduler?").format(name=spec.task_name),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if res != QMessageBox.StandardButton.Yes:
            return

        def _done(outcome: tuple[bool, str]) -> None:
            """Esegue l'operazione di done (`_done`) di `SchedulerSettingsWidget`.

            Args:
                outcome (tuple[bool, str]): Parametro relativo a esito (`outcome`).
            """
            ok, msg = outcome
            self.load_data()
            if ok:
                QMessageBox.information(self, self.tr("Task Rimosso"), msg)
            else:
                QMessageBox.warning(self, self.tr("Errore"), msg)

        self._run_windows_task_action("remove_task", lambda: pkg.delete_windows_task(spec.task_name), _done)

    def _on_reset_default(self) -> None:
        """Gestisce l'evento o il callback relativo a reimpostazione predefinito (`_on_reset_default`) di `SchedulerSettingsWidget`.
        """
        if not self._current_task_id:
            return
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.reset_scheduler_task(self._current_task_id)
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Ripristino"),
                    self.tr("Impossibile ripristinare il task predefinito sul Server:\n{err}").format(err=exc),
                )
                return
            finally:
                sdk.close()
        else:
            pkg.reset_task_spec_to_default(self._current_task_id)
        self.load_data()

    def _export_specs_xml_dialog(self, specs: list[ScheduledTaskSpec], *, plural: bool) -> None:
        """Formatta e genera l'output per specifiche XML finestra di dialogo (`_export_specs_xml_dialog`) di `SchedulerSettingsWidget`.

        Args:
            specs (list[ScheduledTaskSpec]): Parametro relativo a specifiche (`specs`).
            plural (bool): Parametro relativo a plural (`plural`).
        """
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("L'esportazione dei file XML Task Scheduler è disponibile sulla workstation Server."),
            )
            return
        out_dir = QFileDialog.getExistingDirectory(
            self,
            self.tr("Seleziona cartella per esportazione XML Task Scheduler"),
            os.path.join(app_dir(), "scripts", "task_scheduler"),
        )
        if not out_dir:
            return
        files = pkg.export_tasks_xml(specs, out_dir)
        if plural:
            QMessageBox.information(
                self,
                self.tr("XML Esportati"),
                self.tr("Esportati {count} file XML in:\n{dir}").format(count=len(files), dir=out_dir),
            )
        else:
            QMessageBox.information(
                self,
                self.tr("XML Esportato"),
                self.tr("File XML salvato in:\n{path}").format(path="\n".join(files)),
            )

    def _on_export_selected_xml(self) -> None:
        """Gestisce l'evento o il callback relativo a esportazione selezionato XML (`_on_export_selected_xml`) di `SchedulerSettingsWidget`.
        """
        if not self._validate_editor_delivery_inputs():
            return
        spec = self.build_spec_from_editor()
        if spec is not None:
            self._export_specs_xml_dialog([spec], plural=False)

    def _on_export_all_xml(self) -> None:
        """Gestisce l'evento o il callback relativo a esportazione tutti gli elementi XML (`_on_export_all_xml`) di `SchedulerSettingsWidget`.
        """
        self._export_specs_xml_dialog(list(self._specs), plural=True)

    def _execute_spec_sync(self, spec: ScheduledTaskSpec) -> dict:
        """Esegue la procedura di specifica sincronizzazione (`_execute_spec_sync`) di `SchedulerSettingsWidget`.

        Args:
            spec (ScheduledTaskSpec): Parametro relativo a specifica (`spec`).

        Returns:
            dict: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        client = CoreApiClient()
        opts = spec.options or {}
        delivery_channel = str(opts.get("delivery_channel") or "").strip() or None
        recipients = str(opts.get("recipients") or "").strip() or None
        whatsapp_recipients = str(opts.get("whatsapp_recipients") or "").strip() or None

        dispatch_table = {
            "breakfast.send_daily": lambda: client.run_breakfast_daily(
                for_day=str(opts.get("for_day") or "today"),
                update_excel=bool(opts.get("update_excel", False)),
                delivery_channel=delivery_channel,
                recipients=recipients,
                whatsapp_recipients=whatsapp_recipients,
                only_if_changed=bool(opts.get("only_if_changed", False)),
                auto_print=bool(opts.get("auto_print", False)),
                printer_name=(str(opts.get("printer_name") or "").strip() or None),
                trigger_source="ui",
            ),
            "breakfast.send_forecast": lambda: client.run_breakfast_forecast(
                start_day=str(opts.get("start_day") or "tomorrow"),
                days_count=max(1, min(14, int(opts.get("days_count") or 7))),
                delivery_channel=delivery_channel,
                recipients=recipients,
                whatsapp_recipients=whatsapp_recipients,
                only_if_changed=bool(opts.get("only_if_changed", False)),
                auto_print=bool(opts.get("auto_print", False)),
                printer_name=(str(opts.get("printer_name") or "").strip() or None),
                trigger_source="ui",
            ),
            "breakfast.send_weekly": lambda: client.run_breakfast_weekly(
                delivery_channel=delivery_channel,
                recipients=recipients,
                whatsapp_recipients=whatsapp_recipients,
                only_if_changed=bool(opts.get("only_if_changed", False)),
                trigger_source="ui",
            ),
            "options.check_expired": lambda: client.run_options_check_expired(
                notify=bool(opts.get("notify", True)),
                delivery_channel=delivery_channel,
                recipients=recipients,
                whatsapp_recipients=whatsapp_recipients,
                report_only_on_activity=bool(opts.get("report_only_on_activity", True)),
                trigger_source="ui",
            ),
            "housekeeping.send_daily": lambda: client.run_housekeeping_daily(
                for_day=str(opts.get("for_day") or "tomorrow"),
                include_maintenance=bool(opts.get("include_maintenance", True)),
                delivery_channel=delivery_channel,
                recipients=recipients,
                whatsapp_recipients=whatsapp_recipients,
                only_if_changed=bool(opts.get("only_if_changed", False)),
                trigger_source="ui",
            ),
            "db.backup": lambda: client.run_db_backup(
                output_dir=(str(opts.get("output_dir") or "").strip() or None),
                retention_days=int(opts.get("retention_days") or 30),
                delivery_channel=delivery_channel,
                recipients=recipients,
                whatsapp_recipients=whatsapp_recipients,
                trigger_source="ui",
            ),
        }
        runner = dispatch_table.get(spec.job_key)
        return runner() if runner is not None else {"ok": False, "summary": f"Job non supportato: {spec.job_key}"}

    def _on_run_now(self) -> None:
        """Gestisce l'evento o il callback relativo a esecuzione immediatamente (`_on_run_now`) di `SchedulerSettingsWidget`.
        """
        if self._run_worker is not None and self._run_worker.isRunning():
            return
        if not self._validate_editor_delivery_inputs():
            return
        spec = self.build_spec_from_editor()
        if spec is None:
            return
        pkg = _get_scheduler_pkg()
        if is_http_thin_client() or pkg is None:
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.update_scheduler_task(spec.task_id, spec.to_dict())
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Avvio Task"),
                    self.tr("Impossibile salvare i parametri prima dell'esecuzione sul Server:\n{err}").format(err=exc),
                )
                return
            finally:
                sdk.close()
        else:
            pkg.save_task_spec(spec)
        self.run_now_btn.setEnabled(False)
        worker = BackgroundTask(
            lambda: self._execute_spec_sync(spec),
            error_fallback=lambda exc: {"ok": False, "summary": str(exc), "error_message": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(self._on_run_now_finished)
        worker.finished.connect(worker.deleteLater)
        self._run_worker = worker
        worker.start()

    def _on_run_now_finished(self, result: dict) -> None:
        """Gestisce l'evento o il callback relativo a esecuzione immediatamente completato (`_on_run_now_finished`) di `SchedulerSettingsWidget`.

        Args:
            result (dict): Parametro relativo a risultato (`result`).
        """
        self._run_worker = None
        self.run_now_btn.setEnabled(True)
        base = next((s for s in self._specs if s.task_id == self._current_task_id), None)
        if base is not None:
            self._refresh_last_dispatch_info(base.job_key)
        self._refresh_dispatches_table()
        summary = str(result.get("summary") or "")
        if result.get("ok"):
            QMessageBox.information(self, self.tr("Esecuzione Completata"), summary)
        else:
            err = str(result.get("error_message") or summary)
            QMessageBox.warning(self, self.tr("Esecuzione Fallita"), err)

    def _refresh_automation_banner(self) -> None:
        """Aggiorna e sincronizza automazione banner (`_refresh_automation_banner`) di `SchedulerSettingsWidget`.
        """
        if is_http_thin_client():
            try:
                srv_h = CoreApiClient(max_retries=0).check_health(timeout=2.5) or {}
                details = srv_h.get("details") if isinstance(srv_h.get("details"), dict) else {}
                unlocked = bool(
                    srv_h.get("status") == "ok"
                    and details.get("desktop_unlocked", srv_h.get("desktop_unlocked", False))
                )
            except Exception:
                unlocked = False
        else:
            desk = get_desktop_session_state()
            unlocked = bool(desk.get("interactive_session") and desk.get("desktop_unlocked"))
        if unlocked:
            self.desktop_status_lbl.setText(self.tr("Desktop WhatsApp: ● Sbloccato / Pronto"))
            self.desktop_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #15803d;")
        else:
            self.desktop_status_lbl.setText(self.tr("Desktop WhatsApp: ● Bloccato (Lock Screen)"))
            self.desktop_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b91c1c;")

        if is_http_thin_client():
            try:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    items = sdk.core.list_delivery_outbox(status="PENDING,FAILED_EXPIRED", limit=100).get("items") or []
                finally:
                    sdk.close()
            except Exception as exc:
                logger.debug("Unable to load remote delivery outbox count: %s", exc)
                items = []
        else:
            try:
                from core.db.delivery_outbox import DeliveryOutboxStore

                items = DeliveryOutboxStore.list_items(status="PENDING,FAILED_EXPIRED", limit=100)
            except Exception as exc:
                logger.debug("Unable to load delivery outbox count locally: %s", exc)
                items = []
        pending_cnt = sum(1 for x in items if x.get("status") == "PENDING")
        expired_cnt = sum(1 for x in items if x.get("status") == "FAILED_EXPIRED")
        if expired_cnt > 0:
            self.outbox_status_lbl.setText(
                self.tr("Coda WhatsApp: {p} in attesa | {e} scaduti").format(p=pending_cnt, e=expired_cnt)
            )
            self.outbox_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b91c1c;")
        elif pending_cnt > 0:
            self.outbox_status_lbl.setText(
                self.tr("Coda WhatsApp: {p} in attesa di consegna").format(p=pending_cnt)
            )
            self.outbox_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #b45309;")
        else:
            self.outbox_status_lbl.setText(self.tr("Coda WhatsApp (Outbox): 0 in attesa"))
            self.outbox_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #15803d;")

    def _on_retry_outbox_now(self) -> None:
        """Gestisce l'evento o il callback relativo a nuovo tentativo coda di invio outbox immediatamente (`_on_retry_outbox_now`) di `SchedulerSettingsWidget`.
        """
        self.retry_outbox_btn.setEnabled(False)
        worker = BackgroundTask(
            lambda: CoreApiClient().process_pending_deliveries(),
            error_fallback=lambda exc: {"ok": False, "error": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(self._on_retry_outbox_done)
        worker.finished.connect(worker.deleteLater)
        self._outbox_worker = worker
        worker.start()

    def _on_retry_outbox_done(self, res: dict[str, Any]) -> None:
        """Gestisce l'evento o il callback relativo a nuovo tentativo coda di invio outbox done (`_on_retry_outbox_done`) di `SchedulerSettingsWidget`.

        Args:
            res (dict[str, Any]): Oggetto risultato restituito dall'operazione precedente.
        """
        self._outbox_worker = None
        self.retry_outbox_btn.setEnabled(True)
        self._refresh_automation_banner()
        self._refresh_dispatches_table()
        if not res.get("ok"):
            QMessageBox.warning(
                self,
                self.tr("Coda WhatsApp"),
                self.tr("Impossibile elaborare la coda: {err}").format(err=res.get("error") or "Servizio non attivo"),
            )
            return
        QMessageBox.information(
            self,
            self.tr("Coda WhatsApp Elaborata"),
            self.tr(
                "Controllate: {checked}\nConsegnate ora: {delivered}\nAncora in attesa: {retried}\nScadute: {expired}"
            ).format(
                checked=int(res.get("checked") or 0),
                delivered=int(res.get("delivered") or 0),
                retried=int(res.get("retried") or 0),
                expired=int(res.get("expired") or 0),
            ),
        )

    @staticmethod
    def run_diagnostics_probe() -> dict[str, Any]:
        """Esegue la procedura di diagnostica sonda di verifica (`run_diagnostics_probe`) di `SchedulerSettingsWidget`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        out: dict[str, Any] = {
            "core_ok": False,
            "core_detail": "",
            "scheduler_running": None,
            "scheduler_detail": "",
            "pms_ok": False,
            "pms_detail": "",
            "messaging_ok": False,
            "desktop_unlocked": False,
            "autostart_ok": False,
            "autostart_detail": "",
            "pending_count": 0,
            "expired_count": 0,
        }
        sys_svcs: dict[str, Any] = {}
        try:
            sys_h = CoreApiClient(max_retries=0).system_health(timeout=3.5)
            out["core_ok"] = True
            sys_svcs = sys_h.get("services") or {}
            out["core_detail"] = "ONLINE" if sys_h.get("ok") else f"Parziale ({len(sys_svcs)} servizi)"
        except Exception as exc:
            out["core_detail"] = f"OFFLINE ({exc})"

        try:
            pms_st = PmsServiceClient(max_retries=0).session_status()
            out["pms_ok"] = bool(pms_st.get("configured") and pms_st.get("has_cached_token"))
            out["pms_detail"] = (
                "Token attivo" if pms_st.get("has_cached_token") else "Sessione PMS da autenticare"
            )
        except Exception as exc:
            out["pms_detail"] = f"OFFLINE ({exc})"

        if is_http_thin_client():
            try:
                srv_h = CoreApiClient(max_retries=0).check_health(timeout=2.5) or {}
                h_det = srv_h.get("details") if isinstance(srv_h.get("details"), dict) else {}
                msg_svc = sys_svcs.get("messaging") if isinstance(sys_svcs.get("messaging"), dict) else {}
                out["messaging_ok"] = bool(
                    msg_svc.get("reachable", h_det.get("whatsapp_bridge_reachable", False))
                )
                out["desktop_unlocked"] = bool(h_det.get("desktop_unlocked", False))
            except Exception as exc:
                logger.debug("Remote health probe error: %s", exc)
                out["messaging_ok"] = False
                out["desktop_unlocked"] = False
        else:
            try:
                msg_h = MessagingServiceClient(max_retries=0).check_health(timeout=2.5)
                out["messaging_ok"] = bool(msg_h.get("status") == "ok")
                out["desktop_unlocked"] = bool(msg_h.get("desktop_unlocked", True))
            except Exception as exc:
                logger.debug("Messaging health probe fallback to local desktop state: %s", exc)
                desk = get_desktop_session_state()
                out["desktop_unlocked"] = bool(desk.get("desktop_unlocked", True))

        try:
            pkg = _get_scheduler_pkg()
            if is_http_thin_client() or pkg is None:
                out["autostart_ok"] = out["core_ok"]
                out["autostart_detail"] = "Gestito dal Server" if out["core_ok"] else "Server non raggiungibile"
            else:
                as_map = pkg.query_microservices_autostart_status()
                auto_st = as_map.get("autostart")
                boot_st = as_map.get("boot")
                out["autostart_ok"] = bool(auto_st and auto_st.registered and auto_st.enabled)
                if boot_st and boot_st.registered:
                    out["autostart_detail"] = "Boot + Logon configurati"
                elif out["autostart_ok"]:
                    out["autostart_detail"] = "Logon + Watchdog 5m attivo"
                else:
                    out["autostart_detail"] = "Non configurato"
        except Exception as exc:
            out["autostart_detail"] = f"Errore verifica ({exc})"

        if is_http_thin_client():
            try:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    if hasattr(sdk.core, "list_scheduler_tasks"):
                        sched_res = sdk.core.list_scheduler_tasks() or {}
                        sched_running = bool(sched_res.get("scheduler_running", False))
                        out["scheduler_running"] = sched_running
                        if sched_running:
                            out["scheduler_detail"] = "Attivo sul Server"
                        elif sched_res.get("scheduler_disabled_by_env"):
                            out["scheduler_detail"] = "Bloccato da PAOLOSOFT_DISABLE_INTERNAL_SCHEDULER=1"
                        elif sched_res.get("scheduler_engine_enabled") is False:
                            out["scheduler_detail"] = "Spento (scheduler_engine_enabled=false in config.json)"
                        else:
                            out["scheduler_detail"] = "Spento sul Server"
                    items = sdk.core.list_delivery_outbox(status="PENDING,FAILED_EXPIRED", limit=100).get("items") or []
                finally:
                    sdk.close()
            except Exception as exc:
                logger.debug("Ignoring remote delivery outbox probe error: %s", exc)
                items = []
        else:
            try:
                from core.db.delivery_outbox import DeliveryOutboxStore

                items = DeliveryOutboxStore.list_items(status="PENDING,FAILED_EXPIRED", limit=100)
            except Exception as exc:
                logger.debug("Ignoring delivery outbox probe error: %s", exc)
                items = []
        out["pending_count"] = sum(1 for x in items if x.get("status") == "PENDING")
        out["expired_count"] = sum(1 for x in items if x.get("status") == "FAILED_EXPIRED")
        return out

    def _on_run_diagnostics(self) -> None:
        """Gestisce l'evento o il callback relativo a esecuzione diagnostica (`_on_run_diagnostics`) di `SchedulerSettingsWidget`.
        """
        self.diagnostics_btn.setEnabled(False)
        worker = BackgroundTask(
            self.run_diagnostics_probe,
            error_fallback=lambda exc: {"core_ok": False, "core_detail": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(self._on_diagnostics_done)
        worker.finished.connect(worker.deleteLater)
        self._diag_worker = worker
        worker.start()

    def _on_diagnostics_done(self, d: dict[str, Any]) -> None:
        """Gestisce l'evento o il callback relativo a diagnostica done (`_on_diagnostics_done`) di `SchedulerSettingsWidget`.

        Args:
            d (dict[str, Any]): Parametro relativo a d (`d`).
        """
        self._diag_worker = None
        self.diagnostics_btn.setEnabled(True)
        self._refresh_automation_banner()
        core_ep_display = (
            get_active_server_profile().server_url
            if is_http_thin_client()
            else get_service_endpoint("core_api")
        )
        lines = [
            f"• Core API ({core_ep_display}): {'🟢 ' if d.get('core_ok') else '🔴 '}{d.get('core_detail')}",
        ]
        if d.get("scheduler_running") is not None:
            lines.append(
                f"• Scheduler Automatico Server: {'🟢 ' if d.get('scheduler_running') else '🔴 '}{d.get('scheduler_detail')}"
            )
        lines.extend(
            [
                f"• PMS TeamSystem: {'🟢 ' if d.get('pms_ok') else '🟡 '}{d.get('pms_detail')}",
                f"• Messaging / WhatsApp: {'🟢 ONLINE' if d.get('messaging_ok') else '🔴 OFFLINE'} | "
                f"Desktop: {'🟢 Sbloccato' if d.get('desktop_unlocked') else '🔴 Bloccato'}",
                f"• Auto-Avvio Windows: {'🟢 ' if d.get('autostart_ok') else '🔴 '}{d.get('autostart_detail')}",
                f"• Coda Outbox WhatsApp: {d.get('pending_count', 0)} in attesa, {d.get('expired_count', 0)} scaduti",
            ]
        )
        all_green = bool(
            d.get("core_ok")
            and (d.get("scheduler_running") is not False)
            and d.get("messaging_ok")
            and d.get("desktop_unlocked")
            and d.get("autostart_ok")
            and not d.get("expired_count")
        )
        title = self.tr("Diagnostica Automazione")
        text = "\n".join(lines)
        if all_green:
            QMessageBox.information(self, title, text)
        else:
            QMessageBox.warning(self, title, text)

    def shutdown(self) -> None:
        """Esegue l'operazione di arresto (`shutdown`) di `SchedulerSettingsWidget`."""
        self._run_worker = stop_background_task(self._run_worker)
        self._outbox_worker = stop_background_task(getattr(self, "_outbox_worker", None))
        self._diag_worker = stop_background_task(getattr(self, "_diag_worker", None))
        self._toggle_sched_worker = stop_background_task(getattr(self, "_toggle_sched_worker", None))
        if hasattr(self, "_task_manager"):
            self._task_manager.shutdown()
