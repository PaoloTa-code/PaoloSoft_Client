"""Modulo `ui/settings/microservices_widget.py` dedicato a microservizi widget grafico (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any, Optional
from urllib.parse import urlparse

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client_config import get_active_server_profile
from core.config import (
    MICROSERVICE_PORT_DEFAULTS,
    UNIFIED_SERVER_SERVICES,
    get_microservices_config,
    get_tray_notifications_config,
    save_microservices_config,
    save_tray_notifications_config,
)
from core.paths import resource_path
from microservices.clients import CoreApiClient
from ui.shell.async_runner import BackgroundTask, TaskManager, stop_background_task
from .theme import (
    SETTINGS_SECTION_META,
    SettingsSectionCard,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)

logger = logging.getLogger(__name__)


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

DEFAULT_RUNTIME_SERVICE_KEYS: tuple[str, ...] = ("core_api", "messaging")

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


def query_microservices_autostart_status() -> dict[str, Any]:
    """Restituisce stato vuoto nel Thin Client HTTP: l'auto-avvio microservizi è gestito sul Server (`query_microservices_autostart_status`).

    Returns:
        dict[str, Any]: Dizionario vuoto nel Thin Client HTTP.
    """
    return {}


def register_microservices_autostart_tasks(**kwargs: Any) -> tuple[bool, str]:
    """Segnala che l'auto-avvio microservizi è configurabile solo lato Server (`register_microservices_autostart_tasks`).

    Args:
        **kwargs (Any): Parametri ignorati nel Thin Client HTTP.

    Returns:
        tuple[bool, str]: Esito negativo informativo.
    """
    _ = kwargs
    return False, "Scheduler locale non disponibile in modalità Thin Client."


def unregister_microservices_autostart_tasks(**kwargs: Any) -> tuple[bool, str]:
    """Segnala che la rimozione auto-avvio microservizi va eseguita lato Server (`unregister_microservices_autostart_tasks`).

    Args:
        **kwargs (Any): Parametri ignorati nel Thin Client HTTP.

    Returns:
        tuple[bool, str]: Esito negativo informativo.
    """
    _ = kwargs
    return False, "Scheduler locale non disponibile in modalità Thin Client."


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
        """Costruisce la pagina Microservizi con barra azioni fissa e card elevate (`_setup_ui`)."""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        meta = SETTINGS_SECTION_META.get("microservices")

        self.check_health_btn = QPushButton(self.tr("Verifica Salute (/health)"))
        self.check_health_btn.setObjectName("settingsSecondaryBtn")
        self.check_health_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        self.check_health_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_health_btn.clicked.connect(self.check_health_async)

        self.save_ms_btn = QPushButton(self.tr("Salva Impostazioni"))
        self.save_ms_btn.setObjectName("settingsPrimaryBtn")
        self.save_ms_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.save_ms_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_ms_btn.clicked.connect(self._on_save_config)

        page, layout, _title_lbl = build_settings_page_shell(
            self.tr("Microservizi, Server e Notifiche Tray"),
            meta.subtitle if meta else "",
            accent_color=meta.accent_color if meta else "#D97706",
            actions=[self.check_health_btn, self.save_ms_btn],
            scrollable=True,
        )

        # Card 1: Microservices Mode & Endpoints
        self._ms_group = SettingsSectionCard(
            self.tr("Architettura Consolidata: Server Unificato (:{core_port}) + Desktop Agent (:{msg_port})").format(
                core_port=MICROSERVICE_PORT_DEFAULTS["core_api"],
                msg_port=MICROSERVICE_PORT_DEFAULTS["messaging"],
            ),
            accent_color="#D97706",
            subtitle=self.tr("Configura gli endpoint HTTP del Server PaoloSoft e del Desktop Agent WhatsApp."),
        )
        ms_layout = self._ms_group.body_layout

        top_grid = QGridLayout()
        top_grid.setHorizontalSpacing(14)
        top_grid.setVerticalSpacing(8)
        self.global_mode_combo = configure_responsive_combo(QComboBox(), min_chars=14)
        self.global_mode_combo.addItem(self.tr("Microservizi HTTP / LAN (http — client/server)"), "http")
        self.bind_host_edit = QLineEdit()
        self.bind_host_edit.setPlaceholderText("127.0.0.1 oppure 0.0.0.0 per LAN")
        top_grid.addWidget(make_field_block(self.tr("Modalità Client Globale"), self.global_mode_combo), 0, 0)
        top_grid.addWidget(make_field_block(self.tr("Bind Host Server Locale"), self.bind_host_edit), 0, 1)
        top_grid.setColumnStretch(0, 1)
        top_grid.setColumnStretch(1, 1)
        ms_layout.addLayout(top_grid)

        self.services_table = QTableWidget(len(_ACTIVE_RUNTIME_SPECS), 5)
        self.services_table.setHorizontalHeaderLabels([
            self.tr("Servizio"),
            self.tr("Modalità"),
            self.tr("Endpoint URL"),
            self.tr("Stato Live"),
            self.tr("API Docs"),
        ])
        self.services_table.verticalHeader().setVisible(False)
        self.services_table.verticalHeader().setDefaultSectionSize(38)
        self.services_table.setAlternatingRowColors(True)
        self.services_table.setMinimumHeight(114)
        self.services_table.setMaximumHeight(130)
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

            mode_cmb = configure_responsive_combo(QComboBox(), min_chars=8)
            mode_cmb.addItem(self.tr("Globale (http)"), "")
            mode_cmb.addItem("http", "http")
            self.services_table.setCellWidget(row_idx, 1, mode_cmb)

            url_edit = QLineEdit()
            url_edit.textChanged.connect(lambda _txt="": self._refresh_service_port_labels())
            self.services_table.setCellWidget(row_idx, 2, url_edit)

            status_lbl = QLabel(self.tr("Non verificato"))
            status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            status_lbl.setStyleSheet("color: #64748B; padding: 2px 8px; font-weight: 600;")
            self.services_table.setCellWidget(row_idx, 3, status_lbl)

            docs_btn = QPushButton("Swagger /docs")
            docs_btn.setObjectName("settingsGhostBtn")
            docs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            docs_btn.clicked.connect(lambda _chk=False, k=spec.key: self._open_swagger(k))
            self.services_table.setCellWidget(row_idx, 4, docs_btn)

            self._service_inputs[spec.key] = (mode_cmb, url_edit, status_lbl)

        ms_layout.addWidget(self.services_table)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.start_local_btn = QPushButton(self.tr("Avvia Servizi Locali"))
        self.start_local_btn.setObjectName("settingsGhostBtn")
        self.start_local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_local_btn.clicked.connect(self._on_start_local)
        btn_row.addWidget(self.start_local_btn)

        self.stop_local_btn = QPushButton(self.tr("Ferma Servizi Locali"))
        self.stop_local_btn.setObjectName("settingsGhostBtn")
        self.stop_local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_local_btn.clicked.connect(self._on_stop_local)
        btn_row.addWidget(self.stop_local_btn)

        self.gen_scripts_btn = QPushButton(self.tr("Script Windows Services..."))
        self.gen_scripts_btn.setObjectName("settingsGhostBtn")
        self.gen_scripts_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.gen_scripts_btn.clicked.connect(self._on_generate_scripts)
        btn_row.addWidget(self.gen_scripts_btn)
        btn_row.addStretch(1)
        ms_layout.addLayout(btn_row)

        # Auto-Start status sub-card
        auto_box = QFrame()
        auto_box.setObjectName("settingsSubCard")
        auto_lay = QVBoxLayout(auto_box)
        auto_lay.setContentsMargins(12, 10, 12, 10)
        auto_lay.setSpacing(6)

        auto_top = QHBoxLayout()
        auto_title = QLabel(self.tr("Auto-Avvio al Riavvio Windows:"))
        auto_title.setStyleSheet("font-weight: 700; color: #0F2942; background-color: transparent;")
        self.autostart_status_lbl = QLabel(self.tr("Verifica in corso..."))
        self.autostart_status_lbl.setStyleSheet("color: #64748B; font-weight: 700; background-color: transparent;")
        auto_top.addWidget(auto_title)
        auto_top.addWidget(self.autostart_status_lbl, 1)
        auto_lay.addLayout(auto_top)

        auto_actions = QHBoxLayout()
        auto_actions.setSpacing(8)
        self.autostart_boot_chk = QCheckBox(
            self.tr("Includi avvio al Boot prima del login (richiede Amministratore)")
        )
        self.install_autostart_btn = QPushButton(self.tr("Attiva Auto-Avvio"))
        self.install_autostart_btn.setObjectName("settingsSecondaryBtn")
        self.install_autostart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_autostart_btn.clicked.connect(self._on_install_autostart)
        self.remove_autostart_btn = QPushButton(self.tr("Rimuovi Auto-Avvio"))
        self.remove_autostart_btn.setObjectName("settingsGhostBtn")
        self.remove_autostart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_autostart_btn.clicked.connect(self._on_remove_autostart)
        auto_actions.addWidget(self.install_autostart_btn)
        auto_actions.addWidget(self.remove_autostart_btn)
        auto_actions.addWidget(self.autostart_boot_chk, 1)
        auto_lay.addLayout(auto_actions)
        ms_layout.addWidget(auto_box)

        layout.addWidget(self._ms_group)

        # Card 2: Tray Notifications & Job Runs History
        self.refresh_runs_btn = QPushButton(self.tr("Aggiorna Cronologia"))
        self.refresh_runs_btn.setObjectName("settingsGhostBtn")
        self.refresh_runs_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 13))
        self.refresh_runs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_runs_btn.clicked.connect(self.refresh_job_runs)

        self.ack_all_btn = QPushButton(self.tr("Segna Tutte Lette"))
        self.ack_all_btn.setObjectName("settingsSecondaryBtn")
        self.ack_all_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/check.svg"), "#1E40AF", 13))
        self.ack_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ack_all_btn.clicked.connect(self._on_ack_all)

        hist_card = SettingsSectionCard(
            self.tr("Notifiche System Tray e Cronologia Job"),
            accent_color="#0284C7",
            subtitle=self.tr("Notifiche Windows vicino all'orologio e registro delle ultime esecuzioni job sul Server."),
            header_actions=[self.refresh_runs_btn, self.ack_all_btn],
        )

        notif_box = QFrame()
        notif_box.setObjectName("settingsSubCard")
        notif_row = QHBoxLayout(notif_box)
        notif_row.setContentsMargins(12, 8, 12, 8)
        notif_row.setSpacing(14)
        self.tray_enabled_chk = QCheckBox(self.tr("Notifiche System Tray attive"))
        self.tray_success_chk = QCheckBox(self.tr("Notifica anche i job riusciti"))
        self.tray_poll_spin = QSpinBox()
        self.tray_poll_spin.setRange(5, 3600)
        self.tray_poll_spin.setSuffix(" s")
        notif_row.addWidget(self.tray_enabled_chk)
        notif_row.addWidget(self.tray_success_chk)
        notif_row.addStretch(1)
        notif_row.addWidget(QLabel(self.tr("Controllo ogni:")))
        notif_row.addWidget(self.tray_poll_spin)
        hist_card.body_layout.addWidget(notif_box)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self.runs_filter_combo = configure_responsive_combo(QComboBox(), min_chars=14)
        self.runs_filter_combo.setMaximumWidth(220)
        self.runs_filter_combo.addItem(self.tr("Tutte le esecuzioni"), "all")
        self.runs_filter_combo.addItem(self.tr("Solo Errori"), "ERROR")
        self.runs_filter_combo.addItem(self.tr("Solo Non Lette"), "unack")
        self.runs_filter_combo.currentIndexChanged.connect(self.refresh_job_runs)
        filter_row.addWidget(QLabel(self.tr("Filtro cronologia:")))
        filter_row.addWidget(self.runs_filter_combo)
        filter_row.addStretch(1)
        hist_card.body_layout.addLayout(filter_row)

        self.runs_table = QTableWidget(0, 6)
        self.runs_table.setHorizontalHeaderLabels([
            self.tr("Data/Ora"),
            self.tr("Job"),
            self.tr("Origine"),
            self.tr("Stato"),
            self.tr("Riepilogo"),
            self.tr("Letta"),
        ])
        self.runs_table.setAlternatingRowColors(True)
        self.runs_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.runs_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.runs_table.verticalHeader().setVisible(False)
        self.runs_table.verticalHeader().setDefaultSectionSize(32)
        self.runs_table.setMinimumHeight(200)
        r_hdr = self.runs_table.horizontalHeader()
        r_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        r_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        r_hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.runs_table.doubleClicked.connect(self._on_run_double_clicked)
        hist_card.body_layout.addWidget(self.runs_table)

        layout.addWidget(hist_card)
        layout.addStretch(1)
        outer.addWidget(page)
        install_settings_wheel_guard(page)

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
        try:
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
            msg_ok = bool(health_details.get("whatsapp_bridge_reachable", False))

        core_row: dict[str, Any] = {"key": "core_api", "endpoint": core_ep, "healthy": core_ok}
        if core_status_text:
            core_row["status_text"] = core_status_text
        rows.append(core_row)
        rows.append({"key": "messaging", "endpoint": msg_ep, "healthy": bool(msg_ok)})
        return rows

    def check_health_async(self) -> None:
        """Verifica in modo asincrono lo stato di salute HTTP del Server (`check_health_async`)."""
        if self._health_worker is not None and self._health_worker.isRunning():
            return
        self.check_health_btn.setEnabled(False)
        worker = BackgroundTask(
            self._probe_remote_health,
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
        """Salva la configurazione e informa che i microservizi sono gestiti sul Server (`_on_start_local`)."""
        save_microservices_config(self._collect_patch())
        QMessageBox.information(
            self,
            self.tr("Gestione lato Server"),
            self.tr(
                "In modalità Thin Client i microservizi girano centralmente sulla workstation Server.\n"
                "Usa 'Verifica Salute (/health)' per testare la raggiungibilità di rete."
            ),
        )
        self.check_health_async()

    def _on_stop_local(self) -> None:
        """Informa che l'arresto dei microservizi è consentito solo sulla workstation Server (`_on_stop_local`)."""
        QMessageBox.information(
            self,
            self.tr("Gestione lato Server"),
            self.tr("L'arresto dei microservizi può essere eseguito solo dalla workstation Server."),
        )

    def _on_generate_scripts(self) -> None:
        """Informa che gli script Windows Services vanno generati lato Server (`_on_generate_scripts`)."""
        QMessageBox.information(
            self,
            self.tr("Gestione lato Server"),
            self.tr("Gli script NSSM / Firewall Windows vanno generati sulla workstation Server."),
        )

    def refresh_autostart_status(self) -> dict:
        """Aggiorna l'indicatore auto-avvio per il Thin Client HTTP (`refresh_autostart_status`).

        Returns:
            dict: Dizionario vuoto nel Thin Client HTTP.
        """
        self.autostart_status_lbl.setText(self.tr("● Gestito su Server / Client HTTP"))
        self.autostart_status_lbl.setStyleSheet("border: none; color: #0284c7; font-weight: bold;")
        return {}

    def _on_install_autostart(self) -> None:
        """Informa che l'auto-avvio dei microservizi va configurato lato Server (`_on_install_autostart`)."""
        QMessageBox.information(
            self,
            self.tr("Gestione lato Server"),
            self.tr("L'auto-avvio dei microservizi va configurato sulla workstation Server."),
        )

    def _on_remove_autostart(self) -> None:
        """Informa che l'auto-avvio dei microservizi va rimosso lato Server (`_on_remove_autostart`)."""
        QMessageBox.information(
            self,
            self.tr("Gestione lato Server"),
            self.tr("L'auto-avvio dei microservizi può essere rimosso solo sulla workstation Server."),
        )

    def refresh_job_runs(self) -> None:
        """Aggiorna la tabella delle esecuzioni job tramite le API REST del Server (`refresh_job_runs`)."""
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
            runs = []
            logger.warning("Impossibile caricare la cronologia job dal Server: %s", exc)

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
            QMessageBox.warning(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile segnare le notifiche come lette sul Server:\n{error}").format(error=str(exc)),
            )
            return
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
                logger.warning("Impossibile confermare lettura job #%s sul Server: %s", run.get("id"), exc)
                return
            self.refresh_job_runs()

    def shutdown(self) -> None:
        """Esegue l'operazione di arresto (`shutdown`) di `MicroservicesSettingsWidget`."""
        self._health_worker = stop_background_task(self._health_worker)
        self._start_worker = stop_background_task(self._start_worker)
        self._task_manager.shutdown()
