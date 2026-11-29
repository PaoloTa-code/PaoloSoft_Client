"""Modulo `ui/settings/microservices_widget.py` dedicato a microservizi widget grafico (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import importlib.util
import os
from types import SimpleNamespace
from typing import Any, Optional
from urllib.parse import urlparse

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client_config import is_http_thin_client
from core.config import (
    MICROSERVICE_PORT_DEFAULTS,
    UNIFIED_SERVER_SERVICES,
    get_microservices_config,
    get_tray_notifications_config,
    save_microservices_config,
    save_tray_notifications_config,
)
from core.paths import app_dir
from microservices.clients import CoreApiClient, MessagingServiceClient
from ui.button_styles import apply_button_style
from ui.shell.async_runner import BackgroundTask, TaskManager, stop_background_task


def _extract_endpoint_port(url: str, fallback_port: int) -> int:
    """Estrae la porta TCP dall'URL endpoint configurato con fallback alla porta predefinita (`_extract_endpoint_port`).

    Args:
        url (str): URL completo dell'endpoint HTTP/HTTPS (es. `'http://127.0.0.1:27500'`).
        fallback_port (int): Porta predefinita da restituire se l'URL è vuoto o non parsabile.

    Returns:
        int: Porta numerica attiva associata all'endpoint.
    """
    raw = (url or "").strip()
    if not raw:
        return int(fallback_port)
    try:
        parsed = urlparse(raw if "://" in raw else f"http://{raw}")
        if parsed.port is not None:
            return int(parsed.port)
        if parsed.scheme == "https":
            return 443
        if parsed.scheme == "http":
            return 80
    except ValueError:
        pass
    return int(fallback_port)

def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza la presenza di moduli scheduler locali escludendo namespace residui (`_has_module_spec`).

    Args:
        module_name (str): Nome del modulo da controllare.

    Returns:
        bool: `True` se disponibile come modulo reale.
    """
    try:
        spec = importlib.util.find_spec(module_name)
        return spec is not None and bool(getattr(spec, "origin", None))
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


DEFAULT_RUNTIME_SERVICE_KEYS: tuple[str, ...] = ("core_api", "messaging")
_HAS_LOCAL_SCHEDULER = _has_module_spec("services.scheduler")

_RUNTIME_DISPLAY_NAMES = {
    "core_api": "Server Unificato Core/PMS/Payments/Email/Documents",
    "messaging": "Desktop Agent WhatsApp Bridge",
}
_ACTIVE_RUNTIME_SPECS = tuple(
    SimpleNamespace(
        key=k,
        default_port=MICROSERVICE_PORT_DEFAULTS[k],
        display_name=_RUNTIME_DISPLAY_NAMES.get(k, k),
    )
    for k in DEFAULT_RUNTIME_SERVICE_KEYS
)


def _get_scheduler_module() -> Any:
    """Importa in modo lazy `services.scheduler` solo se installato (`_get_scheduler_module`).

    Returns:
        Any: Modulo `services.scheduler` completo oppure `None` su Thin Client puro.
    """
    if not _HAS_LOCAL_SCHEDULER:
        return None
    try:
        import services.scheduler as _sched

        if not hasattr(_sched, "query_microservices_autostart_status"):
            return None
        return _sched
    except ImportError:
        return None


def query_microservices_autostart_status() -> dict[str, Any]:
    """Interroga lo stato di auto-avvio Windows dei microservizi in modo lazy (`query_microservices_autostart_status`).

    Returns:
        dict[str, Any]: Mappa stato task di auto-avvio, oppure dizionario vuoto su Thin Client HTTP.
    """
    sched = _get_scheduler_module()
    if sched is None:
        return {}
    return sched.query_microservices_autostart_status()


def register_microservices_autostart_tasks(**kwargs: Any) -> tuple[bool, str]:
    """Registra i task Windows di auto-avvio microservizi in modo lazy (`register_microservices_autostart_tasks`).

    Args:
        **kwargs (Any): Parametri nominali inoltrati a `services.scheduler.register_microservices_autostart_tasks`.

    Returns:
        tuple[bool, str]: Coppia `(esito, messaggio)` della registrazione Windows.
    """
    sched = _get_scheduler_module()
    if sched is None:
        return False, "Scheduler locale non disponibile in modalità Thin Client."
    return sched.register_microservices_autostart_tasks(**kwargs)


def unregister_microservices_autostart_tasks(**kwargs: Any) -> tuple[bool, str]:
    """Rimuove i task Windows di auto-avvio microservizi in modo lazy (`unregister_microservices_autostart_tasks`).

    Args:
        **kwargs (Any): Parametri nominali inoltrati a `services.scheduler.unregister_microservices_autostart_tasks`.

    Returns:
        tuple[bool, str]: Coppia `(esito, messaggio)` della rimozione Windows.
    """
    sched = _get_scheduler_module()
    if sched is None:
        return False, "Scheduler locale non disponibile in modalità Thin Client."
    return sched.unregister_microservices_autostart_tasks(**kwargs)


class MicroservicesSettingsWidget(QWidget):
    """Componente grafico PyQt6 `MicroservicesSettingsWidget` dedicato a microservizi impostazioni widget grafico (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        _health_worker (Optional[BackgroundTask]): Parametro relativo a stato di salute (/health) thread worker (`_health_worker`).
        _start_worker (Optional[BackgroundTask]): Parametro relativo a avvio thread worker (`_start_worker`).
        _task_manager: Parametro relativo a task asincrono / schedulato gestore (`_task_manager`).
        _service_inputs (dict[str, tuple[QComboBox, QLineEdit, QLabel]]): Parametro relativo a servizio campi di input (`_service_inputs`).
        _runs_cache (list[dict]): Parametro relativo a esecuzioni cache (`_runs_cache`).
    """

    _run_async: bool = True

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Inizializza una nuova istanza di `MicroservicesSettingsWidget` configurando lo stato interno e le dipendenze.

        Args:
            parent (Optional[QWidget]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self._health_worker: Optional[BackgroundTask] = None
        self._start_worker: Optional[BackgroundTask] = None
        self._task_manager = TaskManager(self)
        self._service_inputs: dict[str, tuple[QComboBox, QLineEdit, QLabel]] = {}
        self._service_label_items: dict[str, QTableWidgetItem] = {}
        self._runs_cache: list[dict] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Esegue l'operazione di configurazione interfaccia utente (UI) (`_setup_ui`) di `MicroservicesSettingsWidget`.
        """
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Card 1: Microservices Mode & Endpoints
        self._ms_group = QGroupBox(
            self.tr("Architettura Consolidata: Server Unificato (:{core_port}) + Desktop Agent (:{msg_port})").format(
                core_port=MICROSERVICE_PORT_DEFAULTS["core_api"],
                msg_port=MICROSERVICE_PORT_DEFAULTS["messaging"],
            )
        )
        self._ms_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        ms_layout = QVBoxLayout(self._ms_group)
        ms_layout.setSpacing(8)

        top_form = QFormLayout()
        top_form.setHorizontalSpacing(14)
        self.global_mode_combo = QComboBox()
        self.global_mode_combo.addItem(self.tr("Microservizi HTTP / LAN (http — client/server)"), "http")
        self.bind_host_edit = QLineEdit()
        self.bind_host_edit.setPlaceholderText("127.0.0.1 oppure 0.0.0.0 per LAN")
        top_form.addRow(self.tr("Modalità Client Globale:"), self.global_mode_combo)
        top_form.addRow(self.tr("Bind Host Server Locale:"), self.bind_host_edit)
        ms_layout.addLayout(top_form)

        self.services_table = QTableWidget(len(_ACTIVE_RUNTIME_SPECS), 5)
        self.services_table.setHorizontalHeaderLabels(
            [
                self.tr("Servizio"),
                self.tr("Modalità"),
                self.tr("Endpoint URL"),
                self.tr("Stato Live"),
                self.tr("API Docs"),
            ]
        )
        self.services_table.verticalHeader().setVisible(False)
        self.services_table.setMinimumHeight(110)
        hdr = self.services_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)

        for row_idx, spec in enumerate(_ACTIVE_RUNTIME_SPECS):
            label_txt = (
                f"core_api (:{spec.default_port}) — Server Unificato"
                if spec.key == "core_api"
                else f"messaging (:{spec.default_port}) — Desktop Agent"
            )
            lbl_item = QTableWidgetItem(label_txt)
            lbl_item.setToolTip(spec.display_name)
            lbl_item.setFlags(lbl_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.services_table.setItem(row_idx, 0, lbl_item)
            self._service_label_items[spec.key] = lbl_item

            mode_cmb = QComboBox()
            mode_cmb.addItem(self.tr("Globale (http)"), "")
            mode_cmb.addItem("http", "http")
            self.services_table.setCellWidget(row_idx, 1, mode_cmb)

            url_edit = QLineEdit()
            url_edit.textChanged.connect(lambda _txt="": self._refresh_service_port_labels())
            self.services_table.setCellWidget(row_idx, 2, url_edit)

            status_lbl = QLabel(self.tr("Non verificato"))
            status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            status_lbl.setStyleSheet("color: #64748b; padding: 2px 6px;")
            self.services_table.setCellWidget(row_idx, 3, status_lbl)

            docs_btn = QPushButton("Swagger /docs")
            docs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            docs_btn.clicked.connect(lambda _chk=False, k=spec.key: self._open_swagger(k))
            self.services_table.setCellWidget(row_idx, 4, docs_btn)

            self._service_inputs[spec.key] = (mode_cmb, url_edit, status_lbl)

        ms_layout.addWidget(self.services_table)

        btn_row = QHBoxLayout()
        self.save_ms_btn = QPushButton(self.tr("💾 Salva Impostazioni"))
        apply_button_style(self.save_ms_btn, "#16a34a", padding_v=6, padding_h=12, radius=4)
        self.save_ms_btn.clicked.connect(self._on_save_config)
        btn_row.addWidget(self.save_ms_btn)

        self.check_health_btn = QPushButton(self.tr("🔄 Verifica Salute (/health)"))
        self.check_health_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_health_btn.clicked.connect(self.check_health_async)
        btn_row.addWidget(self.check_health_btn)

        self.start_local_btn = QPushButton(self.tr("▶ Avvia Servizi Locali"))
        self.start_local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_local_btn.clicked.connect(self._on_start_local)
        btn_row.addWidget(self.start_local_btn)

        self.stop_local_btn = QPushButton(self.tr("⏹ Ferma Servizi Locali"))
        self.stop_local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_local_btn.clicked.connect(self._on_stop_local)
        btn_row.addWidget(self.stop_local_btn)

        self.gen_scripts_btn = QPushButton(self.tr("📜 Script Windows Services..."))
        self.gen_scripts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.gen_scripts_btn.clicked.connect(self._on_generate_scripts)
        btn_row.addWidget(self.gen_scripts_btn)
        btn_row.addStretch(1)
        ms_layout.addLayout(btn_row)

        # Auto-Start at Windows Reboot / Logon Panel
        auto_box = QFrame()
        auto_box.setStyleSheet(
            "QFrame { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px; }"
        )
        auto_lay = QVBoxLayout(auto_box)
        auto_lay.setSpacing(6)

        auto_top = QHBoxLayout()
        auto_title = QLabel(self.tr("Auto-Avvio al Riavvio Windows:"))
        auto_title.setStyleSheet("font-weight: bold; border: none; color: #0f172a;")
        self.autostart_status_lbl = QLabel(self.tr("Verifica in corso..."))
        self.autostart_status_lbl.setStyleSheet("border: none; color: #64748b; font-weight: bold;")
        auto_top.addWidget(auto_title)
        auto_top.addWidget(self.autostart_status_lbl, 1)
        auto_lay.addLayout(auto_top)

        auto_actions = QHBoxLayout()
        self.autostart_boot_chk = QCheckBox(
            self.tr("Includi avvio al Boot prima del login (richiede Amministratore)")
        )
        self.install_autostart_btn = QPushButton(self.tr("🚀 Attiva Auto-Avvio al Riavvio"))
        apply_button_style(self.install_autostart_btn, "#0284c7", padding_v=5, padding_h=10, radius=4)
        self.install_autostart_btn.clicked.connect(self._on_install_autostart)
        self.remove_autostart_btn = QPushButton(self.tr("Rimuovi Auto-Avvio"))
        self.remove_autostart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_autostart_btn.clicked.connect(self._on_remove_autostart)
        auto_actions.addWidget(self.install_autostart_btn)
        auto_actions.addWidget(self.remove_autostart_btn)
        auto_actions.addWidget(self.autostart_boot_chk, 1)
        auto_lay.addLayout(auto_actions)
        ms_layout.addWidget(auto_box)

        layout.addWidget(self._ms_group)

        # Card 2: Tray Notifications & Job Runs History
        hist_group = QGroupBox(self.tr("Notifiche System Tray (vicino orologio) & Cronologia Job"))
        hist_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        hist_layout = QVBoxLayout(hist_group)
        hist_layout.setSpacing(8)

        notif_row = QHBoxLayout()
        self.tray_enabled_chk = QCheckBox(self.tr("Mostra notifiche Windows in basso a destra (vicino all'orologio)"))
        self.tray_success_chk = QCheckBox(self.tr("Notifica anche i job completati con successo"))
        self.tray_poll_spin = QSpinBox()
        self.tray_poll_spin.setRange(5, 3600)
        self.tray_poll_spin.setSuffix(" s")
        notif_row.addWidget(self.tray_enabled_chk)
        notif_row.addWidget(self.tray_success_chk)
        notif_row.addWidget(QLabel(self.tr("Controllo ogni:")))
        notif_row.addWidget(self.tray_poll_spin)
        notif_row.addStretch(1)
        hist_layout.addLayout(notif_row)

        filter_row = QHBoxLayout()
        self.runs_filter_combo = QComboBox()
        self.runs_filter_combo.addItem(self.tr("Tutte le esecuzioni"), "all")
        self.runs_filter_combo.addItem(self.tr("Solo Errori"), "ERROR")
        self.runs_filter_combo.addItem(self.tr("Solo Non Lette"), "unack")
        self.runs_filter_combo.currentIndexChanged.connect(self.refresh_job_runs)
        filter_row.addWidget(QLabel(self.tr("Filtro:")))
        filter_row.addWidget(self.runs_filter_combo)

        self.refresh_runs_btn = QPushButton(self.tr("🔄 Aggiorna Cronologia"))
        self.refresh_runs_btn.clicked.connect(self.refresh_job_runs)
        filter_row.addWidget(self.refresh_runs_btn)

        self.ack_all_btn = QPushButton(self.tr("✓ Segna Tutte come Lette"))
        self.ack_all_btn.clicked.connect(self._on_ack_all)
        filter_row.addWidget(self.ack_all_btn)
        filter_row.addStretch(1)
        hist_layout.addLayout(filter_row)

        self.runs_table = QTableWidget(0, 6)
        self.runs_table.setHorizontalHeaderLabels(
            [
                self.tr("Data/Ora"),
                self.tr("Job"),
                self.tr("Origine"),
                self.tr("Stato"),
                self.tr("Riepilogo"),
                self.tr("Letta"),
            ]
        )
        self.runs_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.runs_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.runs_table.verticalHeader().setVisible(False)
        self.runs_table.setMinimumHeight(190)
        r_hdr = self.runs_table.horizontalHeader()
        r_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        r_hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.runs_table.doubleClicked.connect(self._on_run_double_clicked)
        hist_layout.addWidget(self.runs_table)

        layout.addWidget(hist_group)
        layout.addStretch(1)
        scroll.setWidget(container)
        outer.addWidget(scroll)

    def _refresh_service_port_labels(self) -> None:
        """Aggiorna le etichette porta nella tabella servizi e nel titolo sezione dagli Endpoint URL attivi (`_refresh_service_port_labels`)."""
        ports: dict[str, int] = {}
        for spec in _ACTIVE_RUNTIME_SPECS:
            entry = self._service_inputs.get(spec.key)
            url_txt = entry[1].text().strip() if entry is not None else ""
            active_port = _extract_endpoint_port(url_txt, spec.default_port)
            ports[spec.key] = active_port
            lbl_item = self._service_label_items.get(spec.key)
            if lbl_item is not None:
                lbl_item.setText(
                    f"core_api (:{active_port}) — Server Unificato"
                    if spec.key == "core_api"
                    else f"messaging (:{active_port}) — Desktop Agent"
                )
        if hasattr(self, "_ms_group"):
            core_port = ports.get("core_api", MICROSERVICE_PORT_DEFAULTS["core_api"])
            msg_port = ports.get("messaging", MICROSERVICE_PORT_DEFAULTS["messaging"])
            self._ms_group.setTitle(
                self.tr("Architettura Consolidata: Server Unificato (:{core_port}) + Desktop Agent (:{msg_port})").format(
                    core_port=core_port,
                    msg_port=msg_port,
                )
            )

    def load_data(self) -> None:
        """Carica e inizializza dati (`load_data`) di `MicroservicesSettingsWidget`."""
        cfg = get_microservices_config()
        idx_mode = self.global_mode_combo.findData(cfg["mode"])
        self.global_mode_combo.setCurrentIndex(max(0, idx_mode))
        self.bind_host_edit.setText(cfg["bind_host"])

        thin_server_url = ""
        if is_http_thin_client():
            try:
                from api_sdk.client_config import get_active_server_profile

                thin_server_url = (get_active_server_profile().server_url or "").strip().rstrip("/")
            except Exception:
                thin_server_url = ""

        for key, (mode_cmb, url_edit, _lbl) in self._service_inputs.items():
            ov_mode = cfg["service_modes"].get(key, "")
            idx = mode_cmb.findData(ov_mode)
            mode_cmb.setCurrentIndex(max(0, idx))
            resolved_ep = thin_server_url or cfg["endpoints"].get(key, f"http://127.0.0.1:{MICROSERVICE_PORT_DEFAULTS[key]}")
            url_edit.blockSignals(True)
            url_edit.setText(resolved_ep)
            url_edit.blockSignals(False)

        self._refresh_service_port_labels()

        notif = get_tray_notifications_config()
        self.tray_enabled_chk.setChecked(bool(notif["tray_enabled"]))
        self.tray_success_chk.setChecked(bool(notif["notify_on_success"]))
        self.tray_poll_spin.setValue(int(notif["tray_poll_seconds"]))

        self.refresh_autostart_status()
        self.refresh_job_runs()

    def _collect_patch(self) -> dict:
        """Analizza ed estrae aggiornamento parziale (`_collect_patch`) di `MicroservicesSettingsWidget`.

        Returns:
            dict: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        endpoints = {}
        service_modes = {}
        for key, (mode_cmb, url_edit, _lbl) in self._service_inputs.items():
            ep_val = url_edit.text().strip()
            mode_val = str(mode_cmb.currentData() or "")
            endpoints[key] = ep_val
            service_modes[key] = mode_val
            if key == "core_api" and ep_val:
                for unified_key in UNIFIED_SERVER_SERVICES:
                    endpoints.setdefault(unified_key, ep_val)
                    service_modes.setdefault(unified_key, mode_val)
        return {
            "mode": "http",
            "bind_host": self.bind_host_edit.text().strip() or "127.0.0.1",
            "endpoints": endpoints,
            "service_modes": service_modes,
        }

    def _on_save_config(self) -> None:
        """Gestisce l'evento o il callback relativo a salvataggio configurazione (`_on_save_config`) di `MicroservicesSettingsWidget`.
        """
        save_microservices_config(self._collect_patch())
        save_tray_notifications_config(
            tray_enabled=self.tray_enabled_chk.isChecked(),
            tray_poll_seconds=int(self.tray_poll_spin.value()),
            notify_on_success=self.tray_success_chk.isChecked(),
        )
        QMessageBox.information(
            self,
            self.tr("Impostazioni Salvate"),
            self.tr("Configurazione microservizi e notifiche System Tray salvata."),
        )

    def _open_swagger(self, service_key: str) -> None:
        """Avvia, configura o prepara swagger (`_open_swagger`) di `MicroservicesSettingsWidget`.

        Args:
            service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).
        """
        _cmb, url_edit, _lbl = self._service_inputs[service_key]
        base = url_edit.text().strip().rstrip("/")
        if base:
            QDesktopServices.openUrl(QUrl(f"{base}/docs"))

    def _probe_remote_health(self) -> list[dict]:
        """Verifica stato HTTP reale del Server Unificato e del Desktop Agent WhatsApp (`_probe_remote_health`).

        Returns:
            list[dict]: Lista righe stato compatibili con `_on_health_ready`.
        """
        cfg = get_microservices_config()
        core_ep = str(cfg["endpoints"].get("core_api") or "").strip().rstrip("/")
        msg_ep = str(cfg["endpoints"].get("messaging") or "").strip().rstrip("/")
        rows: list[dict] = []

        health_res: dict[str, Any] = {}
        core_http_ok = False
        try:
            health_res = CoreApiClient(max_retries=0).check_health(timeout=3.0) or {}
            core_http_ok = bool(health_res.get("status") == "ok")
        except Exception:
            core_http_ok = False

        health_details = health_res.get("details") if isinstance(health_res.get("details"), dict) else {}
        core_ok = False
        core_status_text = ""
        msg_ok: Optional[bool] = None

        try:
            res = CoreApiClient(max_retries=0).system_health(timeout=4.0) or {}
            svcs = res.get("services") if isinstance(res.get("services"), dict) else {}
            if "core_api" in svcs and isinstance(svcs["core_api"], dict):
                core_ok = bool(svcs["core_api"].get("reachable", True))
            else:
                core_ok = bool(res.get("ok") or res.get("status") == "ok" or core_http_ok)
            if "messaging" in svcs and isinstance(svcs["messaging"], dict):
                msg_ok = bool(svcs["messaging"].get("reachable", False))
        except Exception as exc:
            err_s = str(exc)
            if core_http_ok and ("401" in err_s or "UNAUTHORIZED" in err_s.upper() or "token" in err_s.lower()):
                core_ok = False
                core_status_text = self.tr("⚠️ TOKEN API NON VALIDO (401)")
            else:
                core_ok = core_http_ok

        if msg_ok is None:
            if "whatsapp_bridge_reachable" in health_details:
                msg_ok = bool(health_details.get("whatsapp_bridge_reachable"))
            elif not is_http_thin_client():
                try:
                    mres = MessagingServiceClient(max_retries=0).check_health(timeout=2.5)
                    msg_ok = bool(mres.get("status") == "ok")
                except Exception:
                    msg_ok = False
            else:
                msg_ok = False

        core_row: dict[str, Any] = {"key": "core_api", "endpoint": core_ep, "healthy": core_ok}
        if core_status_text:
            core_row["status_text"] = core_status_text
        rows.append(core_row)
        rows.append({"key": "messaging", "endpoint": msg_ep, "healthy": bool(msg_ok)})
        return rows

    def check_health_async(self) -> None:
        """Verifica e valida stato di salute (/health) asincrono (`check_health_async`) di `MicroservicesSettingsWidget`.
        """
        if self._health_worker is not None and self._health_worker.isRunning():
            return
        if not is_http_thin_client():
            save_microservices_config(self._collect_patch())
        self.check_health_btn.setEnabled(False)
        sched = _get_scheduler_module()
        probe_fn = (
            self._probe_remote_health
            if (is_http_thin_client() or sched is None)
            else (lambda: sched.LocalServicesSupervisor.status())
        )
        worker = BackgroundTask(
            probe_fn,
            error_fallback=lambda _exc: [],
            parent=self,
        )
        worker.result_ready.connect(self._on_health_ready)
        worker.finished.connect(worker.deleteLater)
        self._health_worker = worker
        worker.start()

    def _on_health_ready(self, rows: list[dict]) -> None:
        """Gestisce l'evento o il callback relativo a stato di salute (/health) prontezza operativa (/ready) (`_on_health_ready`) di `MicroservicesSettingsWidget`.

        Args:
            rows (list[dict]): Parametro relativo a righe (`rows`).
        """
        self._health_worker = None
        self.check_health_btn.setEnabled(True)
        row_by_key = {str(r.get("key") or ""): r for r in rows}
        core_row = row_by_key.get("core_api")
        for key, (_cmb, url_edit, lbl) in self._service_inputs.items():
            row = row_by_key.get(key)
            if row is None and core_row is not None and key != "messaging":
                ep = url_edit.text().strip().rstrip("/")
                core_ep = str(core_row.get("endpoint") or "").strip().rstrip("/")
                if ep == core_ep or not ep:
                    row = core_row
            if row is None:
                continue
            custom_txt = str(row.get("status_text") or "").strip()
            if row.get("healthy"):
                lbl.setText(custom_txt or self.tr("● ONLINE"))
                lbl.setStyleSheet("color: #15803d; font-weight: bold;")
            else:
                lbl.setText(custom_txt or self.tr("● OFFLINE"))
                lbl.setStyleSheet(
                    "color: #b45309; font-weight: bold;"
                    if custom_txt.startswith("⚠")
                    else "color: #b91c1c; font-weight: bold;"
                )

    def _on_start_local(self) -> None:
        """Gestisce l'evento o il callback relativo a avvio locale (`_on_start_local`) di `MicroservicesSettingsWidget`.
        """
        save_microservices_config(self._collect_patch())
        sched = _get_scheduler_module()
        if is_http_thin_client() or sched is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr(
                    "In modalità Thin Client i microservizi girano centralmente sulla workstation Server.\n"
                    "Usa 'Verifica Salute (/health)' per testare la raggiungibilità di rete."
                ),
            )
            self.check_health_async()
            return
        self.start_local_btn.setEnabled(False)
        worker = BackgroundTask(
            lambda: sched.LocalServicesSupervisor.start(host=self.bind_host_edit.text().strip() or "127.0.0.1"),
            error_fallback=lambda exc: {"ok": False, "error": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(self._on_start_local_done)
        worker.finished.connect(worker.deleteLater)
        self._health_worker = worker
        worker.start()

    def _on_start_local_done(self, res: dict) -> None:
        """Gestisce l'evento o il callback relativo a avvio locale done (`_on_start_local_done`) di `MicroservicesSettingsWidget`.

        Args:
            res (dict): Oggetto risultato restituito dall'operazione precedente.
        """
        self._health_worker = None
        self.start_local_btn.setEnabled(True)
        if res.get("status"):
            self._on_health_ready(res["status"])
        QMessageBox.information(
            self,
            self.tr("Avvio Microservizi"),
            self.tr("Avviati: {started}\nGià attivi: {running}").format(
                started=", ".join(res.get("started") or []) or "-",
                running=", ".join(res.get("already_running") or []) or "-",
            ),
        )

    def _on_stop_local(self) -> None:
        """Gestisce l'evento o il callback relativo a arresto locale (`_on_stop_local`) di `MicroservicesSettingsWidget`.
        """
        sched = _get_scheduler_module()
        if is_http_thin_client() or sched is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("L'arresto dei microservizi può essere eseguito solo dalla workstation Server."),
            )
            return

        def _done(res: dict) -> None:
            """Esegue l'operazione di done (`_done`) di `MicroservicesSettingsWidget`.

            Args:
                res (dict): Oggetto risultato restituito dall'operazione precedente.
            """
            self.stop_local_btn.setEnabled(True)
            self.start_local_btn.setEnabled(True)
            self.check_health_async()
            QMessageBox.information(
                self,
                self.tr("Arresto Microservizi"),
                self.tr("Servizi fermati: {stopped}").format(
                    stopped=", ".join(res.get("stopped") or []) or "-"
                ),
            )

        if not self._run_async:
            _done(sched.LocalServicesSupervisor.stop())
            return

        self.stop_local_btn.setEnabled(False)
        self.start_local_btn.setEnabled(False)
        self._task_manager.start(
            "stop_local",
            sched.LocalServicesSupervisor.stop,
            on_result=_done,
            error_fallback=lambda _exc: {"stopped": []},
        )

    def _on_generate_scripts(self) -> None:
        """Gestisce l'evento o il callback relativo a generazione script (`_on_generate_scripts`) di `MicroservicesSettingsWidget`.
        """
        sched = _get_scheduler_module()
        if is_http_thin_client() or sched is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("Gli script NSSM / Firewall Windows vanno generati sulla workstation Server."),
            )
            return
        out_dir = QFileDialog.getExistingDirectory(
            self,
            self.tr("Seleziona cartella per script Windows Services (NSSM) & Firewall"),
            os.path.join(app_dir(), "scripts", "windows_services"),
        )
        if not out_dir:
            return
        files = sched.generate_windows_service_scripts(
            out_dir,
            bind_host=self.bind_host_edit.text().strip() or "0.0.0.0",
        )
        QMessageBox.information(
            self,
            self.tr("Script Generati"),
            self.tr("Script PowerShell creati in:\n{files}").format(files="\n".join(files)),
        )

    def refresh_autostart_status(self) -> dict:
        """Aggiorna e sincronizza avvio automatico stato (`refresh_autostart_status`) di `MicroservicesSettingsWidget`.

        Returns:
            dict: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        sched = _get_scheduler_module()
        if is_http_thin_client() or sched is None:
            self.autostart_status_lbl.setText(self.tr("● Gestito su Server / Client HTTP"))
            self.autostart_status_lbl.setStyleSheet("border: none; color: #0284c7; font-weight: bold;")
            return {}
        try:
            st_map = query_microservices_autostart_status()
        except Exception:
            st_map = {}
        auto_st = st_map.get("autostart")
        boot_st = st_map.get("boot")
        auto_ok = bool(auto_st and auto_st.registered and auto_st.enabled)
        boot_ok = bool(boot_st and boot_st.registered and boot_st.enabled)
        if boot_ok and auto_ok:
            self.autostart_status_lbl.setText(self.tr("● Attivo al Boot + Logon (Watchdog 5m)"))
            self.autostart_status_lbl.setStyleSheet("border: none; color: #15803d; font-weight: bold;")
        elif auto_ok:
            self.autostart_status_lbl.setText(self.tr("● Attivo al Logon + Watchdog 5m (+ Tray)"))
            self.autostart_status_lbl.setStyleSheet("border: none; color: #15803d; font-weight: bold;")
        elif boot_ok:
            self.autostart_status_lbl.setText(self.tr("● Solo Boot (Logon non configurato)"))
            self.autostart_status_lbl.setStyleSheet("border: none; color: #b45309; font-weight: bold;")
        else:
            self.autostart_status_lbl.setText(self.tr("● Non configurato"))
            self.autostart_status_lbl.setStyleSheet("border: none; color: #b91c1c; font-weight: bold;")
        return st_map

    def _on_install_autostart(self) -> None:
        """Gestisce l'evento o il callback relativo a installazione avvio automatico (`_on_install_autostart`) di `MicroservicesSettingsWidget`.
        """
        sched = _get_scheduler_module()
        if is_http_thin_client() or sched is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("L'auto-avvio dei microservizi va configurato sulla workstation Server."),
            )
            return
        bind_host = self.bind_host_edit.text().strip() or "0.0.0.0"
        include_boot = self.autostart_boot_chk.isChecked()

        def _work() -> tuple[bool, str]:
            """Esegue l'operazione di work (`_work`) di `MicroservicesSettingsWidget`.

            Returns:
                tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
            """
            return register_microservices_autostart_tasks(
                bind_host=bind_host,
                include_boot_headless=include_boot,
                start_tray_agent=True,
                allow_uac_elevation=True,
            )

        def _done(outcome: tuple[bool, str]) -> None:
            """Esegue l'operazione di done (`_done`) di `MicroservicesSettingsWidget`.

            Args:
                outcome (tuple[bool, str]): Parametro relativo a esito (`outcome`).
            """
            ok, msg = outcome
            self.install_autostart_btn.setEnabled(True)
            self.remove_autostart_btn.setEnabled(True)
            self.refresh_autostart_status()
            if ok:
                QMessageBox.information(self, self.tr("Auto-Avvio Attivato"), msg)
            else:
                QMessageBox.warning(self, self.tr("Avviso Auto-Avvio"), msg)

        if not self._run_async:
            _done(_work())
            return

        self.install_autostart_btn.setEnabled(False)
        self.remove_autostart_btn.setEnabled(False)
        self._task_manager.start(
            "install_autostart",
            _work,
            on_result=_done,
            error_fallback=lambda exc: (False, str(exc)),
        )

    def _on_remove_autostart(self) -> None:
        """Gestisce l'evento o il callback relativo a rimozione avvio automatico (`_on_remove_autostart`) di `MicroservicesSettingsWidget`.
        """
        sched = _get_scheduler_module()
        if is_http_thin_client() or sched is None:
            QMessageBox.information(
                self,
                self.tr("Gestione lato Server"),
                self.tr("L'auto-avvio dei microservizi può essere rimosso solo sulla workstation Server."),
            )
            return

        def _work() -> tuple[bool, str]:
            """Esegue l'operazione di work (`_work`) di `MicroservicesSettingsWidget`.

            Returns:
                tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
            """
            return unregister_microservices_autostart_tasks(allow_uac_elevation=True)

        def _done(outcome: tuple[bool, str]) -> None:
            """Esegue l'operazione di done (`_done`) di `MicroservicesSettingsWidget`.

            Args:
                outcome (tuple[bool, str]): Parametro relativo a esito (`outcome`).
            """
            ok, msg = outcome
            self.install_autostart_btn.setEnabled(True)
            self.remove_autostart_btn.setEnabled(True)
            self.refresh_autostart_status()
            if ok:
                QMessageBox.information(self, self.tr("Auto-Avvio Rimosso"), msg)
            else:
                QMessageBox.warning(self, self.tr("Errore Auto-Avvio"), msg)

        if not self._run_async:
            _done(_work())
            return

        self.install_autostart_btn.setEnabled(False)
        self.remove_autostart_btn.setEnabled(False)
        self._task_manager.start(
            "remove_autostart",
            _work,
            on_result=_done,
            error_fallback=lambda exc: (False, str(exc)),
        )

    def refresh_job_runs(self) -> None:
        """Aggiorna e sincronizza job schedulato esecuzioni (`refresh_job_runs`) di `MicroservicesSettingsWidget`.
        """
        filt = str(self.runs_filter_combo.currentData() or "all")
        try:
            client = CoreApiClient()
            if filt == "unack":
                runs = client.list_job_runs(limit=100, unacknowledged=True, include_success_notifications=True)
            elif filt == "ERROR":
                runs = client.list_job_runs(limit=100, status="ERROR")
            else:
                runs = client.list_job_runs(limit=100)
        except Exception as exc:
            if is_http_thin_client():
                runs = []
                logger.warning("Impossibile caricare la cronologia job dal Server: %s", exc)
            else:
                # Fallback to local DB view if core-api HTTP is offline while opening settings
                from core.db.job_runs import JobRunStore

                if filt == "unack":
                    runs = JobRunStore.list_unacknowledged_notifications(include_success=True, limit=100)
                elif filt == "ERROR":
                    runs = JobRunStore.list_runs(limit=100, status="ERROR")
                else:
                    runs = JobRunStore.list_runs(limit=100)

        self._runs_cache = runs
        self.runs_table.setRowCount(len(runs))
        for idx, r in enumerate(runs):
            st = str(r.get("status") or "")
            ack_txt = self.tr("Sì") if r.get("acknowledged") else self.tr("No")
            cols = (
                str(r.get("started_at") or "").replace("T", " "),
                str(r.get("job_name") or ""),
                str(r.get("trigger_source") or ""),
                st,
                str(r.get("summary") or ""),
                ack_txt,
            )
            for c_idx, val in enumerate(cols):
                item = QTableWidgetItem(val)
                if c_idx == 3:
                    if st == "ERROR":
                        item.setForeground(QColor("#b91c1c"))
                    elif st == "WARNING":
                        item.setForeground(QColor("#b45309"))
                    elif st == "SUCCESS":
                        item.setForeground(QColor("#15803d"))
                self.runs_table.setItem(idx, c_idx, item)

    def _on_ack_all(self) -> None:
        """Gestisce l'evento o il callback relativo a ack tutti gli elementi (`_on_ack_all`) di `MicroservicesSettingsWidget`.
        """
        try:
            cnt = CoreApiClient().acknowledge_all_job_runs()
        except Exception as exc:
            if is_http_thin_client():
                QMessageBox.warning(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile segnare le notifiche come lette sul Server:\n{error}").format(error=str(exc)),
                )
                return
            from core.db.job_runs import JobRunStore

            cnt = JobRunStore.acknowledge_all()
        self.refresh_job_runs()
        QMessageBox.information(
            self,
            self.tr("Notifiche Lette"),
            self.tr("Segnate come lette {count} notifiche.").format(count=cnt),
        )

    def _on_run_double_clicked(self, index) -> None:
        """Gestisce l'evento o il callback relativo a esecuzione doppio cliccato (`_on_run_double_clicked`) di `MicroservicesSettingsWidget`.

        Args:
            index: Parametro relativo a indice (`index`).
        """
        row = index.row()
        if not (0 <= row < len(self._runs_cache)):
            return
        run = self._runs_cache[row]
        err = run.get("error_message") or run.get("summary") or ""
        msg = (
            f"Job: {run.get('job_name')}\n"
            f"Stato: {run.get('status')}\n"
            f"Avvio: {run.get('started_at')}\n"
            f"Durata ms: {run.get('duration_ms')}\n\n"
            f"{err}"
        )
        QMessageBox.information(self, self.tr("Dettaglio Esecuzione Job"), msg)
        if not run.get("acknowledged") and run.get("id"):
            try:
                CoreApiClient().acknowledge_job_run(int(run["id"]))
            except Exception as exc:
                if is_http_thin_client():
                    logger.warning("Impossibile confermare lettura job #%s sul Server: %s", run.get("id"), exc)
                    return
                from core.db.job_runs import JobRunStore

                JobRunStore.acknowledge_run(int(run["id"]))
            self.refresh_job_runs()

    def shutdown(self) -> None:
        """Esegue l'operazione di arresto (`shutdown`) di `MicroservicesSettingsWidget`."""
        self._health_worker = stop_background_task(self._health_worker)
        self._start_worker = stop_background_task(self._start_worker)
        self._task_manager.shutdown()
