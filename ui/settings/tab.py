"""Modulo `ui/settings/tab.py` dedicato a scheda UI (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Callable
from PyQt6.QtCore import Qt, QEvent, QSize
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QFrame,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QTabWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QLineEdit,
    QLabel,
)
from api_sdk.client_config import get_active_server_profile
from core.paths import resource_path
from .basic_crud_widget import BasicCrudWidget
from .meeting_dialog import MeetingRoomDialog
from .registry import SettingsPageRegistry
from .signatures_widget import EmailSignaturesWidget
from .general_mixin import SettingsGeneralMixin
from .gateway_mixin import SettingsGatewayMixin
from .email_mixin import SettingsEmailMixin
from .microservices_widget import MicroservicesSettingsWidget
from .pms_mixin import SettingsPmsMixin
from .scheduler_widget import SchedulerSettingsWidget
from .checkin_ai_widget import CheckinAiSettingsWidget
from .theme import (
    SETTINGS_SECTION_META,
    apply_status_pill_style,
    build_settings_stylesheet,
    tinted_svg_icon,
)
from ui.shell.async_runner import stop_background_task


class SettingsTab(
    QWidget,
    SettingsGeneralMixin,
    SettingsGatewayMixin,
    SettingsEmailMixin,
    SettingsPmsMixin,
):
    """Componente grafico PyQt6 `SettingsTab` dedicato a impostazioni scheda UI (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _is_syncing_nav: Parametro relativo a verifica syncing navigazione (`_is_syncing_nav`).
        search_filter: Parametro relativo a ricerca filtro (`search_filter`).
        nav_tree: Parametro relativo a navigazione albero di navigazione (`nav_tree`).
        breadcrumb_lbl: Parametro relativo a breadcrumb lbl (`breadcrumb_lbl`).
        tabs: Parametro relativo a schede UI (`tabs`).
        general_tab: Parametro relativo a generale scheda UI (`general_tab`).
        _section_indices (dict[str, int]): Parametro relativo a sezione documento indici (`_section_indices`).
        _section_builders (dict[str, Callable[[], QWidget]]): Parametro relativo a sezione documento builders (`_section_builders`).
        _section_widgets (dict[str, QWidget]): Parametro relativo a sezione documento widget grafici (`_section_widgets`).
        _section_attr_names (dict[str, str]): Parametro relativo a sezione documento attributo nomi (`_section_attr_names`).
        _attr_to_section (dict[str, str]): Parametro relativo a attributo a sezione documento (`_attr_to_section`).
        _built_sections (set[str]): Parametro relativo a built sezioni documento (`_built_sections`).
    """
    def __init__(self):
        """Inizializza una nuova istanza di `SettingsTab` configurando la shell Hospitality Navy, la sidebar categorizzata e il caricamento lazy."""
        super().__init__()
        self._is_syncing_nav = False
        self._all_categories_expanded = True
        self.setObjectName("SettingsTab")
        self.setStyleSheet(build_settings_stylesheet())

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # -------------------------------------------------------------
        # Master Header Bar (Hospitality Navy — coerente con GeneratorTab & PmsInsertDialog)
        # -------------------------------------------------------------
        master_header = QFrame()
        master_header.setObjectName("settingsMasterHeader")
        hdr_lay = QHBoxLayout(master_header)
        hdr_lay.setContentsMargins(18, 9, 18, 9)
        hdr_lay.setSpacing(12)

        hdr_left = QVBoxLayout()
        hdr_left.setContentsMargins(0, 0, 0, 0)
        hdr_left.setSpacing(0)

        hdr_top_line = QHBoxLayout()
        hdr_top_line.setContentsMargins(0, 0, 0, 0)
        hdr_top_line.setSpacing(10)

        self.header_category_badge = QLabel(self.tr("GENERALE E SISTEMA"))
        apply_status_pill_style(self.header_category_badge, "navy", compact=True)
        hdr_top_line.addWidget(self.header_category_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.breadcrumb_lbl = QLabel(self.tr("Impostazioni di Sistema"))
        self.breadcrumb_lbl.setStyleSheet("font-size: 14.5px; font-weight: 700; color: #FFFFFF; background-color: transparent;")
        hdr_top_line.addWidget(self.breadcrumb_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        hdr_top_line.addStretch(1)
        hdr_left.addLayout(hdr_top_line)

        self.header_subtitle_lbl = QLabel("")
        self.header_subtitle_lbl.setVisible(False)
        hdr_left.addWidget(self.header_subtitle_lbl)
        hdr_lay.addLayout(hdr_left, 1)

        srv_lbl_txt = self.tr("Server HTTP attivo")
        try:
            srv_url = (get_active_server_profile().server_url or "").strip()
            if srv_url:
                srv_lbl_txt = f"Server · {srv_url.replace('http://', '').replace('https://', '')}"
        except Exception:
            pass
        self.header_server_badge = QLabel(srv_lbl_txt)
        apply_status_pill_style(self.header_server_badge, "navy", compact=True)
        hdr_lay.addWidget(self.header_server_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.toggle_tree_btn = QPushButton(self.tr("Comprimi Categorie"))
        self.toggle_tree_btn.setObjectName("settingsHeaderGhostBtn")
        self.toggle_tree_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_tree_btn.setToolTip(self.tr("Espandi o comprimi tutti i gruppi nella barra laterale"))
        self.toggle_tree_btn.clicked.connect(self._toggle_all_categories)
        hdr_lay.addWidget(self.toggle_tree_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        root_layout.addWidget(master_header)

        # -------------------------------------------------------------
        # Workspace Body: Categorized Sidebar + Active Section Pane
        # -------------------------------------------------------------
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        sidebar_widget = QFrame()
        sidebar_widget.setObjectName("settingsSidebar")
        sidebar_widget.setFixedWidth(276)
        sidebar_layout = QVBoxLayout(sidebar_widget)
        sidebar_layout.setContentsMargins(12, 14, 12, 12)
        sidebar_layout.setSpacing(8)

        sidebar_title_row = QHBoxLayout()
        sidebar_title_row.setContentsMargins(2, 0, 2, 0)
        sidebar_title = QLabel(self.tr("SEZIONI IMPOSTAZIONI"))
        sidebar_title.setStyleSheet("font-size: 10.5px; font-weight: 700; color: #64748B; letter-spacing: 0.6px;")
        sidebar_title_row.addWidget(sidebar_title)
        sidebar_title_row.addStretch(1)
        self.section_count_badge = QLabel("27")
        apply_status_pill_style(self.section_count_badge, "neutral", compact=True)
        sidebar_title_row.addWidget(self.section_count_badge)
        sidebar_layout.addLayout(sidebar_title_row)

        self.search_filter = QLineEdit()
        self.search_filter.setObjectName("settingsSearchInput")
        self.search_filter.setPlaceholderText(self.tr("Cerca opzione, modulo o parola chiave..."))
        self.search_filter.setClearButtonEnabled(True)
        self.search_filter.setAccessibleName(self.tr("Cerca nelle impostazioni"))
        self.search_filter.setToolTip(
            self.tr("Cerca per nome sezione o parola chiave (es. tassa soggiorno, smtp, teya, ollama, colazioni, backup, pos)")
        )
        self.search_filter.textChanged.connect(self._filter_navigation)
        self.search_filter.returnPressed.connect(self._select_first_visible_nav_item)
        sidebar_layout.addWidget(self.search_filter)

        self.search_status_lbl = QLabel("")
        self.search_status_lbl.setStyleSheet("font-size: 11px; color: #0369A1; font-weight: 600; padding: 0 2px;")
        self.search_status_lbl.setVisible(False)
        sidebar_layout.addWidget(self.search_status_lbl)

        self.nav_tree = QTreeWidget()
        self.nav_tree.setObjectName("settingsNavTree")
        self.nav_tree.setHeaderHidden(True)
        self.nav_tree.setIndentation(6)
        self.nav_tree.setAnimated(True)
        self.nav_tree.setIconSize(QSize(15, 15))
        self.nav_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav_tree.setRootIsDecorated(False)
        self.nav_tree.itemClicked.connect(self._on_nav_item_clicked)
        self.nav_tree.currentItemChanged.connect(self._on_nav_current_changed)
        sidebar_layout.addWidget(self.nav_tree, 1)

        # Stato vuoto ricerca con pulsante rapido reset
        self.search_empty_frame = QFrame()
        self.search_empty_frame.setObjectName("settingsSubCard")
        empty_lay = QVBoxLayout(self.search_empty_frame)
        empty_lay.setContentsMargins(10, 12, 10, 12)
        empty_lay.setSpacing(6)
        empty_lbl = QLabel(self.tr("Nessuna impostazione trovata per questo termine."))
        empty_lbl.setWordWrap(True)
        empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_lbl.setStyleSheet("color: #475569; font-size: 11.5px; background-color: transparent;")
        empty_lay.addWidget(empty_lbl)
        reset_search_btn = QPushButton(self.tr("Mostra tutte le sezioni"))
        reset_search_btn.setObjectName("settingsSecondaryBtn")
        reset_search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_search_btn.clicked.connect(self.search_filter.clear)
        empty_lay.addWidget(reset_search_btn)
        self.search_empty_frame.setVisible(False)
        sidebar_layout.addWidget(self.search_empty_frame)

        main_layout.addWidget(sidebar_widget)

        # -------------------------------------------------------------
        # Right Panel: Active Subtab Content
        # -------------------------------------------------------------
        content_widget = QWidget()
        content_widget.setObjectName("settingsPageCanvas")
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # The underlying master QTabWidget (100% test-compatible)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("settingsMasterTabs")
        self.tabs.tabBar().setVisible(False)  # TabBar hidden in favor of category sidebar

        self.general_tab = QWidget()
        self.setup_general_tab()

        self._section_indices: dict[str, int] = {}
        self._section_builders: dict[str, Callable[[], QWidget]] = {}
        self._section_widgets: dict[str, QWidget] = {}
        self._section_attr_names: dict[str, str] = {}
        self._attr_to_section: dict[str, str] = {}
        self._built_sections: set[str] = set()
        self._load_hooks: dict[str, Callable[[], None]] = {}
        self._save_hooks: dict[str, list[Callable[[], None]]] = {}

        def _build_email_section() -> QWidget:
            """Costruisce e restituisce email sezione documento (`_build_email_section`) di `SettingsTab`.

            Returns:
                QWidget: Istanza di `QWidget` risultante dall'esecuzione.
            """
            w = QWidget()
            self.email_tab = w
            self.setup_email_tab()
            self.load_email_settings()
            return w

        def _build_gateway_section() -> QWidget:
            """Costruisce e restituisce gateway di pagamento sezione documento (`_build_gateway_section`) di `SettingsTab`.

            Returns:
                QWidget: Istanza di `QWidget` risultante dall'esecuzione.
            """
            w = self.setup_payment_gateway_tab()
            self.payment_gateway_tab = w
            self.load_payment_gateway_settings()
            return w

        self._pms_cluster_built = False

        def _build_pms_cluster() -> None:
            """Costruisce e restituisce PMS TeamSystem cluster (`_build_pms_cluster`) di `SettingsTab`."""
            if self._pms_cluster_built:
                return
            self._pms_cluster_built = True
            w_pms = self.setup_pms_tab()
            self.pms_tab = w_pms
            self.load_pms_settings()
            cluster_widgets = {
                "pms": ("pms_tab", w_pms),
                "pms_notes": ("pms_notes_tab", self.pms_notes_tab),
                "pms_rooms": ("pms_rooms_tab", self.pms_rooms_tab),
                "pms_pos": ("pms_pos_tab", self.pms_pos_tab),
                "pms_expiration": ("pms_expiration_tab", self.pms_expiration_tab),
                "pms_notify": ("pms_notify_tab", self.pms_notify_tab),
            }
            for k_c, (a_c, w_c) in cluster_widgets.items():
                self._built_sections.add(k_c)
                self._section_widgets[k_c] = w_c
                setattr(self, a_c, w_c)
                self._swap_placeholder_widget(k_c, w_c)

        def _make_pms_accessor(target_attr: str) -> Callable[[], QWidget]:
            """Costruisce e restituisce PMS TeamSystem accessor (`_make_pms_accessor`) di `SettingsTab`.

            Args:
                target_attr (str): Parametro relativo a destinazione / target attributo (`target_attr`).

            Returns:
                Callable[[], QWidget]: Istanza di `Callable[[], QWidget]` risultante dall'esecuzione.
            """
            def _accessor() -> QWidget:
                """Esegue l'operazione di accessor (`_accessor`) di `SettingsTab`.

                Returns:
                    QWidget: Istanza di `QWidget` risultante dall'esecuzione.
                """
                _build_pms_cluster()
                return getattr(self, target_attr)
            return _accessor

        self.register_tab("general", self.general_tab, self.tr("General Settings"))
        self.register_lazy_tab("email", self.tr("Email / Posta Elettronica"), _build_email_section, attr_name="email_tab")
        self.register_lazy_tab("signatures", self.tr("Firme Email"), lambda: EmailSignaturesWidget(), attr_name="signatures_tab")
        self.register_lazy_tab("gateway", self.tr("Gateway di Pagamento (Teya)"), _build_gateway_section, attr_name="payment_gateway_tab")
        self.register_lazy_tab("pms", self.tr("PMS (TeamSystem)"), _make_pms_accessor("pms_tab"), attr_name="pms_tab")
        self.register_lazy_tab("pms_notes", self.tr("PMS: Note Prenotazione"), _make_pms_accessor("pms_notes_tab"), attr_name="pms_notes_tab")
        self.register_lazy_tab("pms_rooms", self.tr("PMS: Note Alloggi"), _make_pms_accessor("pms_rooms_tab"), attr_name="pms_rooms_tab")
        self.register_lazy_tab("pms_pos", self.tr("PMS: Catalogo POS & Mappature"), _make_pms_accessor("pms_pos_tab"), attr_name="pms_pos_tab")
        self.register_lazy_tab("pms_expiration", self.tr("PMS: Scadenza Opzioni"), _make_pms_accessor("pms_expiration_tab"), attr_name="pms_expiration_tab")
        self.register_lazy_tab("pms_notify", self.tr("PMS: Notifiche Rilascio"), _make_pms_accessor("pms_notify_tab"), attr_name="pms_notify_tab")
        self.register_lazy_tab("scheduler", self.tr("Task Schedulati (Windows)"), lambda: SchedulerSettingsWidget(), attr_name="scheduler_tab")
        self.register_lazy_tab("microservices", self.tr("Microservizi & Cronologia Job"), lambda: MicroservicesSettingsWidget(), attr_name="microservices_tab")
        self.register_lazy_tab("checkin_ai", self.tr("AI & OCR Check-in (Ollama)"), lambda: CheckinAiSettingsWidget(), attr_name="checkin_ai_tab")
        SettingsPageRegistry.populate_feature_sections(
            self,
            crud_widget_cls=BasicCrudWidget,
            meeting_dialog_cls=MeetingRoomDialog,
        )
        self.tabs.currentChanged.connect(self.on_tab_changed)

        content_layout.addWidget(self.tabs)
        main_layout.addWidget(content_widget, 1)
        root_layout.addLayout(main_layout, 1)

        # Build Sidebar Navigation Structure
        self._build_sidebar_navigation()
        self._sync_sidebar_selection(0)
        self._update_header_breadcrumb(0)

        # Hydrate only the landing section on startup; remaining 22 sections build lazily on visit/access.
        self.load_settings()

    def _infer_lazy_section_for_attr(self, name: str) -> str | None:
        """Esegue l'operazione di infer caricamento lazy sezione documento per attributo (`_infer_lazy_section_for_attr`) di `SettingsTab`.

        Args:
            name (str): Parametro relativo a nome (`name`).

        Returns:
            str | None: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if name in self._attr_to_section:
            return self._attr_to_section[name]
        if name.startswith("pms_breakfast_"):
            return "breakfast"
        if name.startswith("hk_") or "housekeeping" in name:
            return "housekeeping"
        if (
            "teya" in name
            or name.startswith(("gw_", "payment_gateway_", "payment_link_"))
            or "_gw_" in name
            or name in (
                "save_payment_gateway_settings",
                "load_payment_gateway_settings",
            )
        ):
            return "gateway"
        if name.startswith("pms_") or name in (
            "test_pms_btn",
            "load_pms_settings",
            "save_pms_settings",
            "check_pms_option_expirations_now",
        ):
            return "pms"
        if (
            "smtp" in name
            or "imap" in name
            or name.startswith("sender_")
            or "email" in name
            or name in ("detect_folders_btn", "test_full_btn")
        ):
            return "email"
        return None

    def __getattr__(self, name: str):
        """Risolve dinamicamente l'accesso agli attributi delegati o caricati in modo lazy di `SettingsTab`.

        Args:
            name (str): Parametro relativo a nome (`name`).

        Returns:
            Istanza di `Any` risultante dall'esecuzione.

        Raises:
            AttributeError: Se l'attributo richiesto non appartiene al modulo o all'oggetto.
        """
        sec_key = self._infer_lazy_section_for_attr(name) if "_attr_to_section" in self.__dict__ else None
        if sec_key and sec_key not in self._built_sections:
            self._ensure_section_built(sec_key)
            if name in self.__dict__:
                return self.__dict__[name]
        raise AttributeError(f"'{type(self).__name__}' object has no attribute '{name}'")

    def _swap_placeholder_widget(self, key: str, real_widget: QWidget) -> None:
        """Esegue l'operazione di swap placeholder widget grafico (`_swap_placeholder_widget`) di `SettingsTab`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            real_widget (QWidget): Parametro relativo a reale widget grafico (`real_widget`).
        """
        idx = self._section_indices.get(key)
        if idx is None or idx >= self.tabs.count():
            return
        if self.tabs.widget(idx) is real_widget:
            return
        cur_idx = self.tabs.currentIndex()
        was_blocked = self.tabs.blockSignals(True)
        try:
            title = self.tabs.tabText(idx)
            old_w = self.tabs.widget(idx)
            self.tabs.removeTab(idx)
            self.tabs.insertTab(idx, real_widget, title)
            self.tabs.setCurrentIndex(cur_idx)
            if old_w is not None and old_w is not real_widget:
                old_w.deleteLater()
        finally:
            self.tabs.blockSignals(was_blocked)

    def _ensure_section_built(self, section: str | int | None) -> QWidget | None:
        """Verifica e valida sezione documento built (`_ensure_section_built`) di `SettingsTab`.

        Args:
            section (str | int | None): Parametro relativo a sezione documento (`section`).

        Returns:
            QWidget | None: Istanza di `QWidget | None` risultante dall'esecuzione.
        """
        idx = self._resolve_section_index(section)
        key = section if isinstance(section, str) else (self._section_key_for_index(idx) if idx is not None else None)
        if key is None:
            return self.tabs.widget(idx) if idx is not None else None
        if key in self._built_sections:
            return self._section_widgets.get(key) or (self.tabs.widget(idx) if idx is not None else None)
        builder = self._section_builders.get(key)
        if builder is None:
            self._built_sections.add(key)
            return self.tabs.widget(idx) if idx is not None else None
        self._built_sections.add(key)
        real_widget = builder()
        if real_widget is not None:
            self._section_widgets[key] = real_widget
            attr_name = self._section_attr_names.get(key)
            if attr_name:
                setattr(self, attr_name, real_widget)
            self._swap_placeholder_widget(key, real_widget)
        return real_widget

    def register_load_hook(self, key: str, loader: Callable[[], None]) -> None:
        """Avvia, configura o prepara caricamento hook (`register_load_hook`) di `SettingsTab`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            loader (Callable[[], None]): Parametro relativo a caricatore (`loader`).
        """
        self._load_hooks[key] = loader

    def register_save_hook(self, scope: str, saver: Callable[[], None]) -> None:
        """Avvia, configura o prepara salvataggio hook (`register_save_hook`) di `SettingsTab`.

        Args:
            scope (str): Parametro relativo a ambito transazionale (`scope`).
            saver (Callable[[], None]): Parametro relativo a saver (`saver`).
        """
        self._save_hooks.setdefault(scope, []).append(saver)

    def run_save_hooks(self, scope: str) -> None:
        """Esegue la procedura di salvataggio hooks (`run_save_hooks`) di `SettingsTab`.

        Args:
            scope (str): Parametro relativo a ambito transazionale (`scope`).
        """
        for saver in self._save_hooks.get(scope, ()):
            saver()

    def register_lazy_tab(
        self,
        key: str,
        title: str,
        factory: Callable[[], QWidget],
        *,
        attr_name: str | None = None,
    ) -> int:
        """Avvia, configura o prepara caricamento lazy scheda UI (`register_lazy_tab`) di `SettingsTab`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            title (str): Parametro relativo a titolo (`title`).
            factory (Callable[[], QWidget]): Parametro relativo a factory (`factory`).
            attr_name (str | None): Stringa o testo per attributo nome (`attr_name`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        placeholder = QWidget()
        idx = self.tabs.addTab(placeholder, title)
        self._section_indices[key] = idx
        self._section_builders[key] = factory
        if attr_name:
            self._section_attr_names[key] = attr_name
            self._attr_to_section[attr_name] = key
        return idx

    def register_tab(
        self,
        key: str,
        widget: QWidget,
        title: str,
        *,
        attr_name: str | None = None,
    ) -> int:
        """Avvia, configura o prepara scheda UI (`register_tab`) di `SettingsTab`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            widget (QWidget): Parametro relativo a widget grafico (`widget`).
            title (str): Parametro relativo a titolo (`title`).
            attr_name (str | None): Stringa o testo per attributo nome (`attr_name`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        self._built_sections.add(key)
        self._section_widgets[key] = widget
        if attr_name:
            self._section_attr_names[key] = attr_name
            self._attr_to_section[attr_name] = key
            setattr(self, attr_name, widget)
        idx = self.tabs.addTab(widget, title)
        self._section_indices[key] = idx
        return idx

    def _resolve_section_index(self, section: str | int | None) -> int | None:
        """Individua e risolve sezione documento indice (`_resolve_section_index`) di `SettingsTab`.

        Args:
            section (str | int | None): Parametro relativo a sezione documento (`section`).

        Returns:
            int | None: Valore numerico o monetario calcolato.
        """
        if isinstance(section, int):
            return section if 0 <= section < self.tabs.count() else None
        if isinstance(section, str):
            return self._section_indices.get(section)
        return None

    def _section_key_for_index(self, idx: int) -> str | None:
        """Esegue l'operazione di sezione documento chiave per indice (`_section_key_for_index`) di `SettingsTab`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).

        Returns:
            str | None: Stringa formattata o percorso risultante dall'elaborazione.
        """
        for key, sec_idx in self._section_indices.items():
            if sec_idx == idx:
                return key
        return None

    def _build_sidebar_navigation(self):
        """Costruisce la barra laterale categorizzata con icone SVG tinte e ricerca semantica (`_build_sidebar_navigation`)."""
        self.nav_tree.clear()
        categories = [
            (
                self.tr("GENERALE E SISTEMA"),
                [
                    ("general", self.tr("Generale & Predefiniti")),
                    ("languages", self.tr("Lingue Supportate")),
                ],
            ),
            (
                self.tr("CATALOGO E LISTINI"),
                [
                    ("rooms", self.tr("Tipologie Camere")),
                    ("meeting_rooms", self.tr("Sale Meeting")),
                    ("board_bases", self.tr("Trattamenti (Board Basis)")),
                    ("rate_plans", self.tr("Piani Tariffari")),
                    ("supplements", self.tr("Supplementi")),
                    ("payments", self.tr("Metodi di Pagamento")),
                ],
            ),
            (
                self.tr("MODELLI E CONTENUTI"),
                [
                    ("sections", self.tr("Sezioni Documento")),
                    ("endings", self.tr("Testi di Chiusura")),
                    ("statuses", self.tr("Stati Documento")),
                ],
            ),
            (
                self.tr("INTEGRAZIONI ESTERNE"),
                [
                    ("email", self.tr("Posta Elettronica (SMTP / IMAP)")),
                    ("signatures", self.tr("Firme Email Operatori")),
                    ("gateway", self.tr("Gateway Pagamento (Teya)")),
                ],
            ),
            (
                self.tr("PMS TEAMSYSTEM"),
                [
                    ("pms", self.tr("Connessione & Credenziali")),
                    ("pms_notes", self.tr("Note Prenotazione")),
                    ("pms_rooms", self.tr("Note Alloggi & Mappatura")),
                    ("pms_pos", self.tr("Catalogo POS & Veicoli")),
                    ("pms_expiration", self.tr("Scadenze Opzioni")),
                    ("pms_notify", self.tr("Notifiche Rilascio")),
                    ("breakfast", self.tr("Report Colazioni & Pasti")),
                    ("housekeeping", self.tr("Situazione Governante")),
                    ("night_audit", self.tr("Controllo Addebiti (Night Audit)")),
                    ("credits_audit", self.tr("Controllo Accrediti & Incassi")),
                ],
            ),
            (
                self.tr("AUTOMAZIONI E SERVIZI"),
                [
                    ("scheduler", self.tr("Task Schedulati (Server)")),
                    ("microservices", self.tr("Microservizi & Cronologia Job")),
                    ("checkin_ai", self.tr("AI & OCR Check-in (Ollama)")),
                ],
            ),
        ]

        cat_font = QFont()
        cat_font.setBold(True)
        cat_font.setPointSize(8)

        total_sections = 0
        for cat_title, items in categories:
            cat_item = QTreeWidgetItem(self.nav_tree)
            cat_item.setText(0, cat_title)
            cat_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            cat_item.setFont(0, cat_font)
            cat_item.setForeground(0, QColor("#64748B"))

            for section_key, item_title in items:
                total_sections += 1
                child = QTreeWidgetItem(cat_item)
                child.setText(0, item_title)
                child.setData(0, Qt.ItemDataRole.UserRole, section_key)
                child.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                meta = SETTINGS_SECTION_META.get(section_key)
                if meta is not None:
                    child.setToolTip(0, meta.subtitle)
                    ico = tinted_svg_icon(resource_path(meta.icon_relpath), meta.accent_color, 15)
                    if not ico.isNull():
                        child.setIcon(0, ico)

        if hasattr(self, "section_count_badge"):
            self.section_count_badge.setText(str(total_sections))
        self.nav_tree.expandAll()
        self._all_categories_expanded = True

    def _toggle_all_categories(self) -> None:
        """Alterna espansione e compressione di tutte le categorie nella barra laterale (`_toggle_all_categories`)."""
        if self._all_categories_expanded:
            self.nav_tree.collapseAll()
            self._all_categories_expanded = False
            self.toggle_tree_btn.setText(self.tr("Espandi Categorie"))
        else:
            self.nav_tree.expandAll()
            self._all_categories_expanded = True
            self.toggle_tree_btn.setText(self.tr("Comprimi Categorie"))

    def _select_first_visible_nav_item(self) -> None:
        """Attiva la prima sezione visibile risultante dal filtro di ricerca alla pressione di Invio (`_select_first_visible_nav_item`)."""
        for i in range(self.nav_tree.topLevelItemCount()):
            cat = self.nav_tree.topLevelItem(i)
            if cat.isHidden():
                continue
            for j in range(cat.childCount()):
                child = cat.child(j)
                if not child.isHidden():
                    self.nav_tree.setCurrentItem(child)
                    section_key = child.data(0, Qt.ItemDataRole.UserRole)
                    tab_idx = self._resolve_section_index(section_key)
                    if tab_idx is not None:
                        self.tabs.setCurrentIndex(tab_idx)
                    return

    def _on_nav_item_clicked(self, item: QTreeWidgetItem, column: int):
        """Gestisce l'evento o il callback relativo a navigazione elemento cliccato (`_on_nav_item_clicked`) di `SettingsTab`.

        Args:
            item (QTreeWidgetItem): Elemento singolo della collezione in elaborazione.
            column (int): Parametro relativo a colonna (`column`).
        """
        section_key = item.data(0, Qt.ItemDataRole.UserRole)
        if section_key is None and item.childCount() > 0:
            first_child = item.child(0)
            section_key = first_child.data(0, Qt.ItemDataRole.UserRole)
            self._is_syncing_nav = True
            try:
                self.nav_tree.setCurrentItem(first_child)
            finally:
                self._is_syncing_nav = False
        tab_idx = self._resolve_section_index(section_key)
        if tab_idx is not None and not self._is_syncing_nav:
            self.tabs.setCurrentIndex(tab_idx)

    def _on_nav_current_changed(self, current: QTreeWidgetItem | None, previous: QTreeWidgetItem | None):
        """Gestisce l'evento o il callback relativo a navigazione corrente modificato (`_on_nav_current_changed`) di `SettingsTab`.

        Args:
            current (QTreeWidgetItem | None): Parametro relativo a corrente (`current`).
            previous (QTreeWidgetItem | None): Parametro relativo a precedente (`previous`).
        """
        if current is not None and not self._is_syncing_nav:
            section_key = current.data(0, Qt.ItemDataRole.UserRole)
            if section_key is None and current.childCount() > 0:
                first_child = current.child(0)
                section_key = first_child.data(0, Qt.ItemDataRole.UserRole)
                self._is_syncing_nav = True
                try:
                    self.nav_tree.setCurrentItem(first_child)
                finally:
                    self._is_syncing_nav = False
            tab_idx = self._resolve_section_index(section_key)
            if tab_idx is not None and self.tabs.currentIndex() != tab_idx:
                self.tabs.setCurrentIndex(tab_idx)

    def _sync_sidebar_selection(self, idx: int):
        """Aggiorna e sincronizza barra laterale selezione (`_sync_sidebar_selection`) di `SettingsTab`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        target_key = self._section_key_for_index(idx)
        self._is_syncing_nav = True
        try:
            for i in range(self.nav_tree.topLevelItemCount()):
                cat = self.nav_tree.topLevelItem(i)
                for j in range(cat.childCount()):
                    child = cat.child(j)
                    data = child.data(0, Qt.ItemDataRole.UserRole)
                    if (target_key is not None and data == target_key) or data == idx:
                        self.nav_tree.setCurrentItem(child)
                        return
        finally:
            self._is_syncing_nav = False

    def _update_header_breadcrumb(self, idx: int):
        """Aggiorna la barra Hospitality Navy con categoria, titolo e sottotitolo della sezione attiva (`_update_header_breadcrumb`).

        Args:
            idx (int): Indice della scheda corrente nel `QTabWidget` master.
        """
        target_key = self._section_key_for_index(idx)
        meta = SETTINGS_SECTION_META.get(target_key or "")
        for i in range(self.nav_tree.topLevelItemCount()):
            cat = self.nav_tree.topLevelItem(i)
            for j in range(cat.childCount()):
                child = cat.child(j)
                data = child.data(0, Qt.ItemDataRole.UserRole)
                if (target_key is not None and data == target_key) or data == idx:
                    if hasattr(self, "header_category_badge"):
                        self.header_category_badge.setText(cat.text(0))
                    self.breadcrumb_lbl.setText(child.text(0))
                    if hasattr(self, "header_subtitle_lbl"):
                        self.header_subtitle_lbl.setText(meta.subtitle if meta is not None else "")
                    return
        if idx < self.tabs.count():
            self.breadcrumb_lbl.setText(self.tabs.tabText(idx))
            if hasattr(self, "header_subtitle_lbl"):
                self.header_subtitle_lbl.setText(meta.subtitle if meta is not None else "")

    def _filter_navigation(self, query: str):
        """Filtra la barra laterale per titolo, categoria, descrizione e parole chiave semantiche (`_filter_navigation`).

        Args:
            query (str): Testo digitato nella casella di ricerca rapida.
        """
        tokens = [tok for tok in (query or "").strip().lower().split() if tok]
        visible_count = 0
        for i in range(self.nav_tree.topLevelItemCount()):
            cat = self.nav_tree.topLevelItem(i)
            cat_text = cat.text(0).lower()
            cat_has_visible_child = False
            for j in range(cat.childCount()):
                child = cat.child(j)
                sec_key = str(child.data(0, Qt.ItemDataRole.UserRole) or "")
                meta = SETTINGS_SECTION_META.get(sec_key)
                haystack_parts = [cat_text, child.text(0).lower(), sec_key.lower()]
                if meta is not None:
                    haystack_parts.append(meta.subtitle.lower())
                    haystack_parts.extend(k.lower() for k in meta.keywords)
                haystack = " ".join(haystack_parts)
                matches = not tokens or all(tok in haystack for tok in tokens)
                child.setHidden(not matches)
                if matches:
                    cat_has_visible_child = True
                    visible_count += 1
            cat.setHidden(not cat_has_visible_child and bool(tokens))
            if tokens and cat_has_visible_child:
                cat.setExpanded(True)

        if hasattr(self, "search_status_lbl"):
            if tokens:
                self.search_status_lbl.setText(
                    self.tr("{n} sezioni trovate").format(n=visible_count)
                    if visible_count != 1
                    else self.tr("1 sezione trovata")
                )
                self.search_status_lbl.setVisible(True)
            else:
                self.search_status_lbl.setVisible(False)
        if hasattr(self, "search_empty_frame"):
            self.search_empty_frame.setVisible(bool(tokens) and visible_count == 0)
            self.nav_tree.setVisible(not (bool(tokens) and visible_count == 0))

    def on_tab_changed(self, idx: int):
        """Gestisce l'evento o il callback relativo a scheda UI modificato (`on_tab_changed`) di `SettingsTab`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        key = self._section_key_for_index(idx)
        already_built = key in self._built_sections if key else True
        w = self._ensure_section_built(idx)
        if already_built and hasattr(w, "load_data"):
            w.load_data()
        self._sync_sidebar_selection(idx)
        self._update_header_breadcrumb(idx)

    def open_section(self, section: str | int) -> None:
        """Avvia, configura o prepara sezione documento (`open_section`) di `SettingsTab`.

        Args:
            section (str | int): Parametro relativo a sezione documento (`section`).
        """
        idx = self._resolve_section_index(section)
        if idx is not None:
            self._ensure_section_built(idx)
            self.tabs.setCurrentIndex(idx)

    def changeEvent(self, event: QEvent) -> None:
        """Esegue l'operazione di modifica evento (`changeEvent`) di `SettingsTab`.

        Args:
            event (QEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    def retranslate_ui(self) -> None:
        """Aggiorna dinamicamente tutte le etichette e i testi traducibili dell'interfaccia di `SettingsTab`.
        """
        section_titles = [
            ("general", self.tr("General Settings")),
            ("email", self.tr("Email / Posta Elettronica")),
            ("signatures", self.tr("Firme Email")),
            ("gateway", self.tr("Gateway di Pagamento (Teya)")),
            ("pms", self.tr("PMS (TeamSystem)")),
            ("rooms", self.tr("Room Types")),
            ("meeting_rooms", self.tr("Meeting Rooms")),
            ("board_bases", self.tr("Board Basis")),
            ("rate_plans", self.tr("Rate Plans")),
            ("supplements", self.tr("Supplements")),
            ("payments", self.tr("Payment Methods")),
            ("sections", self.tr("Template Sections")),
            ("endings", self.tr("Document Endings")),
            ("statuses", self.tr("Document Statuses")),
            ("languages", self.tr("Languages")),
            ("pms_notes", self.tr("PMS: Note Prenotazione")),
            ("pms_rooms", self.tr("PMS: Note Alloggi")),
            ("pms_pos", self.tr("PMS: Catalogo POS & Mappature")),
            ("pms_expiration", self.tr("PMS: Scadenza Opzioni")),
            ("pms_notify", self.tr("PMS: Notifiche Rilascio")),
            ("breakfast", self.tr("PMS: Report Colazioni")),
            ("housekeeping", self.tr("PMS: Situazione Governante")),
            ("scheduler", self.tr("Task Schedulati (Windows)")),
            ("microservices", self.tr("Microservizi & Cronologia Job")),
            ("checkin_ai", self.tr("AI & OCR Check-in (Ollama)")),
        ]
        for key, title in section_titles:
            idx = self._section_indices.get(key)
            if idx is not None and idx < self.tabs.count():
                self.tabs.setTabText(idx, title)
        self._build_sidebar_navigation()
        self._sync_sidebar_selection(self.tabs.currentIndex())
        self._update_header_breadcrumb(self.tabs.currentIndex())

    def shutdown(self) -> None:
        """Esegue l'operazione di arresto (`shutdown`) di `SettingsTab`."""
        for attr in ("_pms_verify_worker", "_pms_opt_check_worker", "_teya_verify_worker", "_email_diag_worker"):
            worker = self.__dict__.get(attr)
            if worker is not None:
                setattr(self, attr, stop_background_task(worker))
        for tab_attr in ("scheduler_tab", "microservices_tab", "checkin_ai_tab"):
            sub = self.__dict__.get(tab_attr)
            if sub is not None and hasattr(sub, "shutdown"):
                sub.shutdown()
