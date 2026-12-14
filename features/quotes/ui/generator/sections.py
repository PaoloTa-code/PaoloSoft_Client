"""Modulo `features/quotes/ui/generator/sections.py` dedicato alla costruzione delle sezioni UI di `GeneratorTab`.

Adotta il sistema di design condiviso (`theme.py` / `pms_insert_theme.py`) per garantire
coerenza visiva, gerarchia chiara, prossimità logica, contrasto WCAG AA, feedback immediato
e divulgazione progressiva in linea con `PmsInsertDialog`.
"""
from __future__ import annotations

from PyQt6.QtCore import Qt, QDate, QTime, QDateTime
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTextEdit,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from features.quotes.domain.enums import DocumentKind
from features.quotes.ui.generator.billing_section import GeneratorBillingCard
from features.quotes.ui.generator.theme import (
    CheckableSectionCard,
    GeneratorSectionCard,
    apply_status_pill_style,
    configure_responsive_combo,
    make_field_block,
    tinted_svg_icon,
)


def build_top_actions_bar(tab) -> QFrame:
    """Costruisce la barra superiore Hospitality Navy unificata con stato documento, totale live e azioni principali (`build_top_actions_bar`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        QFrame: Barra di intestazione coerente con l'header di `PmsInsertDialog`.
    """
    header = QFrame()
    header.setObjectName("genHeaderBar")
    h_lay = QHBoxLayout(header)
    h_lay.setContentsMargins(16, 10, 16, 10)
    h_lay.setSpacing(12)

    # Blocco identità documento e stato live a sinistra
    left_row = QHBoxLayout()
    left_row.setContentsMargins(0, 0, 0, 0)
    left_row.setSpacing(10)

    tab.header_mode_badge = QLabel("PREVENTIVO")
    apply_status_pill_style(tab.header_mode_badge, "info", compact=True)
    left_row.addWidget(tab.header_mode_badge, 0, Qt.AlignmentFlag.AlignVCenter)

    tab.header_title_lbl = QLabel(tab.tr("Nuovo Preventivo"))
    tab.header_title_lbl.setStyleSheet("color: #FFFFFF; font-size: 15px; font-weight: 700;")
    left_row.addWidget(tab.header_title_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

    tab.header_dirty_badge = QLabel(tab.tr("Bozza"))
    apply_status_pill_style(tab.header_dirty_badge, "navy", compact=True)
    left_row.addWidget(tab.header_dirty_badge, 0, Qt.AlignmentFlag.AlignVCenter)

    tab.header_total_pill = QLabel("Totale: 0,00 €")
    apply_status_pill_style(tab.header_total_pill, "navy", compact=True)
    left_row.addWidget(tab.header_total_pill, 0, Qt.AlignmentFlag.AlignVCenter)
    left_row.addStretch(1)

    h_lay.addLayout(left_row, 1)

    # Azioni primarie a destra con gerarchia visiva netta (Ghost secondario + CTA verde primario)
    tab.clear_btn = QPushButton(tab.tr("Nuovo Documento"))
    tab.clear_btn.setObjectName("headerGhostBtn")
    tab.clear_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#E2E8F0", 14))
    tab.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.clear_btn.setToolTip(tab.tr("Azzera tutti i campi e inizia un nuovo documento pulito"))
    tab.clear_btn.clicked.connect(lambda _checked=False: tab.clear_form())
    h_lay.addWidget(tab.clear_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    tab.generate_btn = QPushButton(tab.tr("Salva e Genera Documento"))
    tab.generate_btn.setObjectName("primaryAction")
    tab.generate_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 15))
    tab.generate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.generate_btn.clicked.connect(tab.generate_document)
    h_lay.addWidget(tab.generate_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    return header


def build_doc_settings_group(tab) -> GeneratorSectionCard:
    """Costruisce la card compatta `Impostazioni Documento` con griglia orizzontale a 3 colonne (`build_doc_settings_group`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        GeneratorSectionCard: Card impostazioni tipo, destinatario e lingua.
    """
    tab.doc_group = GeneratorSectionCard(
        tab.tr("Impostazioni Documento"),
        accent_color="#0F2942",
    )

    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(10)
    grid.setVerticalSpacing(6)

    tab.doc_type_combo = configure_responsive_combo(QComboBox())
    tab.doc_type_combo.addItem("Preventivo (Q)", DocumentKind.QUOTATION.value)
    tab.doc_type_combo.addItem("Conferma (C)", DocumentKind.CONFIRMATION.value)

    tab.target_type_combo = configure_responsive_combo(QComboBox())
    tab.target_type_combo.addItems(
        [
            "Individuale",
            "Gruppo",
            "Serie di Gruppi",
        ]
    )

    tab.lang_combo = configure_responsive_combo(QComboBox(), min_chars=3)
    tab._populate_language_combo()

    tab._lbl_doc_type = QLabel(tab.tr("Tipo Documento"))
    tab._lbl_doc_target = QLabel(tab.tr("Destinatario"))
    tab._lbl_doc_lang = QLabel(tab.tr("Lingua"))
    for lbl in (tab._lbl_doc_type, tab._lbl_doc_target, tab._lbl_doc_lang):
        lbl.setObjectName("pmsFieldLabel")
    tab._lbl_doc_type.setBuddy(tab.doc_type_combo)
    tab._lbl_doc_target.setBuddy(tab.target_type_combo)
    tab._lbl_doc_lang.setBuddy(tab.lang_combo)
    tab.doc_type_combo.setAccessibleName("Tipo Documento")
    tab.target_type_combo.setAccessibleName("Destinatario")
    tab.lang_combo.setAccessibleName("Lingua Documento")

    grid.addWidget(tab._lbl_doc_type, 0, 0)
    grid.addWidget(tab._lbl_doc_target, 0, 1)
    grid.addWidget(tab._lbl_doc_lang, 0, 2)
    grid.addWidget(tab.doc_type_combo, 1, 0)
    grid.addWidget(tab.target_type_combo, 1, 1)
    grid.addWidget(tab.lang_combo, 1, 2)
    grid.setColumnStretch(0, 4)
    grid.setColumnStretch(1, 4)
    grid.setColumnStretch(2, 2)

    tab.doc_group.body_layout.addLayout(grid)
    return tab.doc_group


def build_guest_info_group(tab) -> GeneratorSectionCard:
    """Costruisce la card `Dati Ospite e Prenotante` con griglia a 2 colonne e collegamenti Posta in Arrivo (`build_guest_info_group`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        GeneratorSectionCard: Card anagrafica ospite con validazione inline.
    """
    tab.select_inbox_email_btn = QPushButton(tab.tr("Da Posta in Arrivo"))
    tab.select_inbox_email_btn.setObjectName("secondaryAction")
    tab.select_inbox_email_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/email.svg"), "#1E40AF", 14))
    tab.select_inbox_email_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.select_inbox_email_btn.setToolTip(
        tab.tr("Seleziona un'email dalla Posta in Arrivo per precompilare ospite e rispondere in thread")
    )
    tab.select_inbox_email_btn.clicked.connect(tab.open_inbox_email_selector)

    tab.guest_group = GeneratorSectionCard(
        tab.tr("Dati Ospite e Prenotante"),
        accent_color="#0284C7",
        header_actions=[tab.select_inbox_email_btn],
    )
    body = tab.guest_group.body_layout

    # Banner email collegata (visibile solo quando collegata)
    tab.linked_email_frame = QFrame()
    tab.linked_email_frame.setObjectName("genLinkedEmailBanner")
    linked_email_layout = QVBoxLayout(tab.linked_email_frame)
    linked_email_layout.setContentsMargins(10, 8, 10, 8)
    linked_email_layout.setSpacing(6)

    tab.linked_email_info_lbl = QLabel()
    tab.linked_email_info_lbl.setWordWrap(True)
    tab.linked_email_info_lbl.setStyleSheet("color: #0C4A6E; font-size: 11.5px;")
    linked_email_layout.addWidget(tab.linked_email_info_lbl)

    linked_email_btns = QHBoxLayout()
    linked_email_btns.setContentsMargins(0, 0, 0, 0)
    linked_email_btns.setSpacing(6)
    tab.view_linked_email_btn = QPushButton(tab.tr("Leggi Email"))
    tab.view_linked_email_btn.setObjectName("secondaryAction")
    tab.view_linked_email_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.view_linked_email_btn.clicked.connect(tab.view_linked_incoming_email)
    linked_email_btns.addWidget(tab.view_linked_email_btn)

    tab.unlink_email_btn = QPushButton(tab.tr("Scollega"))
    tab.unlink_email_btn.setObjectName("dangerGhostAction")
    tab.unlink_email_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.unlink_email_btn.clicked.connect(lambda: tab.set_linked_incoming_email(None, auto_fill_guest=False))
    linked_email_btns.addWidget(tab.unlink_email_btn)
    linked_email_btns.addStretch()
    linked_email_layout.addLayout(linked_email_btns)
    tab.linked_email_frame.setVisible(False)
    body.addWidget(tab.linked_email_frame)

    # Griglia 2 colonne ordinata: Nome | Cognome, Telefono | Email
    grid = QGridLayout()
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(10)
    grid.setVerticalSpacing(6)

    tab.first_name = QLineEdit()
    tab.first_name.setPlaceholderText(tab.tr("Es. Mario"))
    tab.last_name = QLineEdit()
    tab.last_name.setPlaceholderText(tab.tr("Es. Rossi"))
    tab.phone_edit = QLineEdit()
    tab.phone_edit.setPlaceholderText("+39 ...")
    tab.email_edit = QLineEdit()
    tab.email_edit.setPlaceholderText("ospite@esempio.it")

    tab._fallback_cin = QDateEdit()
    tab._fallback_cin.setCalendarPopup(True)
    tab._fallback_cin.setDisplayFormat("dd/MM/yyyy")
    tab._fallback_cin.setDate(QDate.currentDate())

    tab._fallback_cout = QDateEdit()
    tab._fallback_cout.setCalendarPopup(True)
    tab._fallback_cout.setDisplayFormat("dd/MM/yyyy")
    tab._fallback_cout.setDate(QDate.currentDate().addDays(1))

    tab._lbl_first_name = QLabel(tab.tr("Nome *"))
    tab._lbl_last_name = QLabel(tab.tr("Cognome *"))
    tab._lbl_phone = QLabel(tab.tr("Telefono"))
    tab._lbl_email = QLabel(tab.tr("Email"))
    tab._lbl_guest_notes = QLabel(tab.tr("Richieste Speciali / Note Ospite"))
    for lbl in (
        tab._lbl_first_name,
        tab._lbl_last_name,
        tab._lbl_phone,
        tab._lbl_email,
        tab._lbl_guest_notes,
    ):
        lbl.setObjectName("pmsFieldLabel")

    tab._lbl_first_name.setBuddy(tab.first_name)
    tab._lbl_last_name.setBuddy(tab.last_name)
    tab._lbl_phone.setBuddy(tab.phone_edit)
    tab._lbl_email.setBuddy(tab.email_edit)
    tab.first_name.setAccessibleName("Nome Ospite")
    tab.last_name.setAccessibleName("Cognome Ospite")
    tab.phone_edit.setAccessibleName("Telefono Ospite")
    tab.email_edit.setAccessibleName("Email Ospite")

    grid.addWidget(tab._lbl_first_name, 0, 0)
    grid.addWidget(tab._lbl_last_name, 0, 1)
    grid.addWidget(tab.first_name, 1, 0)
    grid.addWidget(tab.last_name, 1, 1)
    grid.addWidget(tab._lbl_phone, 2, 0)
    grid.addWidget(tab._lbl_email, 2, 1)
    grid.addWidget(tab.phone_edit, 3, 0)
    grid.addWidget(tab.email_edit, 3, 1)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    body.addLayout(grid)

    tab.guest_notes_edit = QTextEdit()
    tab.guest_notes_edit.setAcceptRichText(False)
    tab.guest_notes_edit.setPlaceholderText(
        tab.tr("Opzionale: letti separati, culla, allergie/intolleranze alimentari, orario di arrivo...")
    )
    tab.guest_notes_edit.setMinimumHeight(76)
    tab.guest_notes_edit.setMaximumHeight(115)
    tab.guest_notes_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    tab.guest_notes_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab._lbl_guest_notes.setBuddy(tab.guest_notes_edit)
    tab.guest_notes_edit.setAccessibleName("Richieste Speciali e Note Ospite")

    notes_col = QVBoxLayout()
    notes_col.setContentsMargins(0, 2, 0, 0)
    notes_col.setSpacing(3)
    notes_col.addWidget(tab._lbl_guest_notes)
    notes_col.addWidget(tab.guest_notes_edit)
    body.addLayout(notes_col)

    return tab.guest_group


def build_billing_group(tab) -> GeneratorBillingCard:
    """Costruisce la card `Dati di Fatturazione e Intestatario` integrata direttamente nel Document Generator (`build_billing_group`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        GeneratorBillingCard: Card fatturazione collegata al ciclo di vita e al mapping PMS del documento.
    """
    tab.billing_card = GeneratorBillingCard(
        on_change=tab._on_billing_changed,
        get_guest_context=lambda: {
            "first_name": tab.first_name.text().strip(),
            "last_name": tab.last_name.text().strip(),
            "email": tab.email_edit.text().strip(),
            "phone": tab.phone_edit.text().strip(),
        },
        parent=tab,
    )
    tab.billing_group = tab.billing_card
    return tab.billing_card


def build_rooms_and_meetings_groups(tab) -> tuple[GeneratorSectionCard, GeneratorSectionCard]:
    """Costruisce le card `Camere` e `Sale Meeting` con pulsanti di aggiunta nell'intestazione (`build_rooms_and_meetings_groups`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        tuple[GeneratorSectionCard, GeneratorSectionCard]: Coppia `(room_group, meeting_group)`.
    """
    tab.add_room_btn = QPushButton(tab.tr("Aggiungi Camera"))
    tab.add_room_btn.setObjectName("secondaryAction")
    tab.add_room_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#1E40AF", 14))
    tab.add_room_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.add_room_btn.clicked.connect(lambda _checked=False: tab.add_room_row())

    tab.room_group = GeneratorSectionCard(
        tab.tr("Camere e Soggiorno"),
        accent_color="#0F766E",
        header_actions=[tab.add_room_btn],
    )
    tab.multi_option_check = QCheckBox(tab.tr("Proposte alternative (scelta tra più soluzioni)"))
    tab.multi_option_check.setToolTip(
        tab.tr("Se attivo, le camere rappresentano proposte alternative a scelta dell'ospite (Proposta 1, Proposta 2...) anziché sommarsi.")
    )
    tab.rooms_container_layout = QVBoxLayout()
    tab.rooms_container_layout.setContentsMargins(0, 0, 0, 0)
    tab.rooms_container_layout.setSpacing(8)

    tab.room_group.body_layout.addWidget(tab.multi_option_check)
    tab.room_group.body_layout.addLayout(tab.rooms_container_layout)

    tab.add_meeting_btn = QPushButton(tab.tr("Aggiungi Sala"))
    tab.add_meeting_btn.setObjectName("purpleAction")
    tab.add_meeting_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#5B21B6", 14))
    tab.add_meeting_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.add_meeting_btn.clicked.connect(lambda _checked=False: tab.add_meeting_row())

    tab.meeting_group = GeneratorSectionCard(
        tab.tr("Sale Meeting e Congressi"),
        accent_color="#7C3AED",
        header_actions=[tab.add_meeting_btn],
    )
    tab.meetings_container_layout = QVBoxLayout()
    tab.meetings_container_layout.setContentsMargins(0, 0, 0, 0)
    tab.meetings_container_layout.setSpacing(8)
    tab.meeting_group.body_layout.addLayout(tab.meetings_container_layout)

    return tab.room_group, tab.meeting_group


def build_group_series_group(tab) -> GeneratorSectionCard:
    """Costruisce la card `Serie di Gruppi` contenente il pannello Master-Detail (`build_group_series_group`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        GeneratorSectionCard: Card contenente `GroupSeriesPanel`.
    """
    from features.quotes.ui.components.group_series_panel import GroupSeriesPanel

    tab.series_group_box = GeneratorSectionCard(
        tab.tr("Serie di Gruppi"),
        accent_color="#0F766E",
    )
    tab.group_series_panel = GroupSeriesPanel(
        mode=tab.current_mode,
        on_change=tab._on_series_changed,
        on_insert_group_pms=tab.insert_series_group_into_pms,
        parent=tab.series_group_box,
    )
    tab.series_group_box.body_layout.addWidget(tab.group_series_panel)
    tab.series_group_box.setVisible(False)
    return tab.series_group_box


def build_conditions_and_payment_link_groups(tab) -> tuple[GeneratorSectionCard, GeneratorSectionCard]:
    """Costruisce le card `Condizioni di Prenotazione` e `Link di Pagamento Online` (`build_conditions_and_payment_link_groups`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        tuple[GeneratorSectionCard, GeneratorSectionCard]: Coppia `(cond_group, payment_link_group)`.
    """
    tab.cond_group = GeneratorSectionCard(
        tab.tr("Condizioni di Prenotazione e Pagamento"),
        accent_color="#0284C7",
    )
    cond_body = tab.cond_group.body_layout

    cond_grid = QGridLayout()
    cond_grid.setContentsMargins(0, 0, 0, 0)
    cond_grid.setHorizontalSpacing(10)
    cond_grid.setVerticalSpacing(6)

    tab.rate_plan_combo = configure_responsive_combo(QComboBox())
    tab.rate_plan_combo.setToolTip(
        tab.tr("Piano tariffario predefinito applicato alle camere che non ne specificano uno personalizzato.")
    )
    tab.payment_combo = configure_responsive_combo(QComboBox())

    tab._lbl_rate_plan = QLabel(tab.tr("Piano Tariffario (Predefinito)"))
    tab._lbl_payment_method = QLabel(tab.tr("Metodo di Pagamento"))
    tab._lbl_payment_text = QLabel(tab.tr("Testo Condizioni Pagamento"))
    tab._lbl_caparra = QLabel(tab.tr("Caparra Confirmatoria (€)"))
    for lbl in (
        tab._lbl_rate_plan,
        tab._lbl_payment_method,
        tab._lbl_payment_text,
        tab._lbl_caparra,
    ):
        lbl.setObjectName("pmsFieldLabel")

    tab._lbl_rate_plan.setBuddy(tab.rate_plan_combo)
    tab._lbl_payment_method.setBuddy(tab.payment_combo)

    cond_grid.addWidget(tab._lbl_rate_plan, 0, 0)
    cond_grid.addWidget(tab._lbl_payment_method, 0, 1)
    cond_grid.addWidget(tab.rate_plan_combo, 1, 0)
    cond_grid.addWidget(tab.payment_combo, 1, 1)
    cond_grid.setColumnStretch(0, 1)
    cond_grid.setColumnStretch(1, 1)
    cond_body.addLayout(cond_grid)

    # Caparra Confirmatoria (mostrata solo su Conferme)
    tab.caparra_spin = QDoubleSpinBox()
    tab.caparra_spin.setMaximum(100000.0)
    tab.caparra_spin.setDecimals(2)
    tab.caparra_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
    tab.caparra_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    tab.caparra_spin.setSuffix(" €")
    tab._lbl_caparra.setBuddy(tab.caparra_spin)

    tab._caparra_block = QWidget()
    tab._caparra_block.setObjectName("genTransparentBox")
    cap_lay = QVBoxLayout(tab._caparra_block)
    cap_lay.setContentsMargins(0, 2, 0, 0)
    cap_lay.setSpacing(3)
    cap_lay.addWidget(tab._lbl_caparra)
    cap_lay.addWidget(tab.caparra_spin)
    cond_body.addWidget(tab._caparra_block)

    tab.payment_text_edit = QTextEdit()
    tab.payment_text_edit.setAcceptRichText(False)
    tab.payment_text_edit.setMinimumHeight(88)
    tab.payment_text_edit.setMaximumHeight(138)
    tab.payment_text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    tab.payment_text_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.payment_text_edit.setPlaceholderText(
        tab.tr("Istruzioni pagamento (precompilate dalle impostazioni, modificabili)...")
    )
    tab._lbl_payment_text.setBuddy(tab.payment_text_edit)

    pt_col = QVBoxLayout()
    pt_col.setContentsMargins(0, 2, 0, 0)
    pt_col.setSpacing(3)
    pt_col.addWidget(tab._lbl_payment_text)
    pt_col.addWidget(tab.payment_text_edit)
    cond_body.addLayout(pt_col)

    tab._set_caparra_visible(False)

    # Link di Pagamento Online (visibile sui Preventivi, divulgazione progressiva su spunta)
    tab.payment_link_group = GeneratorSectionCard(
        tab.tr("Link di Pagamento Online"),
        accent_color="#0284C7",
    )
    pl_body = tab.payment_link_group.body_layout

    tab.payment_link_check = QCheckBox(tab.tr("Includi Link di Pagamento nel Preventivo"))
    tab.payment_link_check.setStyleSheet("font-weight: 700; color: #0369A1;")
    pl_body.addWidget(tab.payment_link_check)

    tab.payment_link_container = QWidget()
    tab.payment_link_container.setObjectName("genTransparentBox")
    pl_vbox = QVBoxLayout(tab.payment_link_container)
    pl_vbox.setContentsMargins(0, 2, 0, 0)
    pl_vbox.setSpacing(8)

    pl_grid = QGridLayout()
    pl_grid.setContentsMargins(0, 0, 0, 0)
    pl_grid.setHorizontalSpacing(10)
    pl_grid.setVerticalSpacing(6)

    tab.payment_link_target_combo = configure_responsive_combo(QComboBox())
    tab.payment_link_target_combo.addItem(tab.tr("Totale preventivo"), "total")
    tab.payment_link_target_combo.addItem(tab.tr("Caparra confirmatoria"), "caparra")
    tab.payment_link_target_combo.addItem(tab.tr("Importo personalizzato"), "custom")

    tab.payment_link_amount_spin = QDoubleSpinBox()
    tab.payment_link_amount_spin.setRange(0.0, 100000.0)
    tab.payment_link_amount_spin.setDecimals(2)
    tab.payment_link_amount_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
    tab.payment_link_amount_spin.setSuffix(" €")

    tab.payment_link_ref_edit = QLineEdit()
    tab.payment_link_ref_edit.setPlaceholderText(tab.tr("Es. Soggiorno in Deluxe dal ..."))

    tab.payment_link_url_edit = QLineEdit()
    tab.payment_link_url_edit.setPlaceholderText(tab.tr("Nessun link generato"))

    pl_grid.addWidget(make_field_block(tab.tr("Calcolo Importo"), tab.payment_link_target_combo), 0, 0)
    pl_grid.addWidget(make_field_block(tab.tr("Importo Link"), tab.payment_link_amount_spin), 0, 1)
    pl_grid.addWidget(make_field_block(tab.tr("Riferimento Pagamento"), tab.payment_link_ref_edit), 1, 0, 1, 2)
    pl_grid.addWidget(make_field_block(tab.tr("URL Link"), tab.payment_link_url_edit), 2, 0, 1, 2)
    pl_grid.setColumnStretch(0, 3)
    pl_grid.setColumnStretch(1, 2)
    pl_vbox.addLayout(pl_grid)

    tab.generate_payment_link_btn = QPushButton(tab.tr("Genera Link di Pagamento"))
    tab.generate_payment_link_btn.setObjectName("primaryBlueAction")
    tab.generate_payment_link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.generate_payment_link_btn.clicked.connect(tab._on_generate_payment_link_clicked)
    pl_vbox.addWidget(tab.generate_payment_link_btn)

    tab.payment_link_worker_status_lbl = QLabel()
    tab.payment_link_worker_status_lbl.setStyleSheet("font-size: 11.5px; color: #0369A1; font-weight: 600;")
    tab.payment_link_worker_status_lbl.setWordWrap(True)
    pl_vbox.addWidget(tab.payment_link_worker_status_lbl)

    pl_actions = QHBoxLayout()
    pl_actions.setContentsMargins(0, 0, 0, 0)
    pl_actions.setSpacing(6)

    tab.check_payment_status_btn = QPushButton(tab.tr("Verifica Stato"))
    tab.check_payment_status_btn.setObjectName("secondaryAction")
    tab.check_payment_status_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.check_payment_status_btn.setToolTip(tab.tr("Verifica se il cliente ha completato il pagamento online"))
    tab.check_payment_status_btn.clicked.connect(tab._on_check_payment_status_clicked)

    tab.copy_payment_link_btn = QPushButton(tab.tr("Copia"))
    tab.copy_payment_link_btn.setObjectName("ghostAction")
    tab.copy_payment_link_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/copy.svg"), "#334155", 13))
    tab.copy_payment_link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.copy_payment_link_btn.clicked.connect(tab._on_copy_payment_link_clicked)

    tab.clear_payment_link_btn = QPushButton(tab.tr("Rimuovi"))
    tab.clear_payment_link_btn.setObjectName("dangerGhostAction")
    tab.clear_payment_link_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#991B1B", 13))
    tab.clear_payment_link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.clear_payment_link_btn.clicked.connect(tab._on_clear_payment_link_clicked)

    pl_actions.addWidget(tab.check_payment_status_btn, 1)
    pl_actions.addWidget(tab.copy_payment_link_btn)
    pl_actions.addWidget(tab.clear_payment_link_btn)
    pl_vbox.addLayout(pl_actions)

    pl_body.addWidget(tab.payment_link_container)
    tab.payment_link_container.setVisible(False)
    return tab.cond_group, tab.payment_link_group


def build_discount_and_expiration_groups(tab) -> tuple[GeneratorSectionCard, CheckableSectionCard]:
    """Costruisce le card `Sconti` e `Validità Offerta` con griglie ordinate (`build_discount_and_expiration_groups`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        tuple[GeneratorSectionCard, CheckableSectionCard]: Coppia `(disc_group, exp_group)`.
    """
    tab.disc_group = GeneratorSectionCard(
        tab.tr("Sconti e Riduzioni"),
        accent_color="#D97706",
    )
    disc_grid = QGridLayout()
    disc_grid.setContentsMargins(0, 0, 0, 0)
    disc_grid.setHorizontalSpacing(10)
    disc_grid.setVerticalSpacing(6)

    tab.disc_type = configure_responsive_combo(QComboBox())
    tab.disc_type.addItems(["NONE", "FIXED", "PERCENTAGE"])
    tab.disc_amount = QDoubleSpinBox()
    tab.disc_amount.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    tab.disc_amount.setAlignment(Qt.AlignmentFlag.AlignRight)
    tab.disc_amount.setMaximum(100000)
    tab.disc_reason = QLineEdit()
    tab.disc_reason.setPlaceholderText(tab.tr("Es. Sconto cliente fidelizzato / convenzione aziendale"))

    tab._lbl_disc_type = QLabel(tab.tr("Tipo Sconto"))
    tab._lbl_disc_amount = QLabel(tab.tr("Valore"))
    tab._lbl_disc_reason = QLabel(tab.tr("Motivazione"))
    for lbl in (tab._lbl_disc_type, tab._lbl_disc_amount, tab._lbl_disc_reason):
        lbl.setObjectName("pmsFieldLabel")
    tab._lbl_disc_type.setBuddy(tab.disc_type)
    tab._lbl_disc_amount.setBuddy(tab.disc_amount)
    tab._lbl_disc_reason.setBuddy(tab.disc_reason)

    disc_grid.addWidget(tab._lbl_disc_type, 0, 0)
    disc_grid.addWidget(tab._lbl_disc_amount, 0, 1)
    disc_grid.addWidget(tab.disc_type, 1, 0)
    disc_grid.addWidget(tab.disc_amount, 1, 1)
    disc_grid.addWidget(tab._lbl_disc_reason, 2, 0, 1, 2)
    disc_grid.addWidget(tab.disc_reason, 3, 0, 1, 2)
    disc_grid.setColumnStretch(0, 1)
    disc_grid.setColumnStretch(1, 1)
    tab.disc_group.body_layout.addLayout(disc_grid)

    # Sub-card Tassa di Soggiorno (calcolata lato Server e riportata nell'anteprima)
    tab.city_tax_panel = QFrame()
    tab.city_tax_panel.setObjectName("pmsSubCard")
    ct_lay = QVBoxLayout(tab.city_tax_panel)
    ct_lay.setContentsMargins(10, 8, 10, 8)
    ct_lay.setSpacing(4)

    ct_top = QHBoxLayout()
    ct_top.setContentsMargins(0, 0, 0, 0)
    ct_top.setSpacing(8)

    tab.include_city_tax_check = QCheckBox(
        tab.tr("Includi Tassa di Soggiorno nel totale complessivo")
    )
    tab.include_city_tax_check.setChecked(False)
    tab.include_city_tax_check.setStyleSheet("font-weight: 700; color: #0F2942;")
    tab.include_city_tax_check.setAccessibleName(
        tab.tr("Includi Tassa di Soggiorno nel totale complessivo")
    )
    tab.include_city_tax_check.setToolTip(
        tab.tr(
            "Se attivo, il Server calcola la Tassa di Soggiorno secondo il regolamento comunale "
            "configurato in Impostazioni Generali, la somma al totale complessivo e ne riporta "
            "chiaramente la dicitura nell'anteprima e nei documenti esportati."
        )
    )
    ct_top.addWidget(tab.include_city_tax_check, 1)

    tab.city_tax_amount_badge = QLabel(tab.tr("Esclusa"))
    apply_status_pill_style(tab.city_tax_amount_badge, "neutral", compact=True)
    ct_top.addWidget(tab.city_tax_amount_badge, 0, Qt.AlignmentFlag.AlignVCenter)
    ct_lay.addLayout(ct_top)

    tab.city_tax_summary_lbl = QLabel(
        tab.tr("Esclusa dal totale · Regola predefinita: € 1,50 / pers. / notte (max 10 notti, esenti < 14 anni)")
    )
    tab.city_tax_summary_lbl.setWordWrap(True)
    tab.city_tax_summary_lbl.setStyleSheet("font-size: 11.5px; color: #475569;")
    ct_lay.addWidget(tab.city_tax_summary_lbl)

    tab.disc_group.body_layout.addWidget(tab.city_tax_panel)

    exp_group = CheckableSectionCard(
        tab.tr("Validità Offerta / Scadenza"),
        accent_color="#D97706",
        checked=True,
    )
    tab.exp_group = exp_group

    exp_grid = QGridLayout()
    exp_grid.setContentsMargins(0, 0, 0, 0)
    exp_grid.setHorizontalSpacing(10)
    exp_grid.setVerticalSpacing(4)

    tab.exp_date = QDateEdit()
    tab.exp_date.setCalendarPopup(True)
    tab.exp_date.setDisplayFormat("dd/MM/yyyy")
    tab.exp_date.setDate(QDate.currentDate())
    tab.exp_date.setToolTip(tab.tr("Data di Scadenza"))

    tab.exp_time = QTimeEdit()
    tab.exp_time.setDisplayFormat("HH:mm")
    tab.exp_time.setTime(QTime(23, 59))
    tab.exp_time.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
    tab.exp_time.setToolTip(tab.tr("Ora di Scadenza (frecce o digitazione)"))

    tab.exp_datetime = QDateTimeEdit()
    tab.exp_datetime.setDisplayFormat("dd/MM/yyyy HH:mm")
    tab.exp_datetime.setDateTime(QDateTime(tab.exp_date.date(), tab.exp_time.time()))

    exp_grid.addWidget(make_field_block(tab.tr("Data Scadenza"), tab.exp_date), 0, 0)
    exp_grid.addWidget(make_field_block(tab.tr("Ora Scadenza"), tab.exp_time), 0, 1)
    exp_grid.setColumnStretch(0, 3)
    exp_grid.setColumnStretch(1, 2)
    exp_group.body_layout.addLayout(exp_grid)
    return tab.disc_group, exp_group


def build_supplements_sections_and_ending_groups(
    tab,
) -> tuple[GeneratorSectionCard, GeneratorSectionCard, GeneratorSectionCard]:
    """Costruisce le card `Supplementi e Addebiti POS`, `Clausole Template` e `Chiusura Documento` (`build_supplements_sections_and_ending_groups`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        tuple[GeneratorSectionCard, GeneratorSectionCard, GeneratorSectionCard]: Tripla `(supp_group, sec_group, ending_group)`.
    """
    tab.supp_group = GeneratorSectionCard(
        tab.tr("Supplementi e Addebiti POS"),
        accent_color="#7C3AED",
        subtitle=tab.tr("Aggiungi servizi dal catalogo, articoli POS TeamSystem o addebiti personalizzati."),
    )
    supp_body = tab.supp_group.body_layout

    tab.supp_bar = QVBoxLayout()
    tab.supp_bar.setContentsMargins(0, 0, 0, 0)
    tab.supp_bar.setSpacing(6)

    supp_bar_row1 = QHBoxLayout()
    supp_bar_row1.setContentsMargins(0, 0, 0, 0)
    supp_bar_row1.setSpacing(6)
    tab.supp_selector_combo = configure_responsive_combo(QComboBox(), min_chars=10)
    tab.add_supp_btn = QPushButton(tab.tr("Aggiungi"))
    tab.add_supp_btn.setObjectName("secondaryAction")
    tab.add_supp_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#1E40AF", 13))
    tab.add_supp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.add_supp_btn.clicked.connect(tab.add_selected_supplement)
    supp_bar_row1.addWidget(tab.supp_selector_combo, 1)
    supp_bar_row1.addWidget(tab.add_supp_btn)

    supp_bar_row2 = QHBoxLayout()
    supp_bar_row2.setContentsMargins(0, 0, 0, 0)
    supp_bar_row2.setSpacing(6)
    tab.add_pos_btn = QPushButton(tab.tr("Catalogo POS PMS"))
    tab.add_pos_btn.setObjectName("purpleAction")
    tab.add_pos_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.add_pos_btn.setToolTip(tab.tr("Scegli un articolo dal catalogo POS TeamSystem (diviso per reparti/IVA)"))
    tab.add_pos_btn.clicked.connect(lambda: tab.open_pos_picker_dialog(start_generic=False))

    tab.add_generic_pos_btn = QPushButton(tab.tr("Addebito Generico"))
    tab.add_generic_pos_btn.setObjectName("ghostAction")
    tab.add_generic_pos_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.add_generic_pos_btn.setToolTip(
        tab.tr("Inserisci un addebito personalizzato on-the-spot con reparto e cadenza a scelta")
    )
    tab.add_generic_pos_btn.clicked.connect(lambda: tab.open_pos_picker_dialog(start_generic=True))

    supp_bar_row2.addWidget(tab.add_pos_btn)
    supp_bar_row2.addWidget(tab.add_generic_pos_btn)
    supp_bar_row2.addStretch()

    tab.supp_bar.addLayout(supp_bar_row1)
    tab.supp_bar.addLayout(supp_bar_row2)
    supp_body.addLayout(tab.supp_bar)

    tab.supp_empty_lbl = QLabel(tab.tr("Nessun supplemento aggiunto al documento."))
    tab.supp_empty_lbl.setWordWrap(True)
    tab.supp_empty_lbl.setStyleSheet(
        "font-size: 11.5px; color: #64748B; font-style: italic; padding: 2px 2px;"
    )
    supp_body.addWidget(tab.supp_empty_lbl)

    tab.supp_layout = QVBoxLayout()
    tab.supp_layout.setContentsMargins(0, 0, 0, 0)
    tab.supp_layout.setSpacing(8)
    supp_body.addLayout(tab.supp_layout)

    # Clausole e sezioni template
    tab.save_sec_order_btn = QPushButton(tab.tr("Salva Ordine"))
    tab.save_sec_order_btn.setObjectName("ghostAction")
    tab.save_sec_order_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.save_sec_order_btn.setToolTip(tab.tr("Salva l'ordine attuale delle clausole come predefinito"))
    tab.save_sec_order_btn.clicked.connect(tab.save_default_section_order)

    tab.sec_group = GeneratorSectionCard(
        tab.tr("Clausole e Sezioni Documento"),
        accent_color="#475569",
        header_actions=[tab.save_sec_order_btn],
    )
    tab.sec_hint_lbl = QLabel(tab.tr("Trascina con la maniglia (≡) per riordinare le clausole nel documento."))
    tab.sec_hint_lbl.setWordWrap(True)
    tab.sec_hint_lbl.setStyleSheet("font-size: 11.5px; color: #475569; font-style: italic;")
    tab.sec_group.body_layout.addWidget(tab.sec_hint_lbl)
    tab.sec_layout = QVBoxLayout()
    tab.sec_layout.setContentsMargins(0, 0, 0, 0)
    tab.sec_layout.setSpacing(5)
    tab.sec_group.body_layout.addLayout(tab.sec_layout)

    # Chiusura documento
    tab.ending_group = GeneratorSectionCard(
        tab.tr("Chiusura Documento"),
        accent_color="#475569",
    )
    end_body = tab.ending_group.body_layout

    tab.ending_combo = configure_responsive_combo(QComboBox())
    tab.ending_text_edit = QTextEdit()
    tab.ending_text_edit.setAcceptRichText(False)
    tab.ending_text_edit.setMinimumHeight(76)
    tab.ending_text_edit.setMaximumHeight(115)
    tab.ending_text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    tab.ending_text_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.ending_text_edit.setPlaceholderText(
        tab.tr("Paragrafo di chiusura (precompilato dal modello selezionato, modificabile)...")
    )
    tab._lbl_ending_preset = QLabel(tab.tr("Modello Chiusura"))
    tab._lbl_ending_text = QLabel(tab.tr("Testo Chiusura"))
    for lbl in (tab._lbl_ending_preset, tab._lbl_ending_text):
        lbl.setObjectName("pmsFieldLabel")
    tab._lbl_ending_preset.setBuddy(tab.ending_combo)
    tab._lbl_ending_text.setBuddy(tab.ending_text_edit)

    end_body.addWidget(tab._lbl_ending_preset)
    end_body.addWidget(tab.ending_combo)
    end_body.addWidget(tab._lbl_ending_text)
    end_body.addWidget(tab.ending_text_edit)

    return tab.supp_group, tab.sec_group, tab.ending_group


def build_preview_panel(tab) -> QWidget:
    """Costruisce il pannello destro di anteprima live con barra invio/PMS e sub-toolbar editor (`build_preview_panel`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        QWidget: Card elevata contenente toolbar dispatch, stato sincronizzazione e vista anteprima HTML.
    """
    right_container = QWidget()
    right_container.setObjectName("genRightColumn")
    outer_lay = QVBoxLayout(right_container)
    outer_lay.setContentsMargins(6, 0, 0, 0)
    outer_lay.setSpacing(0)

    preview_card = QFrame()
    preview_card.setObjectName("genPreviewCard")
    right_layout = QVBoxLayout(preview_card)
    right_layout.setContentsMargins(0, 0, 0, 0)
    right_layout.setSpacing(0)

    # Barra 1: Invio documento (Email / WhatsApp / Excel) + Inserimento PMS
    top_bar = QFrame()
    top_bar.setObjectName("genPreviewToolbar")
    copy_buttons_layout = QHBoxLayout(top_bar)
    copy_buttons_layout.setContentsMargins(12, 8, 12, 8)
    copy_buttons_layout.setSpacing(8)

    tab.send_email_btn = QPushButton(tab.tr("Invia via Email"))
    tab.send_email_btn.setObjectName("primaryBlueAction")
    tab.send_email_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/email.svg"), "#FFFFFF", 14))
    tab.send_email_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.send_email_btn.clicked.connect(tab.send_preview_to_email)
    copy_buttons_layout.addWidget(tab.send_email_btn)
    tab.copy_email_btn = tab.send_email_btn

    tab.send_wa_btn = QPushButton(tab.tr("WhatsApp"))
    tab.send_wa_btn.setObjectName("whatsappAction")
    tab.send_wa_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/whatsapp.svg"), "#166534", 15))
    tab.send_wa_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.send_wa_btn.clicked.connect(tab.send_preview_to_whatsapp)
    copy_buttons_layout.addWidget(tab.send_wa_btn)
    tab.copy_wa_btn = tab.send_wa_btn

    tab.export_excel_btn = QPushButton(tab.tr("Esporta Excel (.xlsx)"))
    tab.export_excel_btn.setObjectName("excelAction")
    tab.export_excel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.export_excel_btn.setToolTip(
        tab.tr("Esporta la Serie di Gruppi in un file Excel (.xlsx) con Riepilogo e Dettaglio collegati da formule")
    )
    tab.export_excel_btn.clicked.connect(tab.export_series_excel)
    tab.export_excel_btn.setVisible(False)
    copy_buttons_layout.addWidget(tab.export_excel_btn)

    copy_buttons_layout.addStretch()

    tab.pms_reservation_status_combo = QComboBox()
    for st_val in ("Cancellata", "Opzionata", "No Show", "Confermata"):
        tab.pms_reservation_status_combo.addItem(st_val, st_val)
    tab.pms_reservation_status_combo.setToolTip(
        tab.tr("Indicatore stato prenotazione PMS (Cancellata, Opzionata, No Show, Confermata)")
    )
    tab.pms_reservation_status_combo.setVisible(False)
    tab.pms_reservation_status_combo.currentTextChanged.connect(
        tab._on_generator_pms_status_indicator_changed
    )
    copy_buttons_layout.addWidget(tab.pms_reservation_status_combo)

    tab.insert_pms_btn = QPushButton(tab.tr("Inserisci in PMS"))
    tab.insert_pms_btn.setObjectName("pmsAction")
    tab.insert_pms_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/check.svg"), "#FFFFFF", 14))
    tab.insert_pms_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.insert_pms_btn.clicked.connect(tab.insert_current_confirmation_into_pms)
    tab.insert_pms_btn.setVisible(False)
    copy_buttons_layout.addWidget(tab.insert_pms_btn)

    right_layout.addWidget(top_bar)

    # Barra 2: Pillola stato sincronizzazione + comandi formattazione progressivi + Modifica sul Posto
    sub_bar = QFrame()
    sub_bar.setObjectName("genPreviewSubbar")
    edit_toolbar_layout = QHBoxLayout(sub_bar)
    edit_toolbar_layout.setContentsMargins(12, 6, 12, 6)
    edit_toolbar_layout.setSpacing(6)

    tab.preview_mode_lbl = QLabel(tab.tr("Sincronizzato con modulo"))
    apply_status_pill_style(tab.preview_mode_lbl, "success", compact=True)
    edit_toolbar_layout.addWidget(tab.preview_mode_lbl)

    tab.format_bold_btn = QPushButton("B")
    tab.format_bold_btn.setObjectName("formatToolBtn")
    tab.format_bold_btn.setStyleSheet("font-weight: 700; min-width: 26px;")
    tab.format_bold_btn.setToolTip(tab.tr("Grassetto (Ctrl+B)"))
    tab.format_bold_btn.clicked.connect(lambda: tab._exec_preview_command("bold"))
    tab.format_bold_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_bold_btn)

    tab.format_italic_btn = QPushButton("I")
    tab.format_italic_btn.setObjectName("formatToolBtn")
    tab.format_italic_btn.setStyleSheet("font-style: italic; min-width: 26px;")
    tab.format_italic_btn.setToolTip(tab.tr("Corsivo (Ctrl+I)"))
    tab.format_italic_btn.clicked.connect(lambda: tab._exec_preview_command("italic"))
    tab.format_italic_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_italic_btn)

    tab.format_underline_btn = QPushButton("U")
    tab.format_underline_btn.setObjectName("formatToolBtn")
    tab.format_underline_btn.setStyleSheet("text-decoration: underline; min-width: 26px;")
    tab.format_underline_btn.setToolTip(tab.tr("Sottolineato (Ctrl+U)"))
    tab.format_underline_btn.clicked.connect(lambda: tab._exec_preview_command("underline"))
    tab.format_underline_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_underline_btn)

    tab.format_list_btn = QPushButton("• Elenco")
    tab.format_list_btn.setObjectName("formatToolBtn")
    tab.format_list_btn.setToolTip(tab.tr("Elenco puntato"))
    tab.format_list_btn.clicked.connect(lambda: tab._exec_preview_command("insertUnorderedList"))
    tab.format_list_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_list_btn)

    tab.format_paste_btn = QPushButton(tab.tr("Incolla"))
    tab.format_paste_btn.setObjectName("formatToolBtn")
    tab.format_paste_btn.setToolTip(tab.tr("Incolla testo dagli appunti (Ctrl+V)"))
    tab.format_paste_btn.clicked.connect(lambda: tab._paste_clipboard_into_preview())
    tab.format_paste_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_paste_btn)

    edit_toolbar_layout.addStretch()

    tab.edit_preview_btn = QPushButton(tab.tr("Modifica sul Posto"))
    tab.edit_preview_btn.setObjectName("ghostAction")
    tab.edit_preview_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/edit.svg"), "#334155", 13))
    tab.edit_preview_btn.setCheckable(True)
    tab.edit_preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.edit_preview_btn.setToolTip(
        tab.tr("Abilita la modifica libera e diretta del testo nell'anteprima (clicca nel testo per scrivere).")
    )
    tab.edit_preview_btn.toggled.connect(tab._on_toggle_edit_preview)
    edit_toolbar_layout.addWidget(tab.edit_preview_btn)

    tab.reset_preview_btn = QPushButton(tab.tr("Ripristina da Modulo"))
    tab.reset_preview_btn.setObjectName("ghostAction")
    tab.reset_preview_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 13))
    tab.reset_preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.reset_preview_btn.setToolTip(
        tab.tr("Annulla le modifiche manuali e rigenera l'anteprima dai dati del modulo.")
    )
    tab.reset_preview_btn.clicked.connect(tab._on_reset_preview_from_form)
    tab.reset_preview_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.reset_preview_btn)

    right_layout.addWidget(sub_bar)

    tab.right_panel = tab._create_web_view()
    tab.right_panel.setHtml("<h1>Live Preview</h1><p>Compila i campi a sinistra per visualizzare l'anteprima.</p>")
    right_layout.addWidget(tab.right_panel, 1)

    outer_lay.addWidget(preview_card, 1)
    return right_container
