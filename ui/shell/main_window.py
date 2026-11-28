"""Modulo `ui/shell/main_window.py` dedicato a principale finestra (della shell principale PyQt6)."""
from PyQt6.QtCore import QEvent
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import QMainWindow, QMessageBox, QTabWidget

from core.paths import resource_path
from features.quotes.ui.dashboard_tab import DashboardTab
from features.quotes.ui.generator import GeneratorTab
from ui.settings import SettingsTab
from ui.shell.menu_bar import MenuBarController
from ui.shell.option_expiration_coordinator import OptionExpirationCoordinator
from ui.shell.status_monitor import StatusMonitor
from ui.shell.tray_notifier import TrayNotificationController


class MainWindow(QMainWindow):
    """Componente grafico PyQt6 `MainWindow` dedicato a principale finestra (della shell principale PyQt6).

    Attributes:
        _confirm_close_unsaved (bool): Parametro relativo a conferma chiusura non salvate (`_confirm_close_unsaved`).
        _run_option_expiration_async (bool): Parametro relativo a esecuzione opzione scadenza asincrono (`_run_option_expiration_async`).
        _enable_tray_notifier (bool): Parametro relativo a abilitazione System Tray notificatore (`_enable_tray_notifier`).
        tabs: Parametro relativo a schede UI (`tabs`).
        dashboard_tab: Parametro relativo a Dashboard scheda UI (`dashboard_tab`).
        generator_tab: Parametro relativo a generatore scheda UI (`generator_tab`).
        settings_tab: Parametro relativo a impostazioni scheda UI (`settings_tab`).
        _menu_controller: Parametro relativo a barra dei menu controller (`_menu_controller`).
        _status_monitor: Parametro relativo a stato monitor di stato (`_status_monitor`).
        _expiration_coordinator: Parametro relativo a scadenza coordinatore (`_expiration_coordinator`).
        _tray_notifier (TrayNotificationController | None): Parametro relativo a System Tray notificatore (`_tray_notifier`).
    """

    _confirm_close_unsaved: bool = True
    _run_option_expiration_async: bool = True
    _enable_tray_notifier: bool = True

    def __init__(self) -> None:
        """Inizializza una nuova istanza di `MainWindow` configurando lo stato interno e le dipendenze."""
        super().__init__()
        self.setWindowTitle(self._build_window_title())
        self.setWindowIcon(QIcon(resource_path("assets/icon.jpg")))
        self.resize(1200, 800)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setVisible(False)
        self.setCentralWidget(self.tabs)

        self.dashboard_tab = DashboardTab()
        self.generator_tab = GeneratorTab()
        self.settings_tab = SettingsTab()

        self.tabs.addTab(self.dashboard_tab, self.tr("Dashboard"))
        self.tabs.addTab(self.generator_tab, self.tr("Document Generator"))
        self.tabs.addTab(self.settings_tab, self.tr("Settings"))
        self.tabs.setCurrentWidget(self.generator_tab)

        self._menu_controller = MenuBarController(self)
        self._menu_controller.build()

        self._status_monitor = StatusMonitor(self)
        self._status_monitor.start()

        self._expiration_coordinator = OptionExpirationCoordinator(self)

        self._tray_notifier: TrayNotificationController | None = None
        if getattr(self, "_enable_tray_notifier", True):
            self._tray_notifier = TrayNotificationController(
                on_open_app=self._bring_to_front,
                on_open_scheduler=lambda: self._open_section_from_tray("scheduler"),
                on_open_microservices=lambda: self._open_section_from_tray("microservices"),
                on_check_options_now=lambda: self.check_expired_pms_options(silent=False),
                on_exit=self.close,
                parent=self,
            )
            self._tray_notifier.start()

    def _build_window_title(self) -> str:
        """Costruisce il titolo della finestra principale includendo l'eventuale profilo Thin Client (`_build_window_title`).

        Returns:
            str: Titolo finestra con badge profilo/porta quando connesso a un'istanza parallela o custom.
        """
        base = self.tr("PaoloSoft - Hotel Quotation & Confirmation System v6.0")
        try:
            from urllib.parse import urlparse
            from api_sdk.client_config import get_active_server_profile, is_http_thin_client

            if not is_http_thin_client():
                return base
            profile = get_active_server_profile()
            prof_name = (getattr(profile, "name", "") or "").strip()
            srv_url = (getattr(profile, "server_url", "") or "").strip()
            parsed = urlparse(srv_url) if srv_url else None
            port = parsed.port if parsed else None
            if prof_name and prof_name.lower() not in ("server locale", "server principale", "default"):
                return f"{base}  [{prof_name}]"
            if port and port != 27400 and parsed and parsed.hostname:
                return f"{base}  [Server {parsed.hostname}:{port}]"
        except Exception:
            pass
        return base

    def _bring_to_front(self) -> None:
        """Esegue l'operazione di porta in primo piano a primo piano (`_bring_to_front`) di `MainWindow`."""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _open_section_from_tray(self, section: str) -> None:
        """Avvia, configura o prepara sezione documento da System Tray (`_open_section_from_tray`) di `MainWindow`.

        Args:
            section (str): Parametro relativo a sezione documento (`section`).
        """
        self._bring_to_front()
        self.open_settings_section(section)

    def check_expired_pms_options(self, silent: bool = True) -> None:
        """Verifica e valida scadute PMS TeamSystem opzioni (`check_expired_pms_options`) di `MainWindow`.

        Args:
            silent (bool): Parametro relativo a silenzioso (`silent`).
        """
        self._expiration_coordinator.run_check(silent=silent)

    def notify_option_expirations_updated(self) -> None:
        """Invia o notifica opzione scadenze aggiornato (`notify_option_expirations_updated`) di `MainWindow`.
        """
        dash = getattr(self, "dashboard_tab", None)
        if dash is not None:
            try:
                if hasattr(dash, "load_data"):
                    dash.load_data()
                elif hasattr(dash, "load_documents"):
                    dash.load_documents()
            except Exception:
                pass

        gen = getattr(self, "generator_tab", None)
        if gen is not None and hasattr(gen, "_update_pms_button_visibility"):
            try:
                gen._update_pms_button_visibility()
            except Exception:
                pass

        settings = getattr(self, "settings_tab", None)
        if settings is not None and hasattr(settings, "_refresh_option_expirations_status_label"):
            try:
                settings._refresh_option_expirations_status_label()
            except Exception:
                pass

    def show_dashboard(self) -> None:
        """Avvia, configura o prepara Dashboard (`show_dashboard`) di `MainWindow`."""
        self.tabs.setCurrentWidget(self.dashboard_tab)

    def show_generator(self) -> None:
        """Avvia, configura o prepara generatore (`show_generator`) di `MainWindow`."""
        self.tabs.setCurrentWidget(self.generator_tab)

    def show_breakfast_report(self) -> None:
        """Avvia, configura o prepara colazioni report (`show_breakfast_report`) di `MainWindow`."""
        from features.breakfast.ui.breakfast_dialog import BreakfastReportDialog
        BreakfastReportDialog(parent=self).exec()

    def show_housekeeping_report(self) -> None:
        """Avvia, configura o prepara Situazione Governante report (`show_housekeeping_report`) di `MainWindow`.
        """
        from features.housekeeping.ui.housekeeping_dialog import HousekeepingReportDialog
        HousekeepingReportDialog(parent=self).exec()

    def open_deposit_dialog(self) -> None:
        """Apre il dialogo operatore 2-step per caparre ed emissione documenti fiscali PMS (`open_deposit_dialog`)."""
        from ui.pms.deposit_emit_dialog import DepositEmitDialog

        DepositEmitDialog(auto_prepare=False, parent=self).exec()

    def open_server_connection_dialog(self) -> None:
        """Apre il dialogo di configurazione Server LAN e profili `.psconnect` (`open_server_connection_dialog`)."""
        from api_sdk.remote_catalogs import CatalogHttpCache
        from ui.shell.server_connection_dialog import ServerConnectionDialog
        from ui.shell.status_monitor import reset_remote_session_identity

        dlg = ServerConnectionDialog(parent=self)
        if dlg.exec() == ServerConnectionDialog.DialogCode.Accepted:
            CatalogHttpCache.invalidate()
            reset_remote_session_identity()
            if hasattr(self, "status_monitor") and self.status_monitor is not None:
                self.status_monitor.refresh_async()
            if hasattr(self, "dashboard_tab") and self.dashboard_tab is not None:
                try:
                    self.dashboard_tab.load_data()
                except Exception:
                    pass
            if hasattr(self, "generator_tab") and self.generator_tab is not None:
                try:
                    self.generator_tab.reload_settings_data()
                except Exception:
                    pass

    def open_teya_auth_dialog(self) -> None:
        """Apre la finestra WebView per risolvere CAPTCHA Teya e caricare cookie/token sul Server (`open_teya_auth_dialog`)."""
        from ui.payments.teya_auth_dialog import TeyaAuthDialog

        TeyaAuthDialog(parent=self).exec()

    def create_new_document(self) -> None:
        """Costruisce e restituisce nuovo documento (`create_new_document`) di `MainWindow`."""
        self.show_generator()
        if hasattr(self.generator_tab, "clear_form"):
            self.generator_tab.clear_form()

    def open_settings_section(self, section: str | int) -> None:
        """Avvia, configura o prepara impostazioni sezione documento (`open_settings_section`) di `MainWindow`.

        Args:
            section (str | int): Parametro relativo a sezione documento (`section`).
        """
        self.tabs.setCurrentWidget(self.settings_tab)
        if hasattr(self.settings_tab, "open_section"):
            self.settings_tab.open_section(section)
        elif hasattr(self.settings_tab, "tabs") and isinstance(section, int):
            self.settings_tab.tabs.setCurrentIndex(section)

    def load_document_into_generator(self, doc_id) -> None:
        """Carica e inizializza documento in generatore (`load_document_into_generator`) di `MainWindow`.

        Args:
            doc_id: Identificativo univoco relativo a documento (`doc_id`).
        """
        self.tabs.setCurrentWidget(self.generator_tab)
        self.generator_tab.load_document(doc_id)

    def changeEvent(self, event: QEvent) -> None:
        """Esegue l'operazione di modifica evento (`changeEvent`) di `MainWindow`.

        Args:
            event (QEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    def retranslate_ui(self) -> None:
        """Aggiorna dinamicamente tutte le etichette e i testi traducibili dell'interfaccia di `MainWindow`.
        """
        self.setWindowTitle(self.tr("PaoloSoft - Hotel Quotation & Confirmation System v6.0"))
        if hasattr(self, "tabs"):
            self.tabs.setTabText(0, self.tr("Dashboard"))
            self.tabs.setTabText(1, self.tr("Document Generator"))
            self.tabs.setTabText(2, self.tr("Settings"))

        self._status_monitor.refresh()
        self._menu_controller.retranslate()
        for tab in (
            getattr(self, "dashboard_tab", None),
            getattr(self, "generator_tab", None),
            getattr(self, "settings_tab", None),
        ):
            if tab is not None and hasattr(tab, "retranslate_ui"):
                tab.retranslate_ui()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `MainWindow` arrestando eventuali task attivi.

        Args:
            event (QCloseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if (
            getattr(self, "generator_tab", None)
            and getattr(self.generator_tab, "is_dirty", False)
            and getattr(self, "_confirm_close_unsaved", True)
        ):
            res = QMessageBox.question(
                self,
                self.tr("Modifiche non salvate"),
                self.tr("Ci sono modifiche non salvate in PaoloSoft. Vuoi davvero uscire e perdere le modifiche?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if res != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        if getattr(self, "_tray_notifier", None) is not None:
            self._tray_notifier.stop()
        self._expiration_coordinator.stop()
        if hasattr(self, "settings_tab") and hasattr(self.settings_tab, "shutdown"):
            self.settings_tab.shutdown()
        self._status_monitor.shutdown()
        super().closeEvent(event)
