"""Modulo `ui/shell/menu_bar.py` dedicato a barra dei menu barra (della shell principale PyQt6)."""
from __future__ import annotations

from typing import Callable
from PyQt6.QtGui import QAction

from ui.shell.protocols import AppShellProtocol


class MenuBarController:
    """Coordinatore operativo `MenuBarController` responsabile di barra dei menu barra controller (della shell principale PyQt6).

    Attributes:
        _window: Parametro relativo a finestra (`_window`).
        _translatables (list[tuple[object, Callable[[], str]]]): Parametro relativo a translatables (`_translatables`).
    """

    def __init__(self, window: AppShellProtocol) -> None:
        """Inizializza una nuova istanza di `MenuBarController` configurando lo stato interno e le dipendenze.

        Args:
            window (AppShellProtocol): Parametro relativo a finestra (`window`).
        """
        self._window = window
        self._translatables: list[tuple[object, Callable[[], str]]] = []

    def build(self) -> None:
        """Esegue l'operazione di costruzione (`build`) di `MenuBarController`."""
        menu_bar = self._window.menuBar()
        self._translatables.clear()

        self._build_file_menu(menu_bar)
        self._build_settings_menu(menu_bar)

    def _build_file_menu(self, menu_bar) -> None:
        """Costruisce e restituisce file barra dei menu (`_build_file_menu`) di `MenuBarController`.

        Args:
            menu_bar: Parametro relativo a barra dei menu barra (`menu_bar`).
        """
        tr = self._window.tr
        file_menu = menu_bar.addMenu(tr("&File"))
        self._window.file_menu = file_menu
        self._translatables.append((file_menu, lambda: tr("&File")))

        # Action "Create" lives on Dashboard UI; keep QAction on window for Ctrl+N shortcut
        action_create = QAction(tr("Create"), self._window)
        action_create.setShortcut("Ctrl+N")
        action_create.triggered.connect(self._window.create_new_document)
        self._window.addAction(action_create)
        self._window.action_create = action_create
        self._translatables.append((action_create, lambda: tr("Create")))

        file_actions = [
            ("action_home", lambda: tr("🏠 Home / Moduli"), "Ctrl+0", self._window.show_home),
            ("action_generator", lambda: tr("Document Generator"), "Ctrl+2", self._window.show_generator),
            ("action_dashboard", lambda: tr("Dashboard Preventivi/Conferme"), "Ctrl+1", self._window.show_dashboard),
        ]
        for attr_name, label_fn, shortcut, slot in file_actions:
            self._register_menu_action(file_menu, attr_name, label_fn, slot, shortcut=shortcut)

        file_menu.addSeparator()
        self._register_menu_action(
            file_menu,
            "action_breakfast",
            lambda: tr("🥐 Report Colazioni & Pasti..."),
            self._window.show_breakfast_report,
            shortcut="Ctrl+B",
        )
        self._register_menu_action(
            file_menu,
            "action_housekeeping",
            lambda: tr("🧹 Situazione Governante..."),
            self._window.show_housekeeping_report,
            shortcut="Ctrl+H",
        )
        self._register_menu_action(
            file_menu,
            "action_checkin_mobile",
            lambda: tr("📱 Check-in da Smartphone..."),
            self._window.show_checkin_mobile,
            shortcut="Ctrl+K",
        )
        self._register_menu_action(
            file_menu,
            "action_night_audit",
            lambda: tr("🌙 Controllo Addebiti Bar & Ristorante..."),
            self._window.show_night_audit_dialog,
            shortcut="Ctrl+E",
        )
        self._register_menu_action(
            file_menu,
            "action_credits_audit",
            lambda: tr("💳 Controllo Accrediti & Incassi..."),
            self._window.show_credits_audit_dialog,
            shortcut="Ctrl+I",
        )
        self._register_menu_action(
            file_menu,
            "action_automations",
            lambda: tr("🤖 Automazioni & Task Scheduler..."),
            lambda: self._window.open_settings_section("scheduler"),
            shortcut="Ctrl+T",
        )
        file_menu.addSeparator()
        self._register_menu_action(
            file_menu,
            "action_exit",
            lambda: tr("&Esci"),
            self._window.close,
            shortcut="Ctrl+Q",
        )

    def _build_settings_menu(self, menu_bar) -> None:
        """Costruisce e restituisce impostazioni barra dei menu (`_build_settings_menu`) di `MenuBarController`.

        Args:
            menu_bar: Parametro relativo a barra dei menu barra (`menu_bar`).
        """
        tr = self._window.tr
        settings_menu = menu_bar.addMenu(tr("&Settings"))
        self._window.settings_menu = settings_menu
        self._translatables.append((settings_menu, lambda: tr("&Settings")))

        categories = [
            (
                "menu_cat_general",
                lambda: tr("🏢 Generale & Sistema"),
                [
                    ("general", lambda: tr("⚙️ Generale & Predefiniti")),
                    ("languages", lambda: tr("🌐 Lingue Supportate")),
                ],
            ),
            (
                "menu_cat_catalog",
                lambda: tr("🛎️ Catalogo & Listini"),
                [
                    ("rooms", lambda: tr("🛏️ Tipologie Camere")),
                    ("meeting_rooms", lambda: tr("🏛️ Sale Meeting")),
                    ("board_bases", lambda: tr("🍽️ Trattamenti (Board Basis)")),
                    ("rate_plans", lambda: tr("🏷️ Piani Tariffari")),
                    ("supplements", lambda: tr("✨ Supplementi")),
                    ("payments", lambda: tr("💳 Metodi di Pagamento")),
                ],
            ),
            (
                "menu_cat_templates",
                lambda: tr("📝 Modelli & Contenuti"),
                [
                    ("sections", lambda: tr("📑 Sezioni Documento")),
                    ("endings", lambda: tr("✍️ Testi di Chiusura")),
                    ("statuses", lambda: tr("🏷️ Stati Documento")),
                ],
            ),
            (
                "menu_cat_integrations",
                lambda: tr("🔌 Integrazioni Esterne"),
                [
                    ("email", lambda: tr("✉️ Posta Elettronica (SMTP / IMAP)")),
                    ("signatures", lambda: tr("🖋️ Firme Email Operatori")),
                    ("gateway", lambda: tr("💳 Gateway Pagamento (Teya)")),
                    ("__action:teya_auth__", lambda: tr("🔐 Risolvi CAPTCHA / Rinnova Teya...")),
                ],
            ),
            (
                "menu_cat_pms",
                lambda: tr("🏨 PMS TeamSystem"),
                [
                    ("pms", lambda: tr("🔑 Connessione & Credenziali")),
                    ("pms_notes", lambda: tr("📝 Note Prenotazione")),
                    ("pms_rooms", lambda: tr("🛏️ Note Alloggi & Servizi")),
                    ("pms_pos", lambda: tr("🏪 Catalogo POS & Mappature")),
                    ("pms_expiration", lambda: tr("⏱️ Gestione Scadenze Opzioni")),
                    ("pms_notify", lambda: tr("📬 Notifiche Rilascio")),
                    ("breakfast", lambda: tr("🥐 Report Colazioni & Pasti")),
                    ("housekeeping", lambda: tr("🧹 Situazione Governante")),
                    ("night_audit", lambda: tr("🌙 Controllo Addebiti (Night Audit)")),
                    ("credits_audit", lambda: tr("💳 Controllo Accrediti & Incassi")),
                ],
            ),
            (
                "menu_cat_automations",
                lambda: tr("🤖 Automazioni & Microservizi"),
                [
                    ("scheduler", lambda: tr("🗓️ Task Schedulati (Windows)")),
                    ("microservices", lambda: tr("🔌 Microservizi & Cronologia Job")),
                    ("checkin_ai", lambda: tr("🧠 AI & OCR Check-in (Ollama)")),
                    ("__action:server_conn__", lambda: tr("🌐 Connessione Server LAN / .psconnect...")),
                ],
            ),
        ]

        for attr_name, title_fn, items in categories:
            submenu = settings_menu.addMenu(title_fn())
            setattr(self._window, attr_name, submenu)
            self._translatables.append((submenu, title_fn))

            for section_key, label_fn in items:
                action = submenu.addAction(label_fn())
                if section_key == "__action:teya_auth__":
                    action.triggered.connect(self._window.open_teya_auth_dialog)
                elif section_key == "__action:server_conn__":
                    action.triggered.connect(self._window.open_server_connection_dialog)
                else:
                    action.triggered.connect(
                        lambda checked=False, key=section_key: self._window.open_settings_section(key)
                    )
                self._translatables.append((action, label_fn))

    def _register_menu_action(
        self,
        menu,
        attr_name: str,
        label_fn: Callable[[], str],
        slot: Callable[[], None],
        shortcut: str | None = None,
    ) -> QAction:
        """Avvia, configura o prepara barra dei menu action (`_register_menu_action`) di `MenuBarController`.

        Args:
            menu: Parametro relativo a barra dei menu (`menu`).
            attr_name (str): Stringa o testo per attributo nome (`attr_name`).
            label_fn (Callable[[], str]): Funzione callable o callback per etichetta funzione (`label_fn`).
            slot (Callable[[], None]): Parametro relativo a slot orario (`slot`).
            shortcut (str | None): Parametro relativo a scorciatoia (`shortcut`).

        Returns:
            QAction: Istanza di `QAction` risultante dall'esecuzione.
        """
        action = menu.addAction(label_fn())
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        setattr(self._window, attr_name, action)
        self._translatables.append((action, label_fn))
        return action

    def retranslate(self) -> None:
        """Esegue l'operazione di ritraduzione dinamica (`retranslate`) di `MenuBarController`."""
        for widget, label_fn in self._translatables:
            if hasattr(widget, "setTitle"):
                widget.setTitle(label_fn())
            elif hasattr(widget, "setText"):
                widget.setText(label_fn())
