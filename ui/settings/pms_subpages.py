"""Modulo `ui/settings/pms_subpages.py` dedicato a PMS TeamSystem sottopagine (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Any, Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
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


def create_pms_page_shell(title_html: str, desc_text: str) -> tuple[QScrollArea, QVBoxLayout]:
    """Costruisce e restituisce PMS TeamSystem pagina shell grafica (`create_pms_page_shell`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        title_html (str): Stringa o testo per titolo HTML (`title_html`).
        desc_text (str): Stringa o testo per descrizione testo (`desc_text`).

    Returns:
        tuple[QScrollArea, QVBoxLayout]: Collezione degli elementi estratti o elaborati.
    """
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setSpacing(14)
    layout.setContentsMargins(16, 16, 16, 16)

    header_box = QVBoxLayout()
    header_title = QLabel(title_html)
    header_title.setStyleSheet("font-size: 14px; color: #0f172a;")
    header_desc = QLabel(desc_text)
    header_desc.setWordWrap(True)
    header_desc.setStyleSheet("font-size: 11px; color: #64748b;")
    header_box.addWidget(header_title)
    header_box.addWidget(header_desc)
    layout.addLayout(header_box)

    scroll.setWidget(container)
    return scroll, layout


def create_pms_footer_bar(
    owner: Any,
    *,
    include_test_btn: bool = False,
    on_save: Callable[[], Any],
    on_test: Callable[[], Any] | None = None,
) -> tuple[QWidget, QLabel]:
    """Costruisce e restituisce PMS TeamSystem barra inferiore barra (`create_pms_footer_bar`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        include_test_btn (bool): Flag booleano di controllo per inclusione test pulsante (`include_test_btn`).
        on_save (Callable[[], Any]): Parametro relativo a su salvataggio (`on_save`).
        on_test (Callable[[], Any] | None): Parametro relativo a su test (`on_test`).

    Returns:
        tuple[QWidget, QLabel]: Collezione degli elementi estratti o elaborati.
    """
    bar = QWidget()
    layout = QHBoxLayout(bar)
    layout.setContentsMargins(0, 10, 0, 0)
    layout.setSpacing(10)

    from ui.button_styles import apply_button_style

    save_btn = QPushButton(owner.tr("Salva Impostazioni PMS"))
    save_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
    apply_button_style(save_btn, "#0284c7", padding_v=7, padding_h=16, radius=5)
    save_btn.clicked.connect(on_save)
    layout.addWidget(save_btn)

    if include_test_btn:
        owner.save_pms_btn = save_btn
        owner.test_pms_btn = QPushButton(owner.tr("Verifica Accesso PMS"))
        owner.test_pms_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
        apply_button_style(
            owner.test_pms_btn,
            "#f1f5f9",
            fg="#334155",
            border="#cbd5e1",
            padding_v=7,
            padding_h=16,
            radius=5,
        )
        if on_test is not None:
            owner.test_pms_btn.clicked.connect(on_test)
        layout.addWidget(owner.test_pms_btn)

    status_lbl = QLabel()
    status_lbl.setStyleSheet("font-size: 11px; font-weight: bold;")
    layout.addWidget(status_lbl)
    layout.addStretch()

    if not hasattr(owner, "_pms_status_labels"):
        owner._pms_status_labels = []
    owner._pms_status_labels.append(status_lbl)
    return bar, status_lbl


def build_pms_connection_page(owner: Any) -> QScrollArea:
    """Costruisce e restituisce PMS TeamSystem connessione pagina (`build_pms_connection_page`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Connessione & Accesso TeamSystem PMS</b>"),
        owner.tr(
            "Configura le credenziali di accesso al PMS TeamSystem Hospitality Cloud e le opzioni di automazione browser."
        ),
    )

    pms_group = QGroupBox(owner.tr("Credenziali & Endpoint TeamSystem ID"))
    pms_group.setStyleSheet("font-weight: bold;")
    pms_layout = QFormLayout(pms_group)
    pms_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

    owner.pms_provider_combo = QComboBox()
    owner.pms_provider_combo.addItem(
        "TeamSystem Hospitality (hospitality-pms.teamsystem.cloud)",
        "teamsystem",
    )
    pms_layout.addRow(owner.tr("Provider PMS:"), owner.pms_provider_combo)

    owner.pms_url_input = QLineEdit()
    owner.pms_url_input.setPlaceholderText(DEFAULT_TEAMSYSTEM_PMS_URL)
    pms_layout.addRow(owner.tr("URL Login PMS:"), owner.pms_url_input)

    owner.pms_username_input = QLineEdit()
    owner.pms_username_input.setPlaceholderText(
        owner.tr("Email TeamSystem ID (es. nome@hotel.it)")
    )
    pms_layout.addRow(owner.tr("Email TeamSystem ID:"), owner.pms_username_input)

    owner.pms_password_input = QLineEdit()
    owner.pms_password_input.setEchoMode(QLineEdit.EchoMode.Password)
    pwd_layout = QHBoxLayout()
    pwd_layout.addWidget(owner.pms_password_input)
    owner.pms_show_pwd_btn = QPushButton(owner.tr("Mostra"))
    owner.pms_show_pwd_btn.setCheckable(True)
    owner.pms_show_pwd_btn.toggled.connect(
        lambda checked: owner.pms_password_input.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
    )
    pwd_layout.addWidget(owner.pms_show_pwd_btn)
    pms_layout.addRow(owner.tr("Password TeamSystem ID:"), pwd_layout)

    owner.pms_headless_cb = QCheckBox(
        owner.tr("Esegui automazione browser in background (Headless)")
    )
    owner.pms_headless_cb.setChecked(True)
    pms_layout.addRow("", owner.pms_headless_cb)
    layout.addWidget(pms_group)

    owner.pms_headers_editor = BrowserHeadersEditorWidget("TeamSystem PMS", parent=scroll)
    layout.addWidget(owner.pms_headers_editor)

    verify_group = QGroupBox(owner.tr("Verifica & Stato Connessione"))
    verify_group.setStyleSheet("font-weight: bold;")
    verify_vbox = QVBoxLayout(verify_group)
    verify_vbox.setSpacing(10)

    verify_info = QLabel(
        owner.tr(
            "Clicca su 'Verifica Accesso PMS' per validare le credenziali inserite effettuando una connessione di prova in sicurezza (senza alterare prenotazioni o contabilità)."
        )
    )
    verify_info.setWordWrap(True)
    verify_info.setStyleSheet("font-size: 11px; font-weight: normal; color: #475569;")
    verify_vbox.addWidget(verify_info)

    footer_bar, owner.pms_status_lbl = owner._create_pms_footer_bar(include_test_btn=True)
    verify_vbox.addWidget(footer_bar)
    layout.addWidget(verify_group)
    layout.addStretch()
    return scroll


def _build_note_chips_bar(owner: Any) -> QScrollArea:
    """Costruisce e restituisce nota chip barra (`_build_note_chips_bar`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
    """
    chips_scroll = QScrollArea()
    chips_scroll.setWidgetResizable(True)
    chips_scroll.setFixedHeight(54)
    chips_scroll.setStyleSheet(
        "QScrollArea { border: 1px solid #e2e8f0; background: #f8fafc; border-radius: 4px; }"
    )
    chips_widget = QWidget()
    chips_layout = QHBoxLayout(chips_widget)
    chips_layout.setContentsMargins(6, 4, 6, 4)
    chips_layout.setSpacing(6)

    from ui.button_styles import apply_button_style

    for tag, title in _PMS_NOTE_PLACEHOLDERS:
        btn = QPushButton(f"+ {title}")
        btn.setToolTip(f"{tag}")
        apply_button_style(
            btn,
            "#ffffff",
            fg="#0284c7",
            hover_bg="#e0f2fe",
            pressed_bg="#bae6fd",
            border="#bae6fd",
            padding_v=4,
            padding_h=8,
            radius=4,
            font_weight="normal",
            font_size=11,
        )
        btn.clicked.connect(lambda _checked, t=tag: owner._insert_placeholder_to_pms_note(t))
        chips_layout.addWidget(btn)

    chips_layout.addStretch()
    chips_scroll.setWidget(chips_widget)
    return chips_scroll


def build_pms_notes_page(owner: Any, pms_port: Any) -> QScrollArea:
    """Costruisce e restituisce PMS TeamSystem note pagina (`build_pms_notes_page`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        pms_port (Any): Parametro relativo a PMS TeamSystem porta (`pms_port`).

    Returns:
        QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Personalizzazione 'Nota Prenotazione' nel PMS</b>"),
        owner.tr(
            "Personalizza il template di testo iniettato nel campo 'Note Prenotazione' di TeamSystem durante l'inserimento o la conferma."
        ),
    )

    note_group = QGroupBox(owner.tr("Configurazione Modello Note"))
    note_group.setStyleSheet("font-weight: bold;")
    note_vbox = QVBoxLayout(note_group)
    note_vbox.setSpacing(10)

    preset_row = QHBoxLayout()
    preset_lbl = QLabel(owner.tr("Modello predefinito / Preset:"))
    preset_lbl.setStyleSheet("font-weight: normal; color: #334155;")
    owner.pms_note_preset_combo = QComboBox()
    owner.pms_note_preset_combo.addItem(
        owner.tr("Sintetico 2 righe (Predefinito - Codice, Note, Pagamento)"),
        pms_port.preset_clean_2_lines,
    )
    owner.pms_note_preset_combo.addItem(
        owner.tr("Completo con Operatore & Lingua (3 righe)"),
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
    preset_row.addWidget(preset_lbl)
    preset_row.addWidget(owner.pms_note_preset_combo, 1)

    from ui.button_styles import apply_button_style

    owner.pms_reset_template_btn = QPushButton(owner.tr("Ripristina 2 Righe"))
    apply_button_style(
        owner.pms_reset_template_btn,
        "#f8fafc",
        fg="#475569",
        border="#cbd5e1",
        padding_v=4,
        padding_h=10,
        radius=4,
        font_weight="normal",
    )
    owner.pms_reset_template_btn.clicked.connect(owner._reset_pms_note_template)
    preset_row.addWidget(owner.pms_reset_template_btn)
    note_vbox.addLayout(preset_row)

    chips_lbl = QLabel(owner.tr("Segnaposto disponibili (clicca per inserire nel template):"))
    chips_lbl.setStyleSheet("font-size: 11px; font-weight: normal; color: #64748b;")
    note_vbox.addWidget(chips_lbl)

    owner._last_focused_pms_note_edit = None
    owner._pms_preview_gateway_name = "Teya"
    note_vbox.addWidget(_build_note_chips_bar(owner))

    # Confirmation template + live preview
    editor_layout = QHBoxLayout()
    editor_box = QVBoxLayout()
    editor_lbl = QLabel(owner.tr("Template Nota Prenotazione — Conferma:"))
    editor_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #334155;")
    editor_box.addWidget(editor_lbl)
    owner.pms_note_template_edit = QPlainTextEdit()
    owner.pms_note_template_edit.setPlaceholderText(pms_port.preset_clean_2_lines)
    owner.pms_note_template_edit.setFixedHeight(120)
    owner.pms_note_template_edit.setStyleSheet("font-family: monospace; font-size: 12px; font-weight: normal;")
    owner.pms_note_template_edit.installEventFilter(owner)
    owner.pms_note_template_edit.textChanged.connect(owner._on_pms_note_template_changed)
    editor_box.addWidget(owner.pms_note_template_edit)
    editor_layout.addLayout(editor_box, 1)

    preview_box = QVBoxLayout()
    preview_lbl = QLabel(owner.tr("Anteprima Conferma in tempo reale:"))
    preview_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #0284c7;")
    preview_box.addWidget(preview_lbl)
    owner.pms_note_preview_edit = QPlainTextEdit()
    owner.pms_note_preview_edit.setReadOnly(True)
    owner.pms_note_preview_edit.setFixedHeight(120)
    owner.pms_note_preview_edit.setStyleSheet(
        "font-family: monospace; font-size: 12px; background-color: #f8fafc; color: #0f172a; "
        "border: 1px solid #cbd5e1; border-radius: 4px; font-weight: normal;"
    )
    preview_box.addWidget(owner.pms_note_preview_edit)
    editor_layout.addLayout(preview_box, 1)
    note_vbox.addLayout(editor_layout)

    # Quote / option template + live preview
    quote_header_row = QHBoxLayout()
    quote_section_lbl = QLabel(owner.tr("Template Nota Prenotazione — Preventivo (Opzione PMS):"))
    quote_section_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #334155;")
    quote_header_row.addWidget(quote_section_lbl)
    quote_header_row.addStretch()

    owner.pms_reset_quote_template_btn = QPushButton(owner.tr("Ripristina Predefinito Opzione"))
    apply_button_style(
        owner.pms_reset_quote_template_btn,
        "#f8fafc",
        fg="#475569",
        border="#cbd5e1",
        padding_v=3,
        padding_h=8,
        radius=4,
        font_weight="normal",
        font_size=11,
    )
    owner.pms_reset_quote_template_btn.clicked.connect(owner._reset_pms_quote_note_template)
    quote_header_row.addWidget(owner.pms_reset_quote_template_btn)
    note_vbox.addLayout(quote_header_row)

    quote_editor_layout = QHBoxLayout()
    quote_editor_box = QVBoxLayout()
    owner.pms_quote_note_template_edit = QPlainTextEdit()
    owner.pms_quote_note_template_edit.setPlaceholderText(pms_port.preset_quote_clean)
    owner.pms_quote_note_template_edit.setFixedHeight(90)
    owner.pms_quote_note_template_edit.setStyleSheet(
        "font-family: monospace; font-size: 12px; font-weight: normal;"
    )
    owner.pms_quote_note_template_edit.installEventFilter(owner)
    owner.pms_quote_note_template_edit.textChanged.connect(owner._update_pms_quote_note_preview)
    quote_editor_box.addWidget(owner.pms_quote_note_template_edit)
    quote_editor_layout.addLayout(quote_editor_box, 1)

    quote_preview_box = QVBoxLayout()
    quote_preview_lbl = QLabel(owner.tr("Anteprima Preventivo (Opzione):"))
    quote_preview_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #0284c7;")
    quote_preview_box.addWidget(quote_preview_lbl)
    owner.pms_quote_note_preview_edit = QPlainTextEdit()
    owner.pms_quote_note_preview_edit.setReadOnly(True)
    owner.pms_quote_note_preview_edit.setFixedHeight(90)
    owner.pms_quote_note_preview_edit.setStyleSheet(
        "font-family: monospace; font-size: 12px; background-color: #f8fafc; color: #0f172a; "
        "border: 1px solid #cbd5e1; border-radius: 4px; font-weight: normal;"
    )
    quote_preview_box.addWidget(owner.pms_quote_note_preview_edit)
    quote_editor_layout.addLayout(quote_preview_box, 1)

    note_vbox.addLayout(quote_editor_layout)

    rel_lbl = QLabel(
        owner.tr(
            "Riga automatica Scadenza/Rilascio Opzione PMS "
            "(segnaposto: {expiration_date}, {expiration_time}; lascia vuoto per il testo predefinito):"
        )
    )
    rel_lbl.setWordWrap(True)
    rel_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #334155;")
    note_vbox.addWidget(rel_lbl)

    owner.pms_option_release_note_template_edit = QLineEdit()
    owner.pms_option_release_note_template_edit.setPlaceholderText(DEFAULT_OPTION_RELEASE_NOTE_TEMPLATE)
    owner.pms_option_release_note_template_edit.setStyleSheet("font-family: monospace; font-size: 12px; font-weight: normal;")
    note_vbox.addWidget(owner.pms_option_release_note_template_edit)

    layout.addWidget(note_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_pos_page(owner: Any) -> QScrollArea:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Catalogo POS & Mappature` (`build_pms_pos_page`).

    Args:
        owner (Any): Istanza host `SettingsTab` / `SettingsPmsMixin`.

    Returns:
        QScrollArea: Pannello scrollabile con catalogo POS diviso per reparti e mappatura veicoli check-in.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Catalogo POS TeamSystem & Mappature Check-in Mobile</b>"),
        owner.tr(
            "Visualizza i reparti e gli articoli POS predefiniti di TeamSystem ('Conti -> +Addebito -> Da POS'), "
            "importali come Supplementi multilingua e collega i veicoli del Check-in Mobile (Auto/Van/Bus/Moto)."
        ),
    )

    from ui.button_styles import apply_button_style

    cat_group = QGroupBox(owner.tr("Catalogo POS TeamSystem PMS"))
    cat_group.setStyleSheet("font-weight: bold;")
    cat_vbox = QVBoxLayout(cat_group)
    cat_vbox.setSpacing(8)

    bar_row = QHBoxLayout()
    owner.pms_pos_sync_status_lbl = QLabel(owner.tr("Catalogo non ancora caricato."))
    owner.pms_pos_sync_status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    bar_row.addWidget(owner.pms_pos_sync_status_lbl, 1)

    owner.pms_pos_sync_btn = QPushButton(owner.tr("↻ Sincronizza da TeamSystem"))
    apply_button_style(
        owner.pms_pos_sync_btn,
        "#EDE9FE",
        fg="#5B21B6",
        hover_bg="#DDD6FE",
        pressed_bg="#C4B5FD",
        border="#C4B5FD",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_sync_btn.clicked.connect(owner._sync_pms_pos_catalog)
    bar_row.addWidget(owner.pms_pos_sync_btn)

    owner.pms_pos_create_supp_btn = QPushButton(owner.tr("📥 Crea Supplemento da Articolo POS"))
    apply_button_style(
        owner.pms_pos_create_supp_btn,
        "#E0F2FE",
        fg="#0369A1",
        hover_bg="#BAE6FD",
        pressed_bg="#7DD3FC",
        border="#7DD3FC",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_create_supp_btn.clicked.connect(owner._create_supplement_from_selected_pos_product)
    bar_row.addWidget(owner.pms_pos_create_supp_btn)
    cat_vbox.addLayout(bar_row)

    owner.pms_pos_dept_tabs = QTabWidget()
    owner.pms_pos_dept_tabs.setMinimumHeight(210)
    owner.pms_pos_dept_lists: list[QListWidget] = []
    cat_vbox.addWidget(owner.pms_pos_dept_tabs)
    layout.addWidget(cat_group)

    map_group = QGroupBox(owner.tr("Mappatura Veicoli Check-in Mobile (Auto -> Articolo POS PMS)"))
    map_group.setStyleSheet("font-weight: bold;")
    map_vbox = QVBoxLayout(map_group)
    map_vbox.setSpacing(8)

    map_hint = QLabel(
        owner.tr(
            "Quando il modulo Check-in Mobile o Desktop registra 1 o più veicoli (es. '1 Auto'), PaoloSoft "
            "addebita automaticamente 'n° veicoli × notti di soggiorno' alla tariffa corrente sul PMS dell'articolo scelto qui."
        )
    )
    map_hint.setWordWrap(True)
    map_hint.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    map_vbox.addWidget(map_hint)

    map_form = QFormLayout()
    map_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    owner.pms_checkin_vehicle_combos: dict[str, QComboBox] = {}
    for v_key, v_label in (
        ("auto", owner.tr("Auto (1..3 Auto):")),
        ("van", owner.tr("Van (1 Van):")),
        ("bus", owner.tr("Bus (1 Bus):")),
        ("moto", owner.tr("Moto (1 Moto):")),
    ):
        combo = QComboBox()
        combo.setMinimumWidth(340)
        owner.pms_checkin_vehicle_combos[v_key] = combo
        map_form.addRow(v_label, combo)
    map_vbox.addLayout(map_form)

    map_btn_row = QHBoxLayout()
    map_btn_row.addStretch()
    owner.pms_pos_save_mapping_btn = QPushButton(owner.tr("💾 Salva Mappatura Veicoli"))
    apply_button_style(
        owner.pms_pos_save_mapping_btn,
        "#DCFCE7",
        fg="#166534",
        hover_bg="#BBF7D0",
        pressed_bg="#86EFAC",
        border="#86EFAC",
        padding_v=5,
        padding_h=12,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_save_mapping_btn.clicked.connect(owner._save_checkin_parking_mapping)
    map_btn_row.addWidget(owner.pms_pos_save_mapping_btn)
    map_vbox.addLayout(map_btn_row)
    layout.addWidget(map_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_rooms_page(owner: Any) -> QScrollArea:
    """Costruisce e restituisce PMS TeamSystem camere pagina (`build_pms_rooms_page`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Include sia la tabella di mappatura `Tipologie Camera PaoloSoft -> Tipologie PMS` (per mappare tipologie
    generiche come Doppia Matrimoniale, Doppia Uso Singolo, Tripla a tipologie esistenti su TeamSystem) sia
    i template predefiniti delle note alloggi.

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
    """
    from ui.button_styles import apply_button_style

    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Mappatura Tipologie Camera & Template Note Alloggi PMS</b>"),
        owner.tr(
            "Associa le tipologie camera di PaoloSoft alle tipologie esistenti su TeamSystem PMS e definisci i testi predefiniti per la scheda Alloggi."
        ),
    )

    mapping_group = QGroupBox(owner.tr("Mappatura Tipologie Camera PaoloSoft → TeamSystem PMS"))
    mapping_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
    map_vbox = QVBoxLayout(mapping_group)
    map_vbox.setContentsMargins(12, 10, 12, 10)
    map_vbox.setSpacing(8)

    map_desc = QLabel(
        owner.tr(
            "Se in PaoloSoft usi tipologie generiche (es. 'Doppia Matrimoniale', 'Doppia Uso Singolo', 'Tripla') "
            "che non esistono con lo stesso nome sul PMS, seleziona qui la tipologia camera reale di TeamSystem "
            "in cui verranno inserite (anche in area di lavoro per gruppi e prenotazioni multiple)."
        )
    )
    map_desc.setWordWrap(True)
    map_desc.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    map_vbox.addWidget(map_desc)

    map_top_row = QHBoxLayout()
    owner.pms_load_room_types_btn = QPushButton(owner.tr("🔄 Carica Tipologie dal PMS (Layer 1)"))
    apply_button_style(
        owner.pms_load_room_types_btn,
        "#f0f9ff",
        fg="#0369a1",
        hover_bg="#e0f2fe",
        pressed_bg="#bae6fd",
        border="#7dd3fc",
        padding_v=5,
        padding_h=12,
        radius=5,
        font_weight="bold",
        font_size=11,
    )
    if hasattr(owner, "load_live_pms_resource_types"):
        owner.pms_load_room_types_btn.clicked.connect(owner.load_live_pms_resource_types)
    map_top_row.addWidget(owner.pms_load_room_types_btn)

    owner.pms_room_mapping_status_lbl = QLabel(
        owner.tr("Elenco tipologie PMS pronto (usa 'Salva Impostazioni PMS' per confermare le modifiche).")
    )
    owner.pms_room_mapping_status_lbl.setWordWrap(True)
    owner.pms_room_mapping_status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #64748b;")
    map_top_row.addWidget(owner.pms_room_mapping_status_lbl, 1)
    map_vbox.addLayout(map_top_row)

    owner.pms_room_mapping_table = QTableWidget(0, 3)
    owner.pms_room_mapping_table.setHorizontalHeaderLabels(
        [
            owner.tr("Tipologia PaoloSoft (IT)"),
            owner.tr("Nome (EN)"),
            owner.tr("Tipologia Esistente nel PMS"),
        ]
    )
    owner.pms_room_mapping_table.verticalHeader().setVisible(False)
    owner.pms_room_mapping_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    owner.pms_room_mapping_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    owner.pms_room_mapping_table.setAlternatingRowColors(True)
    owner.pms_room_mapping_table.setMinimumHeight(210)
    owner.pms_room_mapping_table.setMaximumHeight(320)
    hdr = owner.pms_room_mapping_table.horizontalHeader()
    hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
    hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
    map_vbox.addWidget(owner.pms_room_mapping_table)
    layout.addWidget(mapping_group)

    room_notes_group = QGroupBox(owner.tr("Campi Note per Camera (Scheda Alloggi PMS)"))
    room_notes_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
    rn_layout = QFormLayout(room_notes_group)
    rn_layout.setContentsMargins(12, 12, 12, 12)
    rn_layout.setSpacing(10)

    owner.pms_stay_note_template_edit = QLineEdit()
    owner.pms_stay_note_template_edit.setPlaceholderText(
        owner.tr("es. Matrimoniale / Due letti singoli (opzionale)")
    )
    owner.pms_cleaning_note_template_edit = QLineEdit()
    owner.pms_cleaning_note_template_edit.setPlaceholderText(
        owner.tr("es. Cambio biancheria anallergica (opzionale)")
    )
    owner.pms_meal_note_template_edit = QLineEdit()
    owner.pms_meal_note_template_edit.setPlaceholderText(
        owner.tr("es. Riferimento regime pasti come da prenotazione (opzionale)")
    )
    for _tpl_ed in (
        owner.pms_stay_note_template_edit,
        owner.pms_cleaning_note_template_edit,
        owner.pms_meal_note_template_edit,
    ):
        _tpl_ed.setMinimumHeight(28)

    rn_layout.addRow(owner.tr("Nota Soggiorno predefinita:"), owner.pms_stay_note_template_edit)
    rn_layout.addRow(owner.tr("Nota pulizia predefinita:"), owner.pms_cleaning_note_template_edit)
    rn_layout.addRow(owner.tr("Nota pasti predefinita:"), owner.pms_meal_note_template_edit)
    layout.addWidget(room_notes_group)

    info_group = QGroupBox(owner.tr("Informazioni di Reparto"))
    info_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; color: #475569; }")
    info_layout = QVBoxLayout(info_group)
    info_lbl = QLabel(
        owner.tr(
            "💡 In TeamSystem Hospitality questi tre campi vengono visualizzati separatamente nelle viste operative:\n"
            "• <b>Nota Soggiorno</b>: visibile sul planning e nelle schede del Ricevimento;\n"
            "• <b>Nota Pulizia</b>: compare nelle liste giornaliere del reparto Piani / Housekeeping;\n"
            "• <b>Nota Pasti</b>: compare nei report per la Sala / Cucina per segnalare intolleranze o regimi alimentari."
        )
    )
    info_lbl.setWordWrap(True)
    info_lbl.setStyleSheet("font-size: 11px; color: #475569; line-height: 1.4;")
    info_layout.addWidget(info_lbl)
    layout.addWidget(info_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_pos_page(owner: Any) -> QScrollArea:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Catalogo POS & Mappature` (`build_pms_pos_page`).

    Args:
        owner (Any): Istanza host `SettingsTab` / `SettingsPmsMixin`.

    Returns:
        QScrollArea: Pannello scrollabile con catalogo POS diviso per reparti e mappatura veicoli check-in.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Catalogo POS TeamSystem & Mappature Check-in Mobile</b>"),
        owner.tr(
            "Visualizza i reparti e gli articoli POS predefiniti di TeamSystem ('Conti -> +Addebito -> Da POS'), "
            "importali come Supplementi multilingua e collega i veicoli del Check-in Mobile (Auto/Van/Bus/Moto)."
        ),
    )

    from ui.button_styles import apply_button_style

    cat_group = QGroupBox(owner.tr("Catalogo POS TeamSystem PMS"))
    cat_group.setStyleSheet("font-weight: bold;")
    cat_vbox = QVBoxLayout(cat_group)
    cat_vbox.setSpacing(8)

    bar_row = QHBoxLayout()
    owner.pms_pos_sync_status_lbl = QLabel(owner.tr("Catalogo non ancora caricato."))
    owner.pms_pos_sync_status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    bar_row.addWidget(owner.pms_pos_sync_status_lbl, 1)

    owner.pms_pos_sync_btn = QPushButton(owner.tr("↻ Sincronizza da TeamSystem"))
    apply_button_style(
        owner.pms_pos_sync_btn,
        "#EDE9FE",
        fg="#5B21B6",
        hover_bg="#DDD6FE",
        pressed_bg="#C4B5FD",
        border="#C4B5FD",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_sync_btn.clicked.connect(owner._sync_pms_pos_catalog)
    bar_row.addWidget(owner.pms_pos_sync_btn)

    owner.pms_pos_create_supp_btn = QPushButton(owner.tr("📥 Crea Supplemento da Articolo POS"))
    apply_button_style(
        owner.pms_pos_create_supp_btn,
        "#E0F2FE",
        fg="#0369A1",
        hover_bg="#BAE6FD",
        pressed_bg="#7DD3FC",
        border="#7DD3FC",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_create_supp_btn.clicked.connect(owner._create_supplement_from_selected_pos_product)
    bar_row.addWidget(owner.pms_pos_create_supp_btn)
    cat_vbox.addLayout(bar_row)

    owner.pms_pos_dept_tabs = QTabWidget()
    owner.pms_pos_dept_tabs.setMinimumHeight(210)
    owner.pms_pos_dept_lists: list[QListWidget] = []
    cat_vbox.addWidget(owner.pms_pos_dept_tabs)
    layout.addWidget(cat_group)

    map_group = QGroupBox(owner.tr("Mappatura Veicoli Check-in Mobile (Auto -> Articolo POS PMS)"))
    map_group.setStyleSheet("font-weight: bold;")
    map_vbox = QVBoxLayout(map_group)
    map_vbox.setSpacing(8)

    map_hint = QLabel(
        owner.tr(
            "Quando il modulo Check-in Mobile o Desktop registra 1 o più veicoli (es. '1 Auto'), PaoloSoft "
            "addebita automaticamente 'n° veicoli × notti di soggiorno' alla tariffa corrente sul PMS dell'articolo scelto qui."
        )
    )
    map_hint.setWordWrap(True)
    map_hint.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    map_vbox.addWidget(map_hint)

    map_form = QFormLayout()
    map_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    owner.pms_checkin_vehicle_combos: dict[str, QComboBox] = {}
    for v_key, v_label in (
        ("auto", owner.tr("Auto (1..3 Auto):")),
        ("van", owner.tr("Van (1 Van):")),
        ("bus", owner.tr("Bus (1 Bus):")),
        ("moto", owner.tr("Moto (1 Moto):")),
    ):
        combo = QComboBox()
        combo.setMinimumWidth(340)
        owner.pms_checkin_vehicle_combos[v_key] = combo
        map_form.addRow(v_label, combo)
    map_vbox.addLayout(map_form)

    map_btn_row = QHBoxLayout()
    map_btn_row.addStretch()
    owner.pms_pos_save_mapping_btn = QPushButton(owner.tr("💾 Salva Mappatura Veicoli"))
    apply_button_style(
        owner.pms_pos_save_mapping_btn,
        "#DCFCE7",
        fg="#166534",
        hover_bg="#BBF7D0",
        pressed_bg="#86EFAC",
        border="#86EFAC",
        padding_v=5,
        padding_h=12,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_save_mapping_btn.clicked.connect(owner._save_checkin_parking_mapping)
    map_btn_row.addWidget(owner.pms_pos_save_mapping_btn)
    map_vbox.addLayout(map_btn_row)
    layout.addWidget(map_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_expiration_page(owner: Any) -> QScrollArea:
    """Costruisce e restituisce PMS TeamSystem scadenza pagina (`build_pms_expiration_page`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Controllo Automatico Scadenza Opzioni PMS</b>"),
        owner.tr(
            "Configura il monitoraggio periodico in background delle prenotazioni 'Opzionate' e il loro passaggio automatico a 'Cancellata' allo scadere della data limite."
        ),
    )

    opt_exp_group = QGroupBox(owner.tr("Automazione & Pianificazione Centralizzata"))
    opt_exp_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
    opt_exp_layout = QVBoxLayout(opt_exp_group)
    opt_exp_layout.setContentsMargins(12, 12, 12, 12)
    opt_exp_layout.setSpacing(8)

    owner.pms_option_scheduler_status_lbl = QLabel(
        owner.tr(
            "Il controllo periodico delle opzioni scadute è gestito centralmente dal microservizio core-api "
            "(con lock distribuito su Firebird e cronologia esecuzioni)."
        )
    )
    owner.pms_option_scheduler_status_lbl.setWordWrap(True)
    owner.pms_option_scheduler_status_lbl.setStyleSheet("font-size: 11px; color: #334155;")
    opt_exp_layout.addWidget(owner.pms_option_scheduler_status_lbl)

    from ui.button_styles import apply_button_style

    sched_btn_row = QHBoxLayout()
    owner.pms_open_scheduler_btn = QPushButton(
        owner.tr("⚙️ Configura in Automazioni & Pianificazione...")
    )
    apply_button_style(
        owner.pms_open_scheduler_btn,
        "#f8fafc",
        fg="#0369a1",
        hover_bg="#e0f2fe",
        pressed_bg="#bae6fd",
        border="#bae6fd",
        padding_v=6,
        padding_h=14,
        radius=4,
    )
    owner.pms_open_scheduler_btn.clicked.connect(owner._open_options_scheduler_settings)
    sched_btn_row.addWidget(owner.pms_open_scheduler_btn)
    sched_btn_row.addStretch()
    opt_exp_layout.addLayout(sched_btn_row)
    layout.addWidget(opt_exp_group)

    action_group = QGroupBox(owner.tr("Verifica Immediata & Opzioni Tracciate"))
    action_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
    action_vbox = QVBoxLayout(action_group)
    action_vbox.setSpacing(10)

    trigger_row = QHBoxLayout()
    owner.pms_check_expirations_now_btn = QPushButton(owner.tr("Controlla Scadenze Ora"))
    owner.pms_check_expirations_now_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
    apply_button_style(
        owner.pms_check_expirations_now_btn,
        "#f8fafc",
        fg="#0369a1",
        hover_bg="#e0f2fe",
        pressed_bg="#bae6fd",
        border="#bae6fd",
        padding_v=6,
        padding_h=14,
        radius=4,
    )
    owner.pms_check_expirations_now_btn.clicked.connect(owner.check_pms_option_expirations_now)
    trigger_row.addWidget(owner.pms_check_expirations_now_btn)

    owner.pms_option_expirations_status_lbl = QLabel()
    owner.pms_option_expirations_status_lbl.setStyleSheet(
        "font-size: 11px; font-weight: bold; color: #0f172a;"
    )
    trigger_row.addWidget(owner.pms_option_expirations_status_lbl)
    trigger_row.addStretch()
    action_vbox.addLayout(trigger_row)

    desc_lbl = QLabel(
        owner.tr(
            "Il sistema interroga lo storico locale e il PMS per identificare tutte le opzioni con data limite superata. Se presenti opzioni scadute, verranno cancellate sul PMS in modo sicuro e tracciato."
        )
    )
    desc_lbl.setWordWrap(True)
    desc_lbl.setStyleSheet("font-size: 11px; color: #475569;")
    action_vbox.addWidget(desc_lbl)
    layout.addWidget(action_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_pos_page(owner: Any) -> QScrollArea:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Catalogo POS & Mappature` (`build_pms_pos_page`).

    Args:
        owner (Any): Istanza host `SettingsTab` / `SettingsPmsMixin`.

    Returns:
        QScrollArea: Pannello scrollabile con catalogo POS diviso per reparti e mappatura veicoli check-in.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Catalogo POS TeamSystem & Mappature Check-in Mobile</b>"),
        owner.tr(
            "Visualizza i reparti e gli articoli POS predefiniti di TeamSystem ('Conti -> +Addebito -> Da POS'), "
            "importali come Supplementi multilingua e collega i veicoli del Check-in Mobile (Auto/Van/Bus/Moto)."
        ),
    )

    from ui.button_styles import apply_button_style

    cat_group = QGroupBox(owner.tr("Catalogo POS TeamSystem PMS"))
    cat_group.setStyleSheet("font-weight: bold;")
    cat_vbox = QVBoxLayout(cat_group)
    cat_vbox.setSpacing(8)

    bar_row = QHBoxLayout()
    owner.pms_pos_sync_status_lbl = QLabel(owner.tr("Catalogo non ancora caricato."))
    owner.pms_pos_sync_status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    bar_row.addWidget(owner.pms_pos_sync_status_lbl, 1)

    owner.pms_pos_sync_btn = QPushButton(owner.tr("↻ Sincronizza da TeamSystem"))
    apply_button_style(
        owner.pms_pos_sync_btn,
        "#EDE9FE",
        fg="#5B21B6",
        hover_bg="#DDD6FE",
        pressed_bg="#C4B5FD",
        border="#C4B5FD",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_sync_btn.clicked.connect(owner._sync_pms_pos_catalog)
    bar_row.addWidget(owner.pms_pos_sync_btn)

    owner.pms_pos_create_supp_btn = QPushButton(owner.tr("📥 Crea Supplemento da Articolo POS"))
    apply_button_style(
        owner.pms_pos_create_supp_btn,
        "#E0F2FE",
        fg="#0369A1",
        hover_bg="#BAE6FD",
        pressed_bg="#7DD3FC",
        border="#7DD3FC",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_create_supp_btn.clicked.connect(owner._create_supplement_from_selected_pos_product)
    bar_row.addWidget(owner.pms_pos_create_supp_btn)
    cat_vbox.addLayout(bar_row)

    owner.pms_pos_dept_tabs = QTabWidget()
    owner.pms_pos_dept_tabs.setMinimumHeight(210)
    owner.pms_pos_dept_lists: list[QListWidget] = []
    cat_vbox.addWidget(owner.pms_pos_dept_tabs)
    layout.addWidget(cat_group)

    map_group = QGroupBox(owner.tr("Mappatura Veicoli Check-in Mobile (Auto -> Articolo POS PMS)"))
    map_group.setStyleSheet("font-weight: bold;")
    map_vbox = QVBoxLayout(map_group)
    map_vbox.setSpacing(8)

    map_hint = QLabel(
        owner.tr(
            "Quando il modulo Check-in Mobile o Desktop registra 1 o più veicoli (es. '1 Auto'), PaoloSoft "
            "addebita automaticamente 'n° veicoli × notti di soggiorno' alla tariffa corrente sul PMS dell'articolo scelto qui."
        )
    )
    map_hint.setWordWrap(True)
    map_hint.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    map_vbox.addWidget(map_hint)

    map_form = QFormLayout()
    map_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    owner.pms_checkin_vehicle_combos: dict[str, QComboBox] = {}
    for v_key, v_label in (
        ("auto", owner.tr("Auto (1..3 Auto):")),
        ("van", owner.tr("Van (1 Van):")),
        ("bus", owner.tr("Bus (1 Bus):")),
        ("moto", owner.tr("Moto (1 Moto):")),
    ):
        combo = QComboBox()
        combo.setMinimumWidth(340)
        owner.pms_checkin_vehicle_combos[v_key] = combo
        map_form.addRow(v_label, combo)
    map_vbox.addLayout(map_form)

    map_btn_row = QHBoxLayout()
    map_btn_row.addStretch()
    owner.pms_pos_save_mapping_btn = QPushButton(owner.tr("💾 Salva Mappatura Veicoli"))
    apply_button_style(
        owner.pms_pos_save_mapping_btn,
        "#DCFCE7",
        fg="#166534",
        hover_bg="#BBF7D0",
        pressed_bg="#86EFAC",
        border="#86EFAC",
        padding_v=5,
        padding_h=12,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_save_mapping_btn.clicked.connect(owner._save_checkin_parking_mapping)
    map_btn_row.addWidget(owner.pms_pos_save_mapping_btn)
    map_vbox.addLayout(map_btn_row)
    layout.addWidget(map_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_notifications_page(owner: Any) -> QScrollArea:
    """Costruisce e restituisce PMS TeamSystem notifiche pagina (`build_pms_notifications_page`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Notifiche Scadenza Opzioni (Invio Messaggio di Rilascio)</b>"),
        owner.tr(
            "Configura i modelli di messaggio multilingua (Email e WhatsApp) inviati automaticamente al cliente quando un'opzione scade."
        ),
    )

    notify_group = QGroupBox(owner.tr("Regole di Invio & Canali"))
    notify_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
    notify_vbox = QVBoxLayout(notify_group)
    notify_vbox.setContentsMargins(12, 12, 12, 12)
    notify_vbox.setSpacing(10)

    owner.pms_notify_on_expiration_cb = QCheckBox(
        owner.tr("Invia automaticamente notifica di rilascio al cliente (tramite canale originale: Email o WhatsApp)")
    )
    owner.pms_notify_on_expiration_cb.setChecked(True)
    notify_vbox.addWidget(owner.pms_notify_on_expiration_cb)

    notify_sub_desc = QLabel(
        owner.tr(
            "I messaggi di rilascio vengono inviati automaticamente non appena un'opzione scade e viene marcata come 'Cancellata'. "
            "Il sistema utilizza il canale originale con cui è stato inviato il preventivo (Email o WhatsApp) e la lingua del cliente."
        )
    )
    notify_sub_desc.setWordWrap(True)
    notify_sub_desc.setStyleSheet("font-size: 11px; font-weight: normal; color: #475569;")
    notify_vbox.addWidget(notify_sub_desc)

    chips_box = QHBoxLayout()
    chips_box.setSpacing(6)
    chips_lbl = QLabel(owner.tr("Segnaposto:"))
    chips_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #475569;")
    chips_box.addWidget(chips_lbl)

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
    from ui.button_styles import apply_button_style

    for tag, label in placeholders:
        btn = QPushButton(tag)
        btn.setToolTip(f"{label}: {tag}")
        apply_button_style(
            btn,
            "#f1f5f9",
            fg="#0369a1",
            hover_bg="#e0f2fe",
            pressed_bg="#bae6fd",
            border="#cbd5e1",
            padding_v=3,
            padding_h=8,
            radius=4,
            font_size=11,
        )
        btn.clicked.connect(lambda _, t=tag: owner._insert_placeholder_to_active_notify_edit(t))
        chips_box.addWidget(btn)
    chips_box.addStretch()
    notify_vbox.addLayout(chips_box)

    owner.pms_notify_lang_tabs = QTabWidget()
    owner.pms_notify_inputs = {}
    owner._last_focused_notify_edit = None

    supp_langs = _get_supported_languages()
    lang_codes = [str(code).upper() for code, _name in supp_langs] if supp_langs else ["IT", "EN", "DE", "FR"]

    for l_code in ("IT", "EN", "DE", "FR"):
        if l_code not in lang_codes:
            lang_codes.append(l_code)

    for l_code in lang_codes:
        tab_page = QWidget()
        page_form = QFormLayout(tab_page)
        page_form.setContentsMargins(8, 8, 8, 8)
        page_form.setSpacing(8)

        subj_input = QLineEdit()
        subj_input.setPlaceholderText(owner.tr("Oggetto email di rilascio opzione..."))
        subj_input.installEventFilter(owner)

        body_input = QPlainTextEdit()
        body_input.setPlaceholderText(owner.tr("Testo email di rilascio opzione..."))
        body_input.setFixedHeight(85)
        body_input.installEventFilter(owner)

        wa_input = QPlainTextEdit()
        wa_input.setPlaceholderText(owner.tr("Testo messaggio WhatsApp di rilascio opzione..."))
        wa_input.setFixedHeight(65)
        wa_input.installEventFilter(owner)

        page_form.addRow(owner.tr("Oggetto Email:"), subj_input)
        page_form.addRow(owner.tr("Corpo Email:"), body_input)
        page_form.addRow(owner.tr("Messaggio WhatsApp:"), wa_input)

        owner.pms_notify_inputs[l_code] = {
            "email_subject": subj_input,
            "email_body": body_input,
            "whatsapp_text": wa_input,
        }
        owner.pms_notify_lang_tabs.addTab(tab_page, l_code)

    notify_vbox.addWidget(owner.pms_notify_lang_tabs)
    layout.addWidget(notify_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll


def build_pms_pos_page(owner: Any) -> QScrollArea:
    """Costruisce la pagina Impostazioni `TeamSystem PMS -> Catalogo POS & Mappature` (`build_pms_pos_page`).

    Args:
        owner (Any): Istanza host `SettingsTab` / `SettingsPmsMixin`.

    Returns:
        QScrollArea: Pannello scrollabile con catalogo POS diviso per reparti e mappatura veicoli check-in.
    """
    scroll, layout = create_pms_page_shell(
        owner.tr("<b>Catalogo POS TeamSystem & Mappature Check-in Mobile</b>"),
        owner.tr(
            "Visualizza i reparti e gli articoli POS predefiniti di TeamSystem ('Conti -> +Addebito -> Da POS'), "
            "importali come Supplementi multilingua e collega i veicoli del Check-in Mobile (Auto/Van/Bus/Moto)."
        ),
    )

    from ui.button_styles import apply_button_style

    cat_group = QGroupBox(owner.tr("Catalogo POS TeamSystem PMS"))
    cat_group.setStyleSheet("font-weight: bold;")
    cat_vbox = QVBoxLayout(cat_group)
    cat_vbox.setSpacing(8)

    bar_row = QHBoxLayout()
    owner.pms_pos_sync_status_lbl = QLabel(owner.tr("Catalogo non ancora caricato."))
    owner.pms_pos_sync_status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    bar_row.addWidget(owner.pms_pos_sync_status_lbl, 1)

    owner.pms_pos_sync_btn = QPushButton(owner.tr("↻ Sincronizza da TeamSystem"))
    apply_button_style(
        owner.pms_pos_sync_btn,
        "#EDE9FE",
        fg="#5B21B6",
        hover_bg="#DDD6FE",
        pressed_bg="#C4B5FD",
        border="#C4B5FD",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_sync_btn.clicked.connect(owner._sync_pms_pos_catalog)
    bar_row.addWidget(owner.pms_pos_sync_btn)

    owner.pms_pos_create_supp_btn = QPushButton(owner.tr("📥 Crea Supplemento da Articolo POS"))
    apply_button_style(
        owner.pms_pos_create_supp_btn,
        "#E0F2FE",
        fg="#0369A1",
        hover_bg="#BAE6FD",
        pressed_bg="#7DD3FC",
        border="#7DD3FC",
        padding_v=5,
        padding_h=10,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_create_supp_btn.clicked.connect(owner._create_supplement_from_selected_pos_product)
    bar_row.addWidget(owner.pms_pos_create_supp_btn)
    cat_vbox.addLayout(bar_row)

    owner.pms_pos_dept_tabs = QTabWidget()
    owner.pms_pos_dept_tabs.setMinimumHeight(210)
    owner.pms_pos_dept_lists: list[QListWidget] = []
    cat_vbox.addWidget(owner.pms_pos_dept_tabs)
    layout.addWidget(cat_group)

    map_group = QGroupBox(owner.tr("Mappatura Veicoli Check-in Mobile (Auto -> Articolo POS PMS)"))
    map_group.setStyleSheet("font-weight: bold;")
    map_vbox = QVBoxLayout(map_group)
    map_vbox.setSpacing(8)

    map_hint = QLabel(
        owner.tr(
            "Quando il modulo Check-in Mobile o Desktop registra 1 o più veicoli (es. '1 Auto'), PaoloSoft "
            "addebita automaticamente 'n° veicoli × notti di soggiorno' alla tariffa corrente sul PMS dell'articolo scelto qui."
        )
    )
    map_hint.setWordWrap(True)
    map_hint.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569;")
    map_vbox.addWidget(map_hint)

    map_form = QFormLayout()
    map_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    owner.pms_checkin_vehicle_combos: dict[str, QComboBox] = {}
    for v_key, v_label in (
        ("auto", owner.tr("Auto (1..3 Auto):")),
        ("van", owner.tr("Van (1 Van):")),
        ("bus", owner.tr("Bus (1 Bus):")),
        ("moto", owner.tr("Moto (1 Moto):")),
    ):
        combo = QComboBox()
        combo.setMinimumWidth(340)
        owner.pms_checkin_vehicle_combos[v_key] = combo
        map_form.addRow(v_label, combo)
    map_vbox.addLayout(map_form)

    map_btn_row = QHBoxLayout()
    map_btn_row.addStretch()
    owner.pms_pos_save_mapping_btn = QPushButton(owner.tr("💾 Salva Mappatura Veicoli"))
    apply_button_style(
        owner.pms_pos_save_mapping_btn,
        "#DCFCE7",
        fg="#166534",
        hover_bg="#BBF7D0",
        pressed_bg="#86EFAC",
        border="#86EFAC",
        padding_v=5,
        padding_h=12,
        radius=4,
        font_size=11,
    )
    owner.pms_pos_save_mapping_btn.clicked.connect(owner._save_checkin_parking_mapping)
    map_btn_row.addWidget(owner.pms_pos_save_mapping_btn)
    map_vbox.addLayout(map_btn_row)
    layout.addWidget(map_group)

    footer_bar, _ = owner._create_pms_footer_bar()
    layout.addWidget(footer_bar)
    layout.addStretch()
    return scroll
