"""Modulo `features/quotes/ui/generator/sections.py` dedicato a sezioni documento (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from PyQt6.QtCore import Qt, QDate, QTime, QDateTime
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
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


def build_top_actions_bar(tab) -> QWidget:
    """Costruisce e restituisce principale actions barra (`build_top_actions_bar`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        QWidget: Istanza di `QWidget` risultante dall'esecuzione.
    """
    actions_container = QWidget()
    actions_layout = QHBoxLayout(actions_container)
    actions_layout.setContentsMargins(0, 0, 0, 4)
    actions_layout.setSpacing(8)

    tab.clear_btn = QPushButton(tab.tr("Clear / New Document"))
    tab.clear_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
    tab.clear_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    tab.clear_btn.setStyleSheet(
        "QPushButton { background-color: #f1f5f9; color: #334155; font-weight: bold; border: 1px solid #cbd5e1; border-radius: 4px; padding: 6px 12px; } "
        "QPushButton:hover { background-color: #e2e8f0; }"
    )
    tab.clear_btn.clicked.connect(lambda _checked=False: tab.clear_form())
    actions_layout.addWidget(tab.clear_btn)

    tab.generate_btn = QPushButton(tab.tr("Save & Generate Document"))
    tab.generate_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
    tab.generate_btn.setObjectName("primaryAction")
    tab.generate_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    tab.generate_btn.setStyleSheet(
        "QPushButton#primaryAction { background-color: #0284c7; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 6px 14px; } "
        "QPushButton#primaryAction:hover { background-color: #0369a1; } "
        "QPushButton#primaryAction:disabled { background-color: #94a3b8; color: #f8fafc; }"
    )
    tab.generate_btn.clicked.connect(tab.generate_document)
    actions_layout.addWidget(tab.generate_btn)
    return actions_container


def build_doc_settings_group(tab) -> QGroupBox:
    """Costruisce e restituisce documento impostazioni gruppo (`build_doc_settings_group`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        QGroupBox: Istanza di `QGroupBox` risultante dall'esecuzione.
    """
    tab.doc_group = QGroupBox(tab.tr("Document Settings"))
    doc_layout = QFormLayout()
    doc_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    doc_layout.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    tab.doc_type_combo = QComboBox()
    tab.doc_type_combo.addItem("Preventivo / Quote (Q)", DocumentKind.QUOTATION.value)
    tab.doc_type_combo.addItem("Conferma / Confirmation (C)", DocumentKind.CONFIRMATION.value)
    tab.target_type_combo = QComboBox()
    tab.target_type_combo.addItems(
        [
            "Individuale / Individual",
            "Gruppo / Group",
            "Serie di Gruppi / Group Series",
        ]
    )
    tab.lang_combo = QComboBox()
    tab._populate_language_combo()

    tab._lbl_doc_type = QLabel(tab.tr("Type:"))
    tab._lbl_doc_target = QLabel(tab.tr("Target:"))
    tab._lbl_doc_lang = QLabel(tab.tr("Language:"))
    doc_layout.addRow(tab._lbl_doc_type, tab.doc_type_combo)
    doc_layout.addRow(tab._lbl_doc_target, tab.target_type_combo)
    doc_layout.addRow(tab._lbl_doc_lang, tab.lang_combo)
    tab.doc_group.setLayout(doc_layout)
    return tab.doc_group


def build_guest_info_group(tab) -> QGroupBox:
    """Costruisce e restituisce ospite informazioni gruppo (`build_guest_info_group`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        QGroupBox: Istanza di `QGroupBox` risultante dall'esecuzione.
    """
    tab.guest_group = QGroupBox(tab.tr("Guest Info"))
    guest_layout = QFormLayout()
    guest_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    guest_layout.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    tab.first_name = QLineEdit()
    tab.last_name = QLineEdit()
    tab.phone_edit = QLineEdit()
    tab.phone_edit.setPlaceholderText("+39 ...")
    tab.email_edit = QLineEdit()
    tab.email_edit.setPlaceholderText("guest@example.com")

    tab._fallback_cin = QDateEdit()
    tab._fallback_cin.setCalendarPopup(True)
    tab._fallback_cin.setDisplayFormat("dd/MM/yyyy")
    tab._fallback_cin.setDate(QDate.currentDate())
    tab._fallback_cin.setMaximumWidth(130)

    tab._fallback_cout = QDateEdit()
    tab._fallback_cout.setCalendarPopup(True)
    tab._fallback_cout.setDisplayFormat("dd/MM/yyyy")
    tab._fallback_cout.setDate(QDate.currentDate().addDays(1))
    tab._fallback_cout.setMaximumWidth(130)

    tab.guest_notes_edit = QTextEdit()
    tab.guest_notes_edit.setAcceptRichText(False)
    tab.guest_notes_edit.setPlaceholderText(
        tab.tr("Optional: twin beds, crib, food allergies/intolerances, arrival time...")
    )
    tab.guest_notes_edit.setMinimumHeight(250)
    tab.guest_notes_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.guest_notes_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    tab._lbl_first_name = QLabel(tab.tr("First Name *:"))
    tab._lbl_last_name = QLabel(tab.tr("Last Name *:"))
    tab._lbl_phone = QLabel(tab.tr("Phone / Telefono:"))
    tab._lbl_email = QLabel(tab.tr("Email:"))
    tab._lbl_guest_notes = QLabel(tab.tr("Special Requests / Notes:"))

    tab.select_inbox_email_btn = QPushButton(
        tab.tr("📩 Seleziona da Posta in Arrivo (Rispondi a Email)...")
    )
    tab.select_inbox_email_btn.setStyleSheet(
        "QPushButton { background-color: #f0f9ff; color: #0284c7; font-weight: bold; "
        "border: 1px solid #bae6fd; border-radius: 5px; padding: 6px 10px; font-size: 11px; } "
        "QPushButton:hover { background-color: #e0f2fe; }"
    )
    tab.select_inbox_email_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    tab.select_inbox_email_btn.clicked.connect(tab.open_inbox_email_selector)
    guest_layout.addRow(tab.select_inbox_email_btn)

    tab.linked_email_frame = QFrame()
    tab.linked_email_frame.setStyleSheet(
        "background-color: #e0f2fe; border: 1px solid #7dd3fc; border-radius: 6px; padding: 6px;"
    )
    linked_email_layout = QVBoxLayout(tab.linked_email_frame)
    linked_email_layout.setContentsMargins(6, 6, 6, 6)
    linked_email_layout.setSpacing(4)

    tab.linked_email_info_lbl = QLabel()
    tab.linked_email_info_lbl.setWordWrap(True)
    tab.linked_email_info_lbl.setStyleSheet("color: #0c4a6e; font-size: 11px; border: none; padding: 0;")
    linked_email_layout.addWidget(tab.linked_email_info_lbl)

    linked_email_btns = QHBoxLayout()
    linked_email_btns.setSpacing(6)
    tab.view_linked_email_btn = QPushButton(tab.tr("👁️ Leggi Tutto"))
    tab.view_linked_email_btn.setStyleSheet(
        "background-color: #ffffff; color: #0284c7; font-weight: bold; border: 1px solid #7dd3fc; "
        "border-radius: 4px; padding: 3px 8px; font-size: 11px;"
    )
    tab.view_linked_email_btn.clicked.connect(tab.view_linked_incoming_email)
    linked_email_btns.addWidget(tab.view_linked_email_btn)

    tab.unlink_email_btn = QPushButton(tab.tr("✖ Scollega"))
    tab.unlink_email_btn.setStyleSheet(
        "background-color: #ffffff; color: #dc2626; font-weight: bold; border: 1px solid #fca5a5; "
        "border-radius: 4px; padding: 3px 8px; font-size: 11px;"
    )
    tab.unlink_email_btn.clicked.connect(lambda: tab.set_linked_incoming_email(None, auto_fill_guest=False))
    linked_email_btns.addWidget(tab.unlink_email_btn)
    linked_email_btns.addStretch()
    linked_email_layout.addLayout(linked_email_btns)
    tab.linked_email_frame.setVisible(False)
    guest_layout.addRow(tab.linked_email_frame)

    guest_layout.addRow(tab._lbl_first_name, tab.first_name)
    guest_layout.addRow(tab._lbl_last_name, tab.last_name)
    guest_layout.addRow(tab._lbl_phone, tab.phone_edit)
    guest_layout.addRow(tab._lbl_email, tab.email_edit)
    guest_layout.addRow(tab._lbl_guest_notes, tab.guest_notes_edit)
    tab.guest_group.setLayout(guest_layout)
    return tab.guest_group


def build_rooms_and_meetings_groups(tab) -> tuple[QGroupBox, QGroupBox]:
    """Costruisce e restituisce camere e sale meeting gruppi (`build_rooms_and_meetings_groups`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        tuple[QGroupBox, QGroupBox]: Collezione degli elementi estratti o elaborati.
    """
    tab.room_group = QGroupBox(tab.tr("Rooms"))
    tab.multi_option_check = QCheckBox(tab.tr("Proposte alternative (scelta tra più soluzioni)"))
    tab.multi_option_check.setToolTip(
        tab.tr("Se attivo, le camere rappresentano proposte alternative a scelta dell'ospite (Proposta 1, Proposta 2...) anziché sommarsi.")
    )
    tab.rooms_container_layout = QVBoxLayout()
    tab.add_room_btn = QPushButton(tab.tr("Add Room"))
    tab.add_room_btn.setIcon(QIcon(resource_path("assets/icons/add.svg")))
    tab.add_room_btn.clicked.connect(lambda _checked=False: tab.add_room_row())

    room_layout = QVBoxLayout()
    room_layout.addWidget(tab.multi_option_check)
    room_layout.addLayout(tab.rooms_container_layout)
    room_layout.addWidget(tab.add_room_btn)
    tab.room_group.setLayout(room_layout)

    tab.meeting_group = QGroupBox(tab.tr("Sale Meeting / Meeting Rooms"))
    tab.meetings_container_layout = QVBoxLayout()
    tab.add_meeting_btn = QPushButton(tab.tr("Add Meeting Room / Aggiungi Sala"))
    tab.add_meeting_btn.setIcon(QIcon(resource_path("assets/icons/add.svg")))
    tab.add_meeting_btn.clicked.connect(lambda _checked=False: tab.add_meeting_row())

    meeting_layout = QVBoxLayout()
    meeting_layout.addLayout(tab.meetings_container_layout)
    meeting_layout.addWidget(tab.add_meeting_btn)
    tab.meeting_group.setLayout(meeting_layout)
    return tab.room_group, tab.meeting_group


def build_group_series_group(tab) -> QGroupBox:
    """Costruisce il contenitore `GroupSeriesPanel` per la gestione delle Serie di Gruppi (`build_group_series_group`).

    Args:
        tab: Istanza della scheda `GeneratorTab`.

    Returns:
        QGroupBox: Riquadro contenente il pannello Master-Detail della serie.
    """
    from features.quotes.ui.components.group_series_panel import GroupSeriesPanel

    tab.series_group_box = QGroupBox(tab.tr("Serie di Gruppi / Group Series"))
    series_layout = QVBoxLayout()
    series_layout.setContentsMargins(6, 8, 6, 6)
    tab.group_series_panel = GroupSeriesPanel(
        mode=tab.current_mode,
        on_change=tab._on_series_changed,
        on_insert_group_pms=tab.insert_series_group_into_pms,
        parent=tab.series_group_box,
    )
    series_layout.addWidget(tab.group_series_panel)
    tab.series_group_box.setLayout(series_layout)
    tab.series_group_box.setVisible(False)
    return tab.series_group_box


def build_conditions_and_payment_link_groups(tab) -> tuple[QGroupBox, QGroupBox]:
    """Costruisce e restituisce conditions e pagamento link gruppi (`build_conditions_and_payment_link_groups`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        tuple[QGroupBox, QGroupBox]: Collezione degli elementi estratti o elaborati.
    """
    tab.cond_group = QGroupBox(tab.tr("Booking Conditions"))
    cond_layout = QFormLayout()
    cond_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    cond_layout.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    tab.rate_plan_combo = QComboBox()
    tab.payment_combo = QComboBox()
    tab.payment_text_edit = QTextEdit()
    tab.payment_text_edit.setAcceptRichText(False)
    tab.payment_text_edit.setMinimumHeight(250)
    tab.payment_text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.payment_text_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.payment_text_edit.setPlaceholderText(
        tab.tr("Payment details text (auto-filled from settings, editable)...")
    )
    tab.caparra_spin = QDoubleSpinBox()
    tab.caparra_spin.setMaximum(100000.0)
    tab.caparra_spin.setDecimals(2)
    tab.caparra_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    tab.caparra_spin.setSuffix(" €")

    tab._lbl_rate_plan = QLabel(tab.tr("Rate Plan (Default):"))
    tab.rate_plan_combo.setToolTip(
        tab.tr("Piano tariffario predefinito applicato alle camere che non ne specificano uno personalizzato.")
    )
    tab._lbl_payment_method = QLabel(tab.tr("Payment Method:"))
    tab._lbl_payment_text = QLabel(tab.tr("Payment Text:"))
    tab._lbl_caparra = QLabel(tab.tr("Caparra Confirmatoria:"))

    cond_layout.addRow(tab._lbl_rate_plan, tab.rate_plan_combo)
    cond_layout.addRow(tab._lbl_payment_method, tab.payment_combo)
    cond_layout.addRow(tab._lbl_payment_text, tab.payment_text_edit)
    cond_layout.addRow(tab._lbl_caparra, tab.caparra_spin)
    tab.cond_group.setLayout(cond_layout)
    tab._set_caparra_visible(False)

    tab.payment_link_group = QGroupBox(tab.tr("Link di Pagamento Online"))
    tab.payment_link_group.setStyleSheet("font-weight: bold;")
    pl_main_layout = QVBoxLayout(tab.payment_link_group)
    pl_main_layout.setSpacing(8)

    tab.payment_link_check = QCheckBox(tab.tr("Includi Link di Pagamento nel Preventivo"))
    tab.payment_link_check.setStyleSheet("font-weight: bold; color: #0284c7;")
    pl_main_layout.addWidget(tab.payment_link_check)

    tab.payment_link_container = QWidget()
    pl_form = QFormLayout(tab.payment_link_container)
    pl_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    pl_form.setContentsMargins(0, 4, 0, 0)
    pl_form.setSpacing(6)

    amt_row = QHBoxLayout()
    tab.payment_link_target_combo = QComboBox()
    tab.payment_link_target_combo.addItem(tab.tr("Totale preventivo"), "total")
    tab.payment_link_target_combo.addItem(tab.tr("Caparra confirmatoria"), "caparra")
    tab.payment_link_target_combo.addItem(tab.tr("Importo personalizzato"), "custom")
    amt_row.addWidget(tab.payment_link_target_combo)

    tab.payment_link_amount_spin = QDoubleSpinBox()
    tab.payment_link_amount_spin.setRange(0.0, 100000.0)
    tab.payment_link_amount_spin.setDecimals(2)
    tab.payment_link_amount_spin.setSuffix(" €")
    amt_row.addWidget(tab.payment_link_amount_spin)
    pl_form.addRow(tab.tr("Importo Link:"), amt_row)

    tab.payment_link_ref_edit = QLineEdit()
    tab.payment_link_ref_edit.setPlaceholderText(tab.tr("es. Soggiorno in Deluxe dal ..."))
    pl_form.addRow(tab.tr("Riferimento Pagamento:"), tab.payment_link_ref_edit)

    tab.generate_payment_link_btn = QPushButton(tab.tr("Genera Link di Pagamento"))
    tab.generate_payment_link_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
    tab.generate_payment_link_btn.setStyleSheet(
        "background-color: #0284c7; color: #ffffff; font-weight: bold; padding: 7px 14px; border-radius: 4px;"
    )
    tab.generate_payment_link_btn.clicked.connect(tab._on_generate_payment_link_clicked)
    pl_form.addRow(tab.generate_payment_link_btn)

    tab.payment_link_worker_status_lbl = QLabel()
    tab.payment_link_worker_status_lbl.setStyleSheet("font-size: 11px; color: #0284c7; font-weight: normal;")
    tab.payment_link_worker_status_lbl.setWordWrap(True)
    pl_form.addRow(tab.payment_link_worker_status_lbl)

    tab.payment_link_url_edit = QLineEdit()
    tab.payment_link_url_edit.setPlaceholderText(tab.tr("Nessun link generato"))
    pl_form.addRow(tab.tr("URL Link:"), tab.payment_link_url_edit)

    tab.check_payment_status_btn = QPushButton(tab.tr("🔍 Verifica Pagamento"))
    tab.check_payment_status_btn.setStyleSheet(
        "padding: 6px 12px; font-weight: bold; color: #0284c7; background-color: #f0f9ff; border: 1px solid #bae6fd; border-radius: 4px;"
    )
    tab.check_payment_status_btn.setToolTip(tab.tr("Verifica se il cliente ha completato il pagamento online"))
    tab.check_payment_status_btn.clicked.connect(tab._on_check_payment_status_clicked)
    pl_form.addRow(tab.check_payment_status_btn)

    tab.copy_payment_link_btn = QPushButton(tab.tr("📋 Copia Link"))
    tab.copy_payment_link_btn.setStyleSheet("padding: 6px 12px; font-weight: 500; border-radius: 4px;")
    tab.copy_payment_link_btn.clicked.connect(tab._on_copy_payment_link_clicked)
    pl_form.addRow(tab.copy_payment_link_btn)

    tab.clear_payment_link_btn = QPushButton(tab.tr("🗑️ Rimuovi Link"))
    tab.clear_payment_link_btn.setStyleSheet("padding: 6px 12px; font-weight: 500; border-radius: 4px;")
    tab.clear_payment_link_btn.clicked.connect(tab._on_clear_payment_link_clicked)
    pl_form.addRow(tab.clear_payment_link_btn)

    pl_main_layout.addWidget(tab.payment_link_container)
    tab.payment_link_container.setVisible(False)
    return tab.cond_group, tab.payment_link_group


def build_discount_and_expiration_groups(tab) -> tuple[QGroupBox, QGroupBox]:
    """Costruisce e restituisce sconto e scadenza gruppi (`build_discount_and_expiration_groups`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        tuple[QGroupBox, QGroupBox]: Collezione degli elementi estratti o elaborati.
    """
    tab.disc_group = QGroupBox(tab.tr("Discounts"))
    disc_layout = QFormLayout()
    disc_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    disc_layout.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    tab.disc_type = QComboBox()
    tab.disc_type.addItems(["NONE", "FIXED", "PERCENTAGE"])
    tab.disc_amount = QDoubleSpinBox()
    tab.disc_amount.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    tab.disc_amount.setMaximum(100000)
    tab.disc_reason = QLineEdit()

    tab._lbl_disc_type = QLabel(tab.tr("Type:"))
    tab._lbl_disc_amount = QLabel(tab.tr("Amount:"))
    tab._lbl_disc_reason = QLabel(tab.tr("Reason:"))
    disc_layout.addRow(tab._lbl_disc_type, tab.disc_type)
    disc_layout.addRow(tab._lbl_disc_amount, tab.disc_amount)
    disc_layout.addRow(tab._lbl_disc_reason, tab.disc_reason)
    tab.disc_group.setLayout(disc_layout)

    exp_group = QGroupBox(tab.tr("Offer Validity / Scadenza Offerta"))
    exp_group.setCheckable(True)
    exp_group.setChecked(True)
    tab.exp_group = exp_group

    exp_layout = QVBoxLayout()
    date_time_layout = QHBoxLayout()
    date_time_layout.setSpacing(6)

    tab.exp_date = QDateEdit()
    tab.exp_date.setCalendarPopup(True)
    tab.exp_date.setDisplayFormat("dd/MM/yyyy")
    tab.exp_date.setDate(QDate.currentDate())
    tab.exp_date.setMaximumWidth(130)
    tab.exp_date.setToolTip(tab.tr("Data di Scadenza"))

    tab.exp_time = QTimeEdit()
    tab.exp_time.setDisplayFormat("HH:mm")
    tab.exp_time.setTime(QTime(23, 59))
    tab.exp_time.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
    tab.exp_time.setMaximumWidth(85)
    tab.exp_time.setToolTip(tab.tr("Ora di Scadenza (frecce o digitazione)"))

    tab.exp_datetime = QDateTimeEdit()
    tab.exp_datetime.setDisplayFormat("dd/MM/yyyy HH:mm")
    tab.exp_datetime.setDateTime(QDateTime(tab.exp_date.date(), tab.exp_time.time()))

    date_time_layout.addWidget(tab.exp_date)
    date_time_layout.addWidget(tab.exp_time)
    date_time_layout.addStretch()
    exp_layout.addLayout(date_time_layout)
    exp_group.setLayout(exp_layout)
    return tab.disc_group, exp_group


def build_supplements_sections_and_ending_groups(tab) -> tuple[QGroupBox, QGroupBox, QGroupBox]:
    """Costruisce e restituisce supplementi sezioni documento e chiusura documento gruppi (`build_supplements_sections_and_ending_groups`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        tuple[QGroupBox, QGroupBox, QGroupBox]: Collezione degli elementi estratti o elaborati.
    """
    tab.supp_group = QGroupBox(tab.tr("Supplementi & Addebiti POS"))
    supp_main_layout = QVBoxLayout(tab.supp_group)
    supp_main_layout.setContentsMargins(8, 8, 8, 8)
    supp_main_layout.setSpacing(6)

    tab.supp_bar = QVBoxLayout()
    tab.supp_bar.setSpacing(6)

    supp_bar_row1 = QHBoxLayout()
    supp_bar_row1.setSpacing(6)
    tab.supp_selector_combo = QComboBox()
    tab.supp_selector_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    tab.supp_selector_combo.setStyleSheet(
        "QComboBox { padding: 4px 8px; border: 1px solid #CBD5E1; border-radius: 4px; background-color: #FFFFFF; font-size: 11px; }"
    )
    tab.add_supp_btn = QPushButton(tab.tr("➕ Aggiungi"))
    tab.add_supp_btn.setStyleSheet(
        "QPushButton { background-color: #F1F5F9; color: #1E293B; font-weight: bold; border: 1px solid #CBD5E1; border-radius: 4px; padding: 4px 12px; font-size: 11px; }"
        "QPushButton:hover { background-color: #E2E8F0; border-color: #94A3B8; }"
    )
    tab.add_supp_btn.clicked.connect(tab.add_selected_supplement)
    supp_bar_row1.addWidget(tab.supp_selector_combo, 1)
    supp_bar_row1.addWidget(tab.add_supp_btn)

    supp_bar_row2 = QHBoxLayout()
    supp_bar_row2.setSpacing(6)
    tab.add_pos_btn = QPushButton(tab.tr("🏪 Da POS PMS"))
    tab.add_pos_btn.setToolTip(tab.tr("Scegli un articolo dal catalogo POS TeamSystem (diviso per reparti/IVA)"))
    tab.add_pos_btn.setStyleSheet(
        "QPushButton { background-color: #EDE9FE; color: #5B21B6; font-weight: bold; border: 1px solid #C4B5FD; border-radius: 4px; padding: 4px 10px; font-size: 11px; }"
        "QPushButton:hover { background-color: #DDD6FE; border-color: #A78BFA; }"
    )
    tab.add_pos_btn.clicked.connect(lambda: tab.open_pos_picker_dialog(start_generic=False))

    tab.add_generic_pos_btn = QPushButton(tab.tr("✏️ Generico"))
    tab.add_generic_pos_btn.setToolTip(tab.tr("Inserisci un addebito personalizzato 'on-the-spot' con reparto e cadenza a scelta"))
    tab.add_generic_pos_btn.setStyleSheet(
        "QPushButton { background-color: #E0F2FE; color: #0369A1; font-weight: bold; border: 1px solid #BAE6FD; border-radius: 4px; padding: 4px 10px; font-size: 11px; }"
        "QPushButton:hover { background-color: #BAE6FD; border-color: #7DD3FC; }"
    )
    tab.add_generic_pos_btn.clicked.connect(lambda: tab.open_pos_picker_dialog(start_generic=True))

    supp_bar_row2.addWidget(tab.add_pos_btn)
    supp_bar_row2.addWidget(tab.add_generic_pos_btn)
    supp_bar_row2.addStretch()

    tab.supp_bar.addLayout(supp_bar_row1)
    tab.supp_bar.addLayout(supp_bar_row2)
    supp_main_layout.addLayout(tab.supp_bar)

    tab.supp_empty_lbl = QLabel(tab.tr("Nessun supplemento selezionato."))
    tab.supp_empty_lbl.setStyleSheet(
        "font-size: 11px; color: #94A3B8; font-style: italic; padding: 2px 4px;"
    )
    supp_main_layout.addWidget(tab.supp_empty_lbl)

    tab.supp_layout = QVBoxLayout()
    tab.supp_layout.setSpacing(8)
    supp_main_layout.addLayout(tab.supp_layout)

    tab.sec_group = QGroupBox(tab.tr("Template Sections (Clauses)"))
    sec_main_layout = QVBoxLayout()
    tab.sec_hint_lbl = QLabel(tab.tr("💡 Trascina con il mouse (Drag & Drop) per riordinare le sezioni"))
    tab.sec_hint_lbl.setStyleSheet("font-size: 11px; color: #64748B; font-style: italic; margin-bottom: 2px;")
    sec_main_layout.addWidget(tab.sec_hint_lbl)
    tab.sec_layout = QVBoxLayout()
    sec_main_layout.addLayout(tab.sec_layout)

    tab.save_sec_order_btn = QPushButton(tab.tr("Save Default Order"))
    tab.save_sec_order_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
    tab.save_sec_order_btn.clicked.connect(tab.save_default_section_order)
    sec_main_layout.addWidget(tab.save_sec_order_btn)
    tab.sec_group.setLayout(sec_main_layout)

    tab.ending_group = QGroupBox(tab.tr("Document Ending / Chiusura"))
    ending_layout = QFormLayout()
    ending_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
    ending_layout.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

    tab.ending_combo = QComboBox()
    tab.ending_text_edit = QTextEdit()
    tab.ending_text_edit.setAcceptRichText(False)
    tab.ending_text_edit.setMinimumHeight(250)
    tab.ending_text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.ending_text_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    tab.ending_text_edit.setPlaceholderText(
        tab.tr("Closing paragraph (auto-filled from selected ending, editable)...")
    )
    tab._lbl_ending_preset = QLabel(tab.tr("Ending Preset:"))
    tab._lbl_ending_text = QLabel(tab.tr("Ending Text:"))
    ending_layout.addRow(tab._lbl_ending_preset, tab.ending_combo)
    ending_layout.addRow(tab._lbl_ending_text, tab.ending_text_edit)
    tab.ending_group.setLayout(ending_layout)

    return tab.supp_group, tab.sec_group, tab.ending_group


def build_preview_panel(tab) -> QWidget:
    """Costruisce e restituisce anteprima pannello (`build_preview_panel`) (del modulo Preventivi e Conferme).

    Args:
        tab: Parametro relativo a scheda UI (`tab`).

    Returns:
        QWidget: Istanza di `QWidget` risultante dall'esecuzione.
    """
    right_container = QWidget()
    right_layout = QVBoxLayout()
    right_layout.setContentsMargins(0, 0, 0, 0)

    copy_buttons_layout = QHBoxLayout()

    tab.send_email_btn = QPushButton(tab.tr("Send by Email"))
    tab.send_email_btn.setIcon(QIcon(resource_path("assets/icons/email.svg")))
    tab.send_email_btn.setStyleSheet(
        "background-color: #0284c7; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
    )
    tab.send_email_btn.clicked.connect(tab.send_preview_to_email)
    copy_buttons_layout.addWidget(tab.send_email_btn)
    tab.copy_email_btn = tab.send_email_btn

    tab.send_wa_btn = QPushButton(tab.tr("Send To WhatsApp"))
    tab.send_wa_btn.setIcon(QIcon(resource_path("assets/icons/whatsapp.svg")))
    tab.send_wa_btn.setStyleSheet(
        "background-color: #25D366; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
    )
    tab.send_wa_btn.clicked.connect(tab.send_preview_to_whatsapp)
    copy_buttons_layout.addWidget(tab.send_wa_btn)
    tab.copy_wa_btn = tab.send_wa_btn

    tab.export_excel_btn = QPushButton(tab.tr("📊 Esporta Excel (.xlsx)"))
    tab.export_excel_btn.setStyleSheet(
        "background-color: #0f766e; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
    )
    tab.export_excel_btn.setToolTip(
        tab.tr("Esporta la Serie di Gruppi in un file Excel (.xlsx) con Riepilogo e Dettaglio collegati da formule")
    )
    tab.export_excel_btn.clicked.connect(tab.export_series_excel)
    tab.export_excel_btn.setVisible(False)
    copy_buttons_layout.addWidget(tab.export_excel_btn)

    tab.insert_pms_btn = QPushButton(tab.tr("Inserisci in PMS"))
    tab.insert_pms_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
    tab.insert_pms_btn.setStyleSheet(
        "background-color: #7c3aed; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 4px 12px;"
    )
    tab.insert_pms_btn.clicked.connect(tab.insert_current_confirmation_into_pms)
    tab.insert_pms_btn.setVisible(False)
    copy_buttons_layout.addWidget(tab.insert_pms_btn)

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
    right_layout.addLayout(copy_buttons_layout)

    edit_toolbar_layout = QHBoxLayout()
    tab.preview_mode_lbl = QLabel(tab.tr("🟢 Sincronizzato con modulo"))
    tab.preview_mode_lbl.setStyleSheet("font-size: 11px; color: #16a34a; font-weight: bold;")
    edit_toolbar_layout.addWidget(tab.preview_mode_lbl)

    tab.format_bold_btn = QPushButton("B")
    tab.format_bold_btn.setStyleSheet("font-weight: bold; width: 28px; height: 26px; padding: 0;")
    tab.format_bold_btn.setToolTip(tab.tr("Grassetto (Ctrl+B)"))
    tab.format_bold_btn.clicked.connect(lambda: tab._exec_preview_command("bold"))
    tab.format_bold_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_bold_btn)

    tab.format_italic_btn = QPushButton("I")
    tab.format_italic_btn.setStyleSheet("font-style: italic; width: 28px; height: 26px; padding: 0;")
    tab.format_italic_btn.setToolTip(tab.tr("Corsivo (Ctrl+I)"))
    tab.format_italic_btn.clicked.connect(lambda: tab._exec_preview_command("italic"))
    tab.format_italic_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_italic_btn)

    tab.format_underline_btn = QPushButton("U")
    tab.format_underline_btn.setStyleSheet("text-decoration: underline; width: 28px; height: 26px; padding: 0;")
    tab.format_underline_btn.setToolTip(tab.tr("Sottolineato (Ctrl+U)"))
    tab.format_underline_btn.clicked.connect(lambda: tab._exec_preview_command("underline"))
    tab.format_underline_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_underline_btn)

    tab.format_list_btn = QPushButton("• Elenco")
    tab.format_list_btn.setStyleSheet("height: 26px; padding: 0 6px;")
    tab.format_list_btn.setToolTip(tab.tr("Elenco puntato"))
    tab.format_list_btn.clicked.connect(lambda: tab._exec_preview_command("insertUnorderedList"))
    tab.format_list_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_list_btn)

    tab.format_paste_btn = QPushButton(tab.tr("📋 Incolla"))
    tab.format_paste_btn.setStyleSheet("height: 26px; padding: 0 8px;")
    tab.format_paste_btn.setToolTip(tab.tr("Incolla testo dagli appunti (Ctrl+V)"))
    tab.format_paste_btn.clicked.connect(lambda: tab._paste_clipboard_into_preview())
    tab.format_paste_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.format_paste_btn)

    edit_toolbar_layout.addStretch()

    tab.edit_preview_btn = QPushButton(tab.tr("Modifica sul Posto"))
    tab.edit_preview_btn.setIcon(QIcon(resource_path("assets/icons/edit.svg")))
    tab.edit_preview_btn.setCheckable(True)
    tab.edit_preview_btn.setToolTip(
        tab.tr("Abilita la modifica libera e diretta del testo nell'anteprima (clicca nel testo per scrivere).")
    )
    tab.edit_preview_btn.setStyleSheet("padding: 4px 10px; font-weight: normal;")
    tab.edit_preview_btn.toggled.connect(tab._on_toggle_edit_preview)
    edit_toolbar_layout.addWidget(tab.edit_preview_btn)

    tab.reset_preview_btn = QPushButton(tab.tr("Ripristina da Modulo"))
    tab.reset_preview_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
    tab.reset_preview_btn.setToolTip(
        tab.tr("Annulla le modifiche manuali e rigenera l'anteprima dai dati del modulo.")
    )
    tab.reset_preview_btn.setStyleSheet("padding: 4px 10px; font-weight: normal;")
    tab.reset_preview_btn.clicked.connect(tab._on_reset_preview_from_form)
    tab.reset_preview_btn.setVisible(False)
    edit_toolbar_layout.addWidget(tab.reset_preview_btn)

    right_layout.addLayout(edit_toolbar_layout)

    tab.right_panel = tab._create_web_view()
    tab.right_panel.setHtml("<h1>Live Preview</h1><p>Change data on the left to see preview.</p>")
    right_layout.addWidget(tab.right_panel)

    right_container.setLayout(right_layout)
    return right_container
