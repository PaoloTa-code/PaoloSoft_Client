"""Modulo `ui/shell/main_window.py` dedicato a principale finestra (della shell principale PyQt6)."""
from PyQt6.QtCore import QEvent, QSize, Qt
from PyQt6.QtGui import QCloseEvent, QIcon, QShowEvent
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from features.quotes.ui.dashboard_tab import DashboardTab
from features.quotes.ui.generator import GeneratorTab
from ui.settings import SettingsTab
from ui.shell.app_icon import apply_window_app_icon
from ui.shell.home_registry import HomeTileSpec
from ui.shell.home_tab import HomeTab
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
        nav_bar (QFrame): Barra contestuale superiore con pulsante di rientro alla Home e titolo sezione.
        home_back_btn (QPushButton): Pulsante rapido di ritorno alla schermata iniziale Home.
        nav_title_label (QLabel): Etichetta con il titolo della sezione attualmente aperta.
        nav_dashboard_btn (QPushButton): Pulsante rapido verso la Dashboard documenti nella barra di navigazione.
        nav_new_doc_btn (QPushButton): Pulsante rapido verso la creazione di un nuovo documento nella barra di navigazione.
        nav_settings_btn (QPushButton): Pulsante rapido verso le Impostazioni nella barra di navigazione.
        tabs: Parametro relativo a schede UI (`tabs`).
        home_tab (HomeTab): Schermata iniziale con le card dei moduli applicativi.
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
        apply_window_app_icon(self)
        self.resize(1200, 800)

        central_container = QWidget()
        central_layout = QVBoxLayout(central_container)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)

        self.nav_bar = self._build_navigation_bar()
        central_layout.addWidget(self.nav_bar)

        self.tabs = QTabWidget()
        self.tabs.tabBar().setVisible(False)
        central_layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central_container)

        self.home_tab = HomeTab(on_activate_tile=self._on_home_tile_activated)
        self.dashboard_tab = DashboardTab()
        self.generator_tab = GeneratorTab()
        self.settings_tab = SettingsTab()

        self.tabs.addTab(self.home_tab, self.tr("Home"))
        self.tabs.addTab(self.dashboard_tab, self.tr("Dashboard"))
        self.tabs.addTab(self.generator_tab, self.tr("Document Generator"))
        self.tabs.addTab(self.settings_tab, self.tr("Settings"))
        self.tabs.currentChanged.connect(self._on_main_tab_changed)
        self.tabs.setCurrentWidget(self.home_tab)
        self._update_nav_bar()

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

    def _build_navigation_bar(self) -> QFrame:
        """Costruisce la barra superiore di navigazione rapida per rientrare alla Home (`_build_navigation_bar`).

        Returns:
            QFrame: Contenitore della barra contestuale superiore.
        """
        bar = QFrame()
        bar.setObjectName("shellNavBar")
        bar.setStyleSheet(
            "QFrame#shellNavBar { background-color: #FFFFFF; border-bottom: 1px solid #E2E8F0; }"
        )
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(10)

        self.home_back_btn = QPushButton(self.tr("← Home"))
        self.home_back_btn.setIcon(QIcon(resource_path("assets/icons/modules/home.svg")))
        self.home_back_btn.setIconSize(QSize(16, 16))
        self.home_back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.home_back_btn.setToolTip(self.tr("Torna alla schermata iniziale (Ctrl+0)"))
        self.home_back_btn.setStyleSheet(
            "QPushButton { background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; "
            "padding: 5px 12px; font-weight: 600; color: #0F172A; } "
            "QPushButton:hover { background-color: #E0F2FE; border-color: #0284C7; color: #0369A1; }"
        )
        self.home_back_btn.clicked.connect(self.show_home)
        layout.addWidget(self.home_back_btn)

        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("color: #CBD5E1;")
        layout.addWidget(sep)

        self.nav_title_label = QLabel()
        self.nav_title_label.setStyleSheet(
            "background: transparent; color: #0F172A; font-size: 13px; font-weight: 700;"
        )
        layout.addWidget(self.nav_title_label)
        layout.addStretch()

        quick_style = (
            "QPushButton { background-color: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 6px; "
            "padding: 4px 10px; font-size: 12px; color: #334155; } "
            "QPushButton:hover { background-color: #F1F5F9; border-color: #94A3B8; }"
        )

        self.nav_dashboard_btn = QPushButton(self.tr("Dashboard"))
        self.nav_dashboard_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_dashboard_btn.setStyleSheet(quick_style)
        self.nav_dashboard_btn.clicked.connect(self.show_dashboard)
        layout.addWidget(self.nav_dashboard_btn)

        self.nav_new_doc_btn = QPushButton(self.tr("Nuovo Documento"))
        self.nav_new_doc_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_new_doc_btn.setStyleSheet(quick_style)
        self.nav_new_doc_btn.clicked.connect(self.create_new_document)
        layout.addWidget(self.nav_new_doc_btn)

        self.nav_settings_btn = QPushButton(self.tr("Impostazioni"))
        self.nav_settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_settings_btn.setStyleSheet(quick_style)
        self.nav_settings_btn.clicked.connect(lambda: self.open_settings_section("general"))
        layout.addWidget(self.nav_settings_btn)

        return bar

    def _on_home_tile_activated(self, spec: HomeTileSpec) -> None:
        """Esegue l'azione registrata sulla card della schermata Home (`_on_home_tile_activated`).

        Args:
            spec (HomeTileSpec): Specifica del modulo cliccato dall'operatore.
        """
        spec.on_activate(self)

    def _on_main_tab_changed(self, _index: int) -> None:
        """Aggiorna la barra contestuale superiore al cambio della pagina principale (`_on_main_tab_changed`).

        Args:
            _index (int): Indice della nuova tab selezionata.
        """
        self._update_nav_bar()

    def _update_nav_bar(self) -> None:
        """Sincronizza visibilità, titolo e pulsanti rapidi della barra superiore con la vista attiva (`_update_nav_bar`)."""
        if not hasattr(self, "tabs") or not hasattr(self, "nav_bar"):
            return
        current = self.tabs.currentWidget()
        is_home = current is getattr(self, "home_tab", None)
        self.nav_bar.setVisible(not is_home)
        if is_home:
            return

        if current is getattr(self, "dashboard_tab", None):
            self.nav_title_label.setText(self.tr("Documenti: Dashboard"))
            self.nav_dashboard_btn.setVisible(False)
            self.nav_new_doc_btn.setVisible(True)
            self.nav_settings_btn.setVisible(True)
        elif current is getattr(self, "generator_tab", None):
            self.nav_title_label.setText(self.tr("Document Generator"))
            self.nav_dashboard_btn.setVisible(True)
            self.nav_new_doc_btn.setVisible(False)
            self.nav_settings_btn.setVisible(True)
        elif current is getattr(self, "settings_tab", None):
            self.nav_title_label.setText(self.tr("Settings"))
            self.nav_dashboard_btn.setVisible(True)
            self.nav_new_doc_btn.setVisible(True)
            self.nav_settings_btn.setVisible(False)
        else:
            self.nav_title_label.setText(self.tabs.tabText(self.tabs.currentIndex()))
            self.nav_dashboard_btn.setVisible(True)
            self.nav_new_doc_btn.setVisible(True)
            self.nav_settings_btn.setVisible(True)

    def _build_window_title(self) -> str:
        """Costruisce il titolo della finestra principale includendo l'eventuale profilo Thin Client (`_build_window_title`).

        Returns:
            str: Titolo finestra con badge profilo/porta quando connesso a un'istanza parallela o custom.
        """
        base = self.tr("PaoloSoft - Hotel Quotation & Confirmation System v6.0")
        try:
            from urllib.parse import urlparse
            from api_sdk.client_config import get_active_server_profile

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

    def show_home(self) -> None:
        """Visualizza la schermata iniziale Home con i moduli di PaoloSoft (`show_home`) di `MainWindow`."""
        self.tabs.setCurrentWidget(self.home_tab)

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

    def show_checkin_mobile(self) -> None:
        """Apre la finestra Desktop per la coda Check-in da Smartphone, pairing QR e pulizia manuale foto (`show_checkin_mobile`)."""
        from features.checkin.ui.checkin_dialog import CheckinDesktopDialog
        CheckinDesktopDialog(parent=self).exec()

    def show_night_audit_dialog(self) -> None:
        """Apre la finestra operativa Controllo Addebiti Bar & Ristorante / Night Audit (`show_night_audit_dialog`)."""
        from features.night_audit.ui.night_audit_dialog import NightAuditDialog
        NightAuditDialog(parent=self).exec()

    def show_credits_audit_dialog(self) -> None:
        """Apre la finestra operativa Controllo Accrediti & Incassi (`show_credits_audit_dialog`)."""
        from features.credits_audit.ui.credits_audit_dialog import CreditsAuditDialog
        CreditsAuditDialog(parent=self).exec()

    def open_server_connection_dialog(self) -> None:
        """Apre il dialogo di configurazione Server LAN e profili `.psconnect` (`open_server_connection_dialog`)."""
        from api_sdk.client import reset_shared_api_client
        from api_sdk.remote_catalogs import CatalogHttpCache
        from microservices.common.http_client import close_all_active_http_clients
        from ui.shell.server_connection_dialog import ServerConnectionDialog
        from ui.shell.status_monitor import reset_remote_session_identity

        dlg = ServerConnectionDialog(parent=self)
        if dlg.exec() == ServerConnectionDialog.DialogCode.Accepted:
            CatalogHttpCache.invalidate()
            reset_shared_api_client()
            close_all_active_http_clients()
            reset_remote_session_identity()
            if getattr(self, "_status_monitor", None) is not None:
                self._status_monitor.refresh_async()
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
        self.setWindowTitle(self._build_window_title())
        if hasattr(self, "tabs"):
            for widget, label in (
                (getattr(self, "home_tab", None), self.tr("Home")),
                (getattr(self, "dashboard_tab", None), self.tr("Dashboard")),
                (getattr(self, "generator_tab", None), self.tr("Document Generator")),
                (getattr(self, "settings_tab", None), self.tr("Settings")),
            ):
                if widget is not None:
                    idx = self.tabs.indexOf(widget)
                    if idx >= 0:
                        self.tabs.setTabText(idx, label)

        if hasattr(self, "home_back_btn"):
            self.home_back_btn.setText(self.tr("← Home"))
            self.home_back_btn.setToolTip(self.tr("Torna alla schermata iniziale (Ctrl+0)"))
        if hasattr(self, "nav_dashboard_btn"):
            self.nav_dashboard_btn.setText(self.tr("Dashboard"))
        if hasattr(self, "nav_new_doc_btn"):
            self.nav_new_doc_btn.setText(self.tr("Nuovo Documento"))
        if hasattr(self, "nav_settings_btn"):
            self.nav_settings_btn.setText(self.tr("Impostazioni"))

        self._update_nav_bar()
        self._status_monitor.refresh()
        self._menu_controller.retranslate()
        for tab in (
            getattr(self, "home_tab", None),
            getattr(self, "dashboard_tab", None),
            getattr(self, "generator_tab", None),
            getattr(self, "settings_tab", None),
        ):
            if tab is not None and hasattr(tab, "retranslate_ui"):
                tab.retranslate_ui()

    def showEvent(self, event: QShowEvent) -> None:
        """Applica l'icona nativa Win32 alla prima visualizzazione della finestra principale (`showEvent`).

        Args:
            event (QShowEvent): Evento PyQt6 di visualizzazione finestra.
        """
        super().showEvent(event)
        apply_window_app_icon(self)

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
        try:
            from features.quotes.ui.generator.tab import FormWheelScrollFilter

            FormWheelScrollFilter.cleanup_all()
        except Exception:
            pass
        self._status_monitor.shutdown()
        super().closeEvent(event)
