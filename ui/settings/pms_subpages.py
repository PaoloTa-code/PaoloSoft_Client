"""Modulo `ui/settings/pms_subpages.py` dedicato alle sottopagine Impostazioni TeamSystem PMS (`ui/settings/pms_subpages.py`)."""
from __future__ import annotations

from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from core.property_profile import DEFAULT_PROPERTY_PROFILE
from services.contracts.pms import DEFAULT_OPTION_RELEASE_NOTE_TEMPLATE
from .common import _get_supported_languages
from .headers_editor import BrowserHeadersEditorWidget
from .theme import (
    SETTINGS_SECTION_META,
    SettingsInfoBanner,
    SettingsSectionCard,
    apply_status_pill_style,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)

DEFAULT_TEAMSYSTEM_PMS_URL = DEFAULT_PROPERTY_PROFILE.default_pms_url

_PMS_NOTE_PLACEHOLDERS: tuple[tuple[str, str], ...] = (
    ("{confirmation_code}", "Rif. Conferma"),
    ("{quote_code}", "da Prev."),
    ("{guest_notes}", "Note Ospite"),
    ("{payment_text}", "Testo Pagamento"),
    ("{payment_status}", "Stato Pagamento"),
    ("{payment_link}", "Link Pagamento"),
    ("{gateway_name}", "Gateway"),
    ("{card_circuit}", "Circuito Carta"),
    ("{payment_verified_at}", "Verificato il"),
    ("{caparra}", "Caparra"),
    ("{balance}", "Saldo"),
    ("{grand_total}", "Totale Conferma"),
    ("{payment_summary}", "Riepilogo Pagamento"),
    ("{guest_name}", "Nome Ospite"),
    ("{guest_language}", "Lingua"),
    ("{operator}", "Operatore"),
    ("{party_composition}", "Ospiti"),
    ("{rooms_summary}", "Camere"),
    ("{stay_dates}", "Date"),
)


def create_pms_page_shell(title_html: str, desc_text: str) -> tuple[QWidget, QVBoxLayout]:
    """Costruisce una shell pagina PMS scrollabile compatibile con chiamanti legacy (`create_pms_page_shell`).

    Args:
        title_html (str): Titolo testuale o HTML della sottopagina.
        desc_text (str): Descrizione sintetica della sottopagina.

    Returns:
        tuple[QWidget, QVBoxLayout]: Coppia `(page_widget, body_layout)`.
    """
    clean_title = title_html.replace("<b>", "").replace("</b>", "")
    page, body_layout, _title_lbl = build_settings_page_shell(
        clean_title,
        desc_text,
        accent_color="#1D4ED8",
        scrollable=True,
    )
    return page, body_layout


def create_pms_footer_bar(
    owner: Any,
    *,
    include_test_btn: bool = False,
    on_save: Callable[[], Any],
    on_test: Callable[[], Any] | None = None,
) -> tuple[QWidget, QLabel]:
    """Costruisce la barra azioni PMS compatibile con eventuali chiamanti legacy (`create_pms_footer_bar`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.
        include_test_btn (bool): Se `True`, include il pulsante `Verifica Accesso PMS`.
        on_save (Callable[[], Any]): Callback di salvataggio impostazioni PMS.
        on_test (Callable[[], Any] | None): Callback opzionale di verifica connessione.

    Returns:
        tuple[QWidget, QLabel]: Coppia `(bar_widget, status_label)`.
    """
    bar = QWidget()
    bar.setObjectName("settingsTransparentBox")
    layout = QHBoxLayout(bar)
    layout.setContentsMargins(0, 6, 0, 0)
    layout.setSpacing(8)

    save_btn = QPushButton(owner.tr("Salva Impostazioni PMS"))
    save_btn.setObjectName("settingsPrimaryBtn")
    save_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
    save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    save_btn.clicked.connect(on_save)
    layout.addWidget(save_btn)

    if include_test_btn:
        owner.save_pms_btn = save_btn
        owner.test_pms_btn = QPushButton(owner.tr("Verifica Accesso PMS"))
        owner.test_pms_btn.setObjectName("settingsSecondaryBtn")
        owner.test_pms_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        owner.test_pms_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if on_test is not None:
            owner.test_pms_btn.clicked.connect(on_test)
        layout.addWidget(owner.test_pms_btn)

    status_lbl = QLabel()
    status_lbl.setVisible(False)
    layout.addWidget(status_lbl)
    layout.addStretch(1)

    if not hasattr(owner, "_pms_status_labels"):
        owner._pms_status_labels = []
    owner._pms_status_labels.append(status_lbl)
    return bar, status_lbl


def _build_pms_sticky_page(
    owner: Any,
    section_key: str,
    title: str,
    subtitle: str,
    *,
    include_test_btn: bool = False,
) -> tuple[QWidget, QVBoxLayout, QLabel]:
    """Costruisce la shell PMS con barra azioni fissa superiore (Salva sempre visibile + badge stato) (`_build_pms_sticky_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.
        section_key (str): Chiave sezione in `SETTINGS_SECTION_META`.
        title (str): Titolo pagina.
        subtitle (str): Sottotitolo pagina.
        include_test_btn (bool): Se `True`, aggiunge `Verifica Accesso PMS` accanto a Salva.

    Returns:
        tuple[QWidget, QVBoxLayout, QLabel]: Tripla `(page_widget, body_layout, status_label)`.
    """
    meta = SETTINGS_SECTION_META.get(section_key)
    accent = meta.accent_color if meta else "#1D4ED8"

    status_lbl = QLabel()
    status_lbl.setVisible(False)
    if not hasattr(owner, "_pms_status_labels"):
        owner._pms_status_labels = []
    owner._pms_status_labels.append(status_lbl)

    actions: list[QWidget] = []
    if include_test_btn:
        owner.test_pms_btn = QPushButton(owner.tr("Verifica Accesso PMS"))
        owner.test_pms_btn.setObjectName("settingsSecondaryBtn")
        owner.test_pms_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        owner.test_pms_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        owner.test_pms_btn.clicked.connect(owner.test_pms_connection)
        actions.append(owner.test_pms_btn)

    save_btn = QPushButton(owner.tr("Salva Impostazioni PMS"))
    save_btn.setObjectName("settingsPrimaryBtn")
    save_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
    save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    save_btn.clicked.connect(owner.save_pms_settings)
    if include_test_btn:
        owner.save_pms_btn = save_btn
        owner.pms_status_lbl = status_lbl
    actions.append(save_btn)

    page, layout, _title_lbl = build_settings_page_shell(
        title,
        subtitle,
        accent_color=accent,
        badge_widget=status_lbl,
        actions=actions,
        scrollable=True,
    )
    return page, layout, status_lbl


def build_pms_connection_page(owner: Any) -> QWidget:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Connessione e Accesso` (`build_pms_connection_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.

    Returns:
        QWidget: Pagina configurata con credenziali, opzioni headless ed editor header HTTP collassabile.
    """
    meta = SETTINGS_SECTION_META.get("pms")
    page, layout, _status_lbl = _build_pms_sticky_page(
        owner,
        "pms",
        owner.tr("Connessione e Accesso TeamSystem PMS"),
        meta.subtitle if meta else owner.tr("Configura credenziali, endpoint e modalità browser."),
        include_test_btn=True,
    )

    cred_card = SettingsSectionCard(
        owner.tr("Credenziali ed Endpoint TeamSystem ID"),
        accent_color="#1D4ED8",
        subtitle=owner.tr("Accesso utilizzato dal Server per Layer 1 GraphQL e automazione fallback."),
    )
    grid = QGridLayout()
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(10)

    owner.pms_provider_combo = configure_responsive_combo(QComboBox(), min_chars=14)
    owner.pms_provider_combo.addItem(
        "TeamSystem Hospitality (hospitality-pms.teamsystem.cloud)",
        "teamsystem",
    )

    owner.pms_url_input = QLineEdit()
    owner.pms_url_input.setPlaceholderText(DEFAULT_TEAMSYSTEM_PMS_URL)

    owner.pms_username_input = QLineEdit()
    owner.pms_username_input.setPlaceholderText(owner.tr("Email TeamSystem ID (es. nome@hotel.it)"))

    owner.pms_password_input = QLineEdit()
    owner.pms_password_input.setEchoMode(QLineEdit.EchoMode.Password)
    pwd_wrap = QWidget()
    pwd_wrap.setObjectName("settingsTransparentBox")
    pwd_layout = QHBoxLayout(pwd_wrap)
    pwd_layout.setContentsMargins(0, 0, 0, 0)
    pwd_layout.setSpacing(6)
    pwd_layout.addWidget(owner.pms_password_input, 1)
    owner.pms_show_pwd_btn = QPushButton(owner.tr("Mostra"))
    owner.pms_show_pwd_btn.setObjectName("settingsGhostBtn")
    owner.pms_show_pwd_btn.setCheckable(True)
    owner.pms_show_pwd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_show_pwd_btn.toggled.connect(
        lambda checked: owner.pms_password_input.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
    )
    pwd_layout.addWidget(owner.pms_show_pwd_btn)

    grid.addWidget(make_field_block(owner.tr("Provider PMS"), owner.pms_provider_combo), 0, 0)
    grid.addWidget(make_field_block(owner.tr("URL Login PMS"), owner.pms_url_input), 0, 1)
    grid.addWidget(make_field_block(owner.tr("Email TeamSystem ID"), owner.pms_username_input), 1, 0)
    grid.addWidget(make_field_block(owner.tr("Password TeamSystem ID"), pwd_wrap), 1, 1)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    cred_card.body_layout.addLayout(grid)

    owner.pms_headless_cb = QCheckBox(
        owner.tr("Esegui automazione browser in background (Headless — consigliato)")
    )
    owner.pms_headless_cb.setChecked(True)
    cred_card.body_layout.addWidget(owner.pms_headless_cb)

    cred_card.body_layout.addWidget(
        SettingsInfoBanner(
            owner.tr(
                "Usa <b>Verifica Accesso PMS</b> nella barra in alto per validare in sicurezza le credenziali "
                "senza creare né modificare prenotazioni o movimenti contabili."
            ),
            tone="info",
        )
    )
    layout.addWidget(cred_card)

    owner.pms_headers_editor = BrowserHeadersEditorWidget("TeamSystem PMS", parent=page)
    layout.addWidget(owner.pms_headers_editor)
    layout.addStretch(1)

    install_settings_wheel_guard(page)
    return page


def _build_note_chips_panel(owner: Any) -> QFrame:
    """Costruisce il pannello compatto a righe ordinate con i segnaposto cliccabili delle note PMS (`_build_note_chips_panel`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.

    Returns:
        QFrame: Sub-card contenente i pulsanti chip segnaposto senza scrollbar orizzontale.
    """
    box = QFrame()
    box.setObjectName("settingsSubCard")
    vbox = QVBoxLayout(box)
    vbox.setContentsMargins(12, 10, 12, 10)
    vbox.setSpacing(6)

    lbl = QLabel(owner.tr("Segnaposto rapidi (clicca per inserire nel template attivo):"))
    lbl.setObjectName("settingsFieldLabel")
    vbox.addWidget(lbl)

    row_size = 7
    for start in range(0, len(_PMS_NOTE_PLACEHOLDERS), row_size):
        chunk = _PMS_NOTE_PLACEHOLDERS[start : start + row_size]
        row_h = QHBoxLayout()
        row_h.setContentsMargins(0, 0, 0, 0)
        row_h.setSpacing(5)
        for tag, title in chunk:
            btn = QPushButton(f"+ {title}")
            btn.setObjectName("settingsChipBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(f"Inserisci {tag}")
            btn.clicked.connect(lambda _checked=False, t=tag: owner._insert_placeholder_to_pms_note(t))
            row_h.addWidget(btn)
        row_h.addStretch(1)
        vbox.addLayout(row_h)
    return box


def build_pms_notes_page(owner: Any, pms_port: Any) -> QWidget:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Template Note Prenotazione` (`build_pms_notes_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.
        pms_port (Any): Porta `PmsSettingsPort` con preset e motore di anteprima note.

    Returns:
        QWidget: Pagina configurata con preset, chip segnaposto e anteprima live affiancata.
    """
    meta = SETTINGS_SECTION_META.get("pms_notes")
    page, layout, _status_lbl = _build_pms_sticky_page(
        owner,
        "pms_notes",
        owner.tr("Template 'Nota Prenotazione' PMS"),
        meta.subtitle if meta else owner.tr("Personalizza i testi inseriti nelle Note Prenotazione TeamSystem."),
    )

    owner._last_focused_pms_note_edit = None
    owner._pms_preview_gateway_name = "Teya"

    # Card 1: Nota Conferma
    owner.pms_reset_template_btn = QPushButton(owner.tr("Ripristina 2 Righe"))
    owner.pms_reset_template_btn.setObjectName("settingsGhostBtn")
    owner.pms_reset_template_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_reset_template_btn.clicked.connect(owner._reset_pms_note_template)

    conf_card = SettingsSectionCard(
        owner.tr("Nota Prenotazione — Conferme"),
        accent_color="#1D4ED8",
        subtitle=owner.tr("Modello applicato alle prenotazioni confermate con anteprima in tempo reale."),
        header_actions=[owner.pms_reset_template_btn],
    )

    owner.pms_note_preset_combo = configure_responsive_combo(QComboBox(), min_chars=16)
    owner.pms_note_preset_combo.addItem(
        owner.tr("Sintetico 2 righe (Predefinito — Codice, Note, Pagamento)"),
        pms_port.preset_clean_2_lines,
    )
    owner.pms_note_preset_combo.addItem(
        owner.tr("Completo con Operatore e Lingua (3 righe)"),
        pms_port.preset_executive_3_lines,
    )
    owner.pms_note_preset_combo.addItem(
        owner.tr("Focus Finanziario (Totale, Caparra, Saldo, Pagamento Online)"),
        pms_port.preset_financial_focus,
    )
    owner.pms_note_preset_combo.addItem(
        owner.tr("Accoglienza Reception (Ospiti, Lingua, Note, Pagamento)"),
        pms_port.preset_reception_full,
    )
    owner.pms_note_preset_combo.addItem(owner.tr("Personalizzato..."), "custom")
    owner.pms_note_preset_combo.currentIndexChanged.connect(owner._on_pms_preset_combo_changed)
    conf_card.body_layout.addWidget(make_field_block(owner.tr("Modello predefinito / Preset"), owner.pms_note_preset_combo))

    conf_card.body_layout.addWidget(_build_note_chips_panel(owner))

    editor_grid = QGridLayout()
    editor_grid.setHorizontalSpacing(14)
    editor_grid.setVerticalSpacing(6)

    owner.pms_note_template_edit = QPlainTextEdit()
    owner.pms_note_template_edit.setPlaceholderText(pms_port.preset_clean_2_lines)
    owner.pms_note_template_edit.setFixedHeight(124)
    owner.pms_note_template_edit.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
    owner.pms_note_template_edit.installEventFilter(owner)
    owner.pms_note_template_edit.textChanged.connect(owner._on_pms_note_template_changed)

    owner.pms_note_preview_edit = QPlainTextEdit()
    owner.pms_note_preview_edit.setReadOnly(True)
    owner.pms_note_preview_edit.setFixedHeight(124)
    owner.pms_note_preview_edit.setStyleSheet(
        "font-family: Consolas, monospace; font-size: 12px; background-color: #F8FAFC; color: #0F172A;"
    )

    editor_grid.addWidget(make_field_block(owner.tr("Template Conferma"), owner.pms_note_template_edit), 0, 0)
    editor_grid.addWidget(
        make_field_block(owner.tr("Anteprima Conferma in tempo reale"), owner.pms_note_preview_edit),
        0,
        1,
    )
    editor_grid.setColumnStretch(0, 1)
    editor_grid.setColumnStretch(1, 1)
    conf_card.body_layout.addLayout(editor_grid)
    layout.addWidget(conf_card)

    # Card 2: Nota Opzione / Preventivo + Riga rilascio
    owner.pms_reset_quote_template_btn = QPushButton(owner.tr("Ripristina Predefinito Opzione"))
    owner.pms_reset_quote_template_btn.setObjectName("settingsGhostBtn")
    owner.pms_reset_quote_template_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_reset_quote_template_btn.clicked.connect(owner._reset_pms_quote_note_template)

    opt_card = SettingsSectionCard(
        owner.tr("Nota Prenotazione — Preventivi (Opzioni PMS)"),
        accent_color="#0284C7",
        subtitle=owner.tr("Modello applicato alle prenotazioni inserite in stato 'Opzionata' e riga di scadenza automatica."),
        header_actions=[owner.pms_reset_quote_template_btn],
    )
    quote_grid = QGridLayout()
    quote_grid.setHorizontalSpacing(14)
    quote_grid.setVerticalSpacing(6)

    owner.pms_quote_note_template_edit = QPlainTextEdit()
    owner.pms_quote_note_template_edit.setPlaceholderText(pms_port.preset_quote_clean)
    owner.pms_quote_note_template_edit.setFixedHeight(96)
    owner.pms_quote_note_template_edit.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
    owner.pms_quote_note_template_edit.installEventFilter(owner)
    owner.pms_quote_note_template_edit.textChanged.connect(owner._update_pms_quote_note_preview)

    owner.pms_quote_note_preview_edit = QPlainTextEdit()
    owner.pms_quote_note_preview_edit.setReadOnly(True)
    owner.pms_quote_note_preview_edit.setFixedHeight(96)
    owner.pms_quote_note_preview_edit.setStyleSheet(
        "font-family: Consolas, monospace; font-size: 12px; background-color: #F8FAFC; color: #0F172A;"
    )

    quote_grid.addWidget(make_field_block(owner.tr("Template Opzione"), owner.pms_quote_note_template_edit), 0, 0)
    quote_grid.addWidget(
        make_field_block(owner.tr("Anteprima Opzione in tempo reale"), owner.pms_quote_note_preview_edit),
        0,
        1,
    )
    quote_grid.setColumnStretch(0, 1)
    quote_grid.setColumnStretch(1, 1)
    opt_card.body_layout.addLayout(quote_grid)

    owner.pms_option_release_note_template_edit = QLineEdit()
    owner.pms_option_release_note_template_edit.setPlaceholderText(DEFAULT_OPTION_RELEASE_NOTE_TEMPLATE)
    owner.pms_option_release_note_template_edit.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
    opt_card.body_layout.addWidget(
        make_field_block(
            owner.tr("Riga automatica Scadenza / Rilascio Opzione PMS"),
            owner.pms_option_release_note_template_edit,
            hint=owner.tr("Segnaposto disponibili: {expiration_date}, {expiration_time}. Lascia vuoto per il testo predefinito."),
        )
    )
    layout.addWidget(opt_card)
    layout.addStretch(1)

    install_settings_wheel_guard(page)
    return page


def build_pms_rooms_page(owner: Any) -> QWidget:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Mappatura Tipologie e Note Alloggi` (`build_pms_rooms_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.

    Returns:
        QWidget: Pagina configurata con tabella mappatura camere e campi note per reparto.
    """
    meta = SETTINGS_SECTION_META.get("pms_rooms")
    page, layout, _status_lbl = _build_pms_sticky_page(
        owner,
        "pms_rooms",
        owner.tr("Mappatura Tipologie Camera e Note Alloggi"),
        meta.subtitle if meta else owner.tr("Associa tipologie PaoloSoft a TeamSystem PMS e configura le note camera."),
    )

    owner.pms_load_room_types_btn = QPushButton(owner.tr("Carica Tipologie dal PMS"))
    owner.pms_load_room_types_btn.setObjectName("settingsSecondaryBtn")
    owner.pms_load_room_types_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
    owner.pms_load_room_types_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if hasattr(owner, "load_live_pms_resource_types"):
        owner.pms_load_room_types_btn.clicked.connect(owner.load_live_pms_resource_types)

    map_card = SettingsSectionCard(
        owner.tr("Mappatura Tipologie Camera PaoloSoft → TeamSystem PMS"),
        accent_color="#1D4ED8",
        subtitle=owner.tr(
            "Collega le tipologie generiche (es. Doppia Matrimoniale, Doppia Uso Singolo, Tripla) alle tipologie reali sul PMS."
        ),
        header_actions=[owner.pms_load_room_types_btn],
    )

    owner.pms_room_mapping_status_lbl = QLabel(
        owner.tr("Elenco tipologie PMS pronto — clicca 'Salva Impostazioni PMS' in alto per confermare le modifiche.")
    )
    owner.pms_room_mapping_status_lbl.setWordWrap(True)
    owner.pms_room_mapping_status_lbl.setObjectName("settingsFieldHint")
    map_card.body_layout.addWidget(owner.pms_room_mapping_status_lbl)

    owner.pms_room_mapping_table = QTableWidget(0, 3)
    owner.pms_room_mapping_table.setHorizontalHeaderLabels([
        owner.tr("Tipologia PaoloSoft (IT)"),
        owner.tr("Nome (EN)"),
        owner.tr("Tipologia Esistente nel PMS"),
    ])
    owner.pms_room_mapping_table.verticalHeader().setVisible(False)
    owner.pms_room_mapping_table.verticalHeader().setDefaultSectionSize(38)
    owner.pms_room_mapping_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    owner.pms_room_mapping_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    owner.pms_room_mapping_table.setAlternatingRowColors(True)
    owner.pms_room_mapping_table.setMinimumHeight(220)
    owner.pms_room_mapping_table.setMaximumHeight(340)
    hdr = owner.pms_room_mapping_table.horizontalHeader()
    hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
    map_card.body_layout.addWidget(owner.pms_room_mapping_table)
    layout.addWidget(map_card)

    notes_card = SettingsSectionCard(
        owner.tr("Note Predefinite per Camera (Scheda Alloggi PMS)"),
        accent_color="#0F766E",
        subtitle=owner.tr("Testi precompilati nei campi operativi per Ricevimento, Governante e Sala."),
    )
    owner.pms_stay_note_template_edit = QLineEdit()
    owner.pms_stay_note_template_edit.setPlaceholderText(owner.tr("es. Matrimoniale / Due letti singoli (opzionale)"))
    owner.pms_cleaning_note_template_edit = QLineEdit()
    owner.pms_cleaning_note_template_edit.setPlaceholderText(owner.tr("es. Cambio biancheria anallergica (opzionale)"))
    owner.pms_meal_note_template_edit = QLineEdit()
    owner.pms_meal_note_template_edit.setPlaceholderText(
        owner.tr("es. Riferimento regime pasti come da prenotazione (opzionale)")
    )

    notes_grid = QGridLayout()
    notes_grid.setHorizontalSpacing(14)
    notes_grid.setVerticalSpacing(10)
    notes_grid.addWidget(make_field_block(owner.tr("Nota Soggiorno predefinita"), owner.pms_stay_note_template_edit), 0, 0)
    notes_grid.addWidget(make_field_block(owner.tr("Nota Pulizia predefinita"), owner.pms_cleaning_note_template_edit), 0, 1)
    notes_grid.addWidget(make_field_block(owner.tr("Nota Pasti predefinita"), owner.pms_meal_note_template_edit), 1, 0, 1, 2)
    notes_grid.setColumnStretch(0, 1)
    notes_grid.setColumnStretch(1, 1)
    notes_card.body_layout.addLayout(notes_grid)

    notes_card.body_layout.addWidget(
        SettingsInfoBanner(
            owner.tr(
                "<b>Visibilità nei reparti TeamSystem Hospitality:</b> "
                "<b>Nota Soggiorno</b> sul planning Ricevimento · "
                "<b>Nota Pulizia</b> nelle liste giornaliere Governante / Piani · "
                "<b>Nota Pasti</b> nei report Sala / Cucina (intolleranze o regimi alimentari)."
            ),
            tone="info",
        )
    )
    layout.addWidget(notes_card)
    layout.addStretch(1)

    install_settings_wheel_guard(page)
    return page


def build_pms_expiration_page(owner: Any) -> QWidget:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Controllo Scadenza Opzioni` (`build_pms_expiration_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.

    Returns:
        QWidget: Pagina configurata con stato pianificazione Server e controllo on-demand.
    """
    meta = SETTINGS_SECTION_META.get("pms_expiration")
    page, layout, _status_lbl = _build_pms_sticky_page(
        owner,
        "pms_expiration",
        owner.tr("Controllo Automatico Scadenza Opzioni PMS"),
        meta.subtitle if meta else owner.tr("Monitoraggio periodico e rilascio sicuro delle opzioni scadute."),
    )

    owner.pms_open_scheduler_btn = QPushButton(owner.tr("Apri Scheduler Server"))
    owner.pms_open_scheduler_btn.setObjectName("settingsSecondaryBtn")
    owner.pms_open_scheduler_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_open_scheduler_btn.clicked.connect(owner._open_options_scheduler_settings)

    sched_card = SettingsSectionCard(
        owner.tr("Automazione e Pianificazione Centralizzata"),
        accent_color="#1D4ED8",
        subtitle=owner.tr("Gestita dal Server con lock distribuito su Firebird 5.0 e cronologia esecuzioni."),
        header_actions=[owner.pms_open_scheduler_btn],
    )
    sched_banner = SettingsInfoBanner(
        owner.tr(
            "Il controllo periodico delle opzioni scadute è gestito centralmente dal microservizio core-api."
        ),
        tone="info",
    )
    owner.pms_option_scheduler_status_lbl = sched_banner.text_lbl
    sched_card.body_layout.addWidget(sched_banner)
    layout.addWidget(sched_card)

    owner.pms_check_expirations_now_btn = QPushButton(owner.tr("Controlla Scadenze Ora"))
    owner.pms_check_expirations_now_btn.setObjectName("settingsBlueBtn")
    owner.pms_check_expirations_now_btn.setIcon(
        tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#FFFFFF", 14)
    )
    owner.pms_check_expirations_now_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_check_expirations_now_btn.clicked.connect(owner.check_pms_option_expirations_now)

    action_card = SettingsSectionCard(
        owner.tr("Verifica Immediata e Opzioni Tracciate"),
        accent_color="#D97706",
        subtitle=owner.tr("Esegue subito un controllo on-demand delle opzioni con data limite superata."),
        header_actions=[owner.pms_check_expirations_now_btn],
    )
    owner.pms_option_expirations_status_lbl = QLabel()
    owner.pms_option_expirations_status_lbl.setWordWrap(True)
    owner.pms_option_expirations_status_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #0F172A;")
    action_card.body_layout.addWidget(owner.pms_option_expirations_status_lbl)

    action_card.body_layout.addWidget(
        SettingsInfoBanner(
            owner.tr(
                "Il sistema interroga lo storico Firebird e il PMS per individuare le opzioni scadute e "
                "rilasciarle su TeamSystem in modo sicuro e tracciato."
            ),
            tone="neutral",
        )
    )
    layout.addWidget(action_card)
    layout.addStretch(1)

    install_settings_wheel_guard(page)
    return page


def build_pms_notifications_page(owner: Any) -> QWidget:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Notifiche Scadenza Opzioni` (`build_pms_notifications_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.

    Returns:
        QWidget: Pagina configurata con attivazione canali e modelli multilingua Email/WhatsApp.
    """
    meta = SETTINGS_SECTION_META.get("pms_notify")
    page, layout, _status_lbl = _build_pms_sticky_page(
        owner,
        "pms_notify",
        owner.tr("Notifiche Scadenza Opzioni"),
        meta.subtitle if meta else owner.tr("Modelli Email e WhatsApp inviati al cliente al rilascio automatico."),
    )

    rules_card = SettingsSectionCard(
        owner.tr("Regole di Invio e Canale Automatico"),
        accent_color="#1D4ED8",
    )
    owner.pms_notify_on_expiration_cb = QCheckBox(
        owner.tr("Invia automaticamente notifica di rilascio al cliente tramite il canale originale (Email o WhatsApp)")
    )
    owner.pms_notify_on_expiration_cb.setChecked(True)
    rules_card.body_layout.addWidget(owner.pms_notify_on_expiration_cb)
    rules_card.body_layout.addWidget(
        SettingsInfoBanner(
            owner.tr(
                "Quando un'opzione scade e viene marcata come 'Cancellata', PaoloSoft invia il messaggio "
                "nella lingua del cliente sullo stesso canale utilizzato per il preventivo."
            ),
            tone="info",
        )
    )
    layout.addWidget(rules_card)

    tpl_card = SettingsSectionCard(
        owner.tr("Modelli Messaggio Multilingua"),
        accent_color="#0284C7",
        subtitle=owner.tr("Clicca un segnaposto per inserirlo nel campo di testo attualmente attivo."),
    )

    chips_card = QFrame()
    chips_card.setObjectName("settingsSubCard")
    chips_box = QHBoxLayout(chips_card)
    chips_box.setContentsMargins(10, 8, 10, 8)
    chips_box.setSpacing(6)

    placeholders = [
        ("{{guest_name}}", owner.tr("Nome Ospite")),
        ("{{quote_ref}}", owner.tr("Rif. Preventivo")),
        ("{{pms_code}}", owner.tr("Codice PMS")),
        ("{{hotel_name}}", owner.tr("Nome Hotel")),
        ("{{check_in}}", owner.tr("Check-In")),
        ("{{check_out}}", owner.tr("Check-Out")),
        ("{{expiration_date}}", owner.tr("Data Scadenza")),
        ("{{expiration_time}}", owner.tr("Ora Scadenza")),
    ]
    for tag, label in placeholders:
        btn = QPushButton(tag)
        btn.setObjectName("settingsChipBtn")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setToolTip(f"{label}: {tag}")
        btn.clicked.connect(lambda _checked=False, t=tag: owner._insert_placeholder_to_active_notify_edit(t))
        chips_box.addWidget(btn)
    chips_box.addStretch(1)
    tpl_card.body_layout.addWidget(chips_card)

    owner.pms_notify_lang_tabs = QTabWidget()
    owner.pms_notify_inputs = {}
    owner._last_focused_notify_edit = None

    supp_langs = _get_supported_languages()
    lang_codes: list[str] = []
    if supp_langs:
        for entry in supp_langs:
            code_raw = entry[0] if isinstance(entry, (tuple, list)) else entry
            c_up = str(code_raw).strip().upper()
            if c_up and c_up not in lang_codes:
                lang_codes.append(c_up)
    for l_code in ("IT", "EN", "DE", "FR"):
        if l_code not in lang_codes:
            lang_codes.append(l_code)

    for l_code in lang_codes:
        tab_page = QWidget()
        tab_page.setObjectName("settingsTransparentBox")
        page_lay = QVBoxLayout(tab_page)
        page_lay.setContentsMargins(12, 12, 12, 12)
        page_lay.setSpacing(10)

        subj_input = QLineEdit()
        subj_input.setPlaceholderText(owner.tr("Oggetto email di rilascio opzione..."))
        subj_input.installEventFilter(owner)

        body_input = QPlainTextEdit()
        body_input.setPlaceholderText(owner.tr("Testo email di rilascio opzione..."))
        body_input.setFixedHeight(92)
        body_input.installEventFilter(owner)

        wa_input = QPlainTextEdit()
        wa_input.setPlaceholderText(owner.tr("Testo messaggio WhatsApp di rilascio opzione..."))
        wa_input.setFixedHeight(72)
        wa_input.installEventFilter(owner)

        page_lay.addWidget(make_field_block(owner.tr("Oggetto Email"), subj_input))
        page_lay.addWidget(make_field_block(owner.tr("Corpo Email"), body_input))
        page_lay.addWidget(make_field_block(owner.tr("Messaggio WhatsApp"), wa_input))

        owner.pms_notify_inputs[l_code] = {
            "email_subject": subj_input,
            "email_body": body_input,
            "whatsapp_text": wa_input,
        }
        owner.pms_notify_lang_tabs.addTab(tab_page, l_code)

    tpl_card.body_layout.addWidget(owner.pms_notify_lang_tabs)
    layout.addWidget(tpl_card)
    layout.addStretch(1)

    install_settings_wheel_guard(page)
    return page


def build_pms_pos_page(owner: Any) -> QWidget:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Catalogo POS e Mappature` (`build_pms_pos_page`).

    Args:
        owner (Any): Istanza host `SettingsPmsMixin`.

    Returns:
        QWidget: Pagina configurata con catalogo POS diviso per reparti e mappatura veicoli check-in 2x2.
    """
    meta = SETTINGS_SECTION_META.get("pms_pos")
    page, layout, _status_lbl = _build_pms_sticky_page(
        owner,
        "pms_pos",
        owner.tr("Catalogo POS e Mappature Check-in Mobile"),
        meta.subtitle if meta else owner.tr("Reparti POS TeamSystem, importazione supplementi e tariffe veicoli."),
    )

    owner.pms_pos_sync_btn = QPushButton(owner.tr("Sincronizza da TeamSystem"))
    owner.pms_pos_sync_btn.setObjectName("settingsSecondaryBtn")
    owner.pms_pos_sync_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
    owner.pms_pos_sync_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_pos_sync_btn.clicked.connect(owner._sync_pms_pos_catalog)

    owner.pms_pos_create_supp_btn = QPushButton(owner.tr("Crea Supplemento da POS"))
    owner.pms_pos_create_supp_btn.setObjectName("settingsGhostBtn")
    owner.pms_pos_create_supp_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#334155", 13))
    owner.pms_pos_create_supp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_pos_create_supp_btn.clicked.connect(owner._create_supplement_from_selected_pos_product)

    cat_card = SettingsSectionCard(
        owner.tr("Catalogo POS TeamSystem PMS"),
        accent_color="#1D4ED8",
        subtitle=owner.tr("Esplora gli articoli POS per reparto e importali rapidamente nel catalogo Supplementi."),
        header_actions=[owner.pms_pos_sync_btn, owner.pms_pos_create_supp_btn],
    )
    owner.pms_pos_sync_status_lbl = QLabel(owner.tr("Catalogo non ancora caricato."))
    owner.pms_pos_sync_status_lbl.setWordWrap(True)
    owner.pms_pos_sync_status_lbl.setObjectName("settingsFieldHint")
    cat_card.body_layout.addWidget(owner.pms_pos_sync_status_lbl)

    owner.pms_pos_dept_tabs = QTabWidget()
    owner.pms_pos_dept_tabs.setMinimumHeight(220)
    owner.pms_pos_dept_lists: list[QListWidget] = []
    cat_card.body_layout.addWidget(owner.pms_pos_dept_tabs)
    layout.addWidget(cat_card)

    owner.pms_pos_save_mapping_btn = QPushButton(owner.tr("Salva Mappatura Veicoli"))
    owner.pms_pos_save_mapping_btn.setObjectName("settingsPrimaryBtn")
    owner.pms_pos_save_mapping_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 13))
    owner.pms_pos_save_mapping_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.pms_pos_save_mapping_btn.clicked.connect(owner._save_checkin_parking_mapping)

    map_card = SettingsSectionCard(
        owner.tr("Mappatura Veicoli Check-in Mobile (Auto → Articolo POS)"),
        accent_color="#0F766E",
        subtitle=owner.tr("Addebito automatico 'n° veicoli × notti di soggiorno' alla tariffa PMS corrente."),
        header_actions=[owner.pms_pos_save_mapping_btn],
    )
    map_grid = QGridLayout()
    map_grid.setHorizontalSpacing(14)
    map_grid.setVerticalSpacing(10)

    owner.pms_checkin_vehicle_combos: dict[str, QComboBox] = {}
    vehicle_defs = (
        ("auto", owner.tr("Auto (1..3 Auto)"), 0, 0),
        ("van", owner.tr("Van (1 Van)"), 0, 1),
        ("bus", owner.tr("Bus (1 Bus)"), 1, 0),
        ("moto", owner.tr("Moto (1 Moto)"), 1, 1),
    )
    for v_key, v_label, r_idx, c_idx in vehicle_defs:
        combo = configure_responsive_combo(QComboBox(), min_chars=14)
        owner.pms_checkin_vehicle_combos[v_key] = combo
        map_grid.addWidget(make_field_block(v_label, combo), r_idx, c_idx)
    map_grid.setColumnStretch(0, 1)
    map_grid.setColumnStretch(1, 1)
    map_card.body_layout.addLayout(map_grid)
    layout.addWidget(map_card)
    layout.addStretch(1)

    install_settings_wheel_guard(page)
    return page
