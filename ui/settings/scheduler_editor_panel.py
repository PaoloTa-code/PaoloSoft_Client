"""Modulo `ui/settings/scheduler_editor_panel.py` dedicato a scheduler editor pannello (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Any

from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)


def build_scheduler_widget_ui(
    owner: Any,
    weekday_choices: tuple[tuple[str, str], ...],
) -> None:
    """Costruisce e restituisce scheduler widget grafico interfaccia utente (UI) (`build_scheduler_widget_ui`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        weekday_choices (tuple[tuple[str, str], ...]): Parametro relativo a giorno della settimana choices (`weekday_choices`).
    """
    outer = QVBoxLayout(owner)
    outer.setContentsMargins(0, 0, 0, 0)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QScrollArea.Shape.NoFrame)
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(16, 16, 16, 16)
    layout.setSpacing(12)

    _build_header_and_banner(owner, layout)
    _build_tasks_table(owner, layout)
    _build_task_editor_group(owner, layout, weekday_choices)
    _build_system_defaults_group(owner, layout)
    _build_dispatches_group(owner, layout)

    layout.addStretch(1)
    scroll.setWidget(container)
    outer.addWidget(scroll)


def _build_header_and_banner(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce e restituisce intestazione e banner (`_build_header_and_banner`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        layout (QVBoxLayout): Parametro relativo a allestimento / layout (`layout`).
    """
    hdr_row = QHBoxLayout()
    owner.title_lbl = QLabel(owner.tr("Pianificazione Automatica (Windows Task Scheduler)"))
    owner.title_lbl.setStyleSheet("font-size: 14px; font-weight: bold; color: #0f172a;")
    hdr_row.addWidget(owner.title_lbl, 1)

    owner.refresh_btn = QPushButton(owner.tr("🔄 Aggiorna Stato Windows"))
    owner.refresh_btn.clicked.connect(owner.load_data)
    hdr_row.addWidget(owner.refresh_btn)

    from ui.button_styles import apply_button_style

    owner.server_scheduler_toggle_btn = QPushButton(owner.tr("▶ Attiva Scheduler Server"))
    apply_button_style(owner.server_scheduler_toggle_btn, "#16a34a", padding_v=6, padding_h=12, radius=4)
    owner.server_scheduler_toggle_btn.clicked.connect(owner._on_toggle_server_scheduler)
    owner.server_scheduler_toggle_btn.setVisible(False)
    hdr_row.addWidget(owner.server_scheduler_toggle_btn)

    owner.export_all_btn = QPushButton(owner.tr("📦 Esporta Tutti XML..."))
    owner.export_all_btn.clicked.connect(owner._on_export_all_xml)
    hdr_row.addWidget(owner.export_all_btn)

    owner.register_all_btn = QPushButton(owner.tr("⚡ Registra Tutti su Windows"))
    apply_button_style(owner.register_all_btn, "#0284c7", padding_v=6, padding_h=12, radius=4)
    owner.register_all_btn.clicked.connect(owner._on_register_all)
    hdr_row.addWidget(owner.register_all_btn)
    layout.addLayout(hdr_row)

    info_lbl = QLabel(
        owner.tr(
            "Configura qui le operazioni automatiche (es. Report Colazioni ogni giorno alle 05:00 e "
            "Controllo Scadenza Opzioni PMS ogni 10 minuti). Puoi scegliere canale (Email, WhatsApp o entrambi), "
            "impostare destinatari dedicati al singolo task e attivare l'invio solo in caso di modifiche."
        )
    )
    info_lbl.setWordWrap(True)
    info_lbl.setStyleSheet("color: #475569; font-size: 11px;")
    layout.addWidget(info_lbl)

    owner.automation_banner = QFrame()
    owner.automation_banner.setStyleSheet(
        "QFrame { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px; }"
    )
    banner_lay = QHBoxLayout(owner.automation_banner)
    banner_lay.setContentsMargins(8, 4, 8, 4)
    banner_lay.setSpacing(12)

    owner.scheduler_engine_status_lbl = QLabel(owner.tr("Scheduler Server: verifica..."))
    owner.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #334155;")
    owner.scheduler_engine_status_lbl.setVisible(False)
    banner_lay.addWidget(owner.scheduler_engine_status_lbl)

    owner.desktop_status_lbl = QLabel(owner.tr("Desktop WhatsApp: verifica..."))
    owner.desktop_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #334155;")
    banner_lay.addWidget(owner.desktop_status_lbl)

    owner.outbox_status_lbl = QLabel(owner.tr("Coda WhatsApp (Outbox): 0 in attesa"))
    owner.outbox_status_lbl.setStyleSheet("border: none; font-weight: bold; color: #334155;")
    banner_lay.addWidget(owner.outbox_status_lbl, 1)

    owner.retry_outbox_btn = QPushButton(owner.tr("🔄 Riprova Coda WhatsApp Ora"))
    owner.retry_outbox_btn.clicked.connect(owner._on_retry_outbox_now)
    banner_lay.addWidget(owner.retry_outbox_btn)

    owner.diagnostics_btn = QPushButton(owner.tr("🩺 Diagnostica Automazione"))
    owner.diagnostics_btn.clicked.connect(owner._on_run_diagnostics)
    banner_lay.addWidget(owner.diagnostics_btn)
    layout.addWidget(owner.automation_banner)


def _build_tasks_table(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce e restituisce task schedulati tabella (`_build_tasks_table`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        layout (QVBoxLayout): Parametro relativo a allestimento / layout (`layout`).
    """
    owner.tasks_table = QTableWidget(0, 6)
    owner.tasks_table.setHorizontalHeaderLabels(
        [
            owner.tr("Operazione"),
            owner.tr("Pianificazione"),
            owner.tr("Canale / Destinatari"),
            owner.tr("Stato Windows"),
            owner.tr("Prossima Esecuzione"),
            owner.tr("Ultimo Risultato"),
        ]
    )
    owner.tasks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    owner.tasks_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    owner.tasks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    owner.tasks_table.verticalHeader().setVisible(False)
    owner.tasks_table.setMinimumHeight(185)
    header = owner.tasks_table.horizontalHeader()
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
    header.resizeSection(2, 210)
    header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
    owner.tasks_table.itemSelectionChanged.connect(owner._on_table_selection_changed)
    layout.addWidget(owner.tasks_table)


def _build_task_editor_group(
    owner: Any,
    layout: QVBoxLayout,
    weekday_choices: tuple[tuple[str, str], ...],
) -> None:
    """Costruisce e restituisce task asincrono / schedulato editor gruppo (`_build_task_editor_group`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        layout (QVBoxLayout): Parametro relativo a allestimento / layout (`layout`).
        weekday_choices (tuple[tuple[str, str], ...]): Parametro relativo a giorno della settimana choices (`weekday_choices`).
    """
    owner.editor_group = QGroupBox(owner.tr("Configurazione Task Selezionato"))
    owner.editor_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
    ed_layout = QVBoxLayout(owner.editor_group)
    ed_layout.setSpacing(10)

    owner.task_desc_lbl = QLabel("")
    owner.task_desc_lbl.setWordWrap(True)
    owner.task_desc_lbl.setStyleSheet("font-weight: normal; color: #334155;")
    ed_layout.addWidget(owner.task_desc_lbl)

    _build_schedule_form(owner, ed_layout, weekday_choices)
    _build_job_options_stack(owner, ed_layout)
    _build_delivery_override_group(owner, ed_layout)
    _build_cli_preview_and_actions(owner, ed_layout)

    layout.addWidget(owner.editor_group)


def _build_schedule_form(
    owner: Any,
    ed_layout: QVBoxLayout,
    weekday_choices: tuple[tuple[str, str], ...],
) -> None:
    """Costruisce e restituisce pianificazione modulo UI (`_build_schedule_form`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        ed_layout (QVBoxLayout): Parametro relativo a ed allestimento / layout (`ed_layout`).
        weekday_choices (tuple[tuple[str, str], ...]): Parametro relativo a giorno della settimana choices (`weekday_choices`).
    """
    form = QFormLayout()
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(8)

    owner.task_name_lbl = QLineEdit()
    owner.task_name_lbl.setReadOnly(True)
    owner.task_name_lbl.setStyleSheet("background-color: #f8fafc; color: #475569;")
    form.addRow(owner.tr("Nome Task Windows:"), owner.task_name_lbl)

    trig_row = QHBoxLayout()
    owner.trigger_kind_combo = QComboBox()
    owner.trigger_kind_combo.addItem(owner.tr("Ogni giorno (orario fisso)"), "daily")
    owner.trigger_kind_combo.addItem(owner.tr("Ripetizione ogni N minuti"), "interval")
    owner.trigger_kind_combo.addItem(owner.tr("Settimanale (giorno e ora)"), "weekly")
    owner.trigger_kind_combo.addItem(owner.tr("Mensile (giorno del mese e ora)"), "monthly")
    owner.trigger_kind_combo.currentIndexChanged.connect(owner._on_trigger_kind_changed)
    trig_row.addWidget(owner.trigger_kind_combo)

    owner.weekday_combo = QComboBox()
    for eng_day, it_day in weekday_choices:
        owner.weekday_combo.addItem(it_day, eng_day)
    owner.weekday_combo.currentIndexChanged.connect(owner._update_cli_preview)
    trig_row.addWidget(owner.weekday_combo)

    owner.day_of_month_spin = QSpinBox()
    owner.day_of_month_spin.setRange(1, 31)
    owner.day_of_month_spin.setValue(1)
    owner.day_of_month_spin.setPrefix(owner.tr("Giorno "))
    owner.day_of_month_spin.valueChanged.connect(owner._update_cli_preview)
    trig_row.addWidget(owner.day_of_month_spin)

    owner.time_edit = QTimeEdit()
    owner.time_edit.setDisplayFormat("HH:mm")
    owner.time_edit.timeChanged.connect(owner._update_cli_preview)
    trig_row.addWidget(owner.time_edit)

    owner.interval_spin = QSpinBox()
    owner.interval_spin.setRange(1, 1440)
    owner.interval_spin.setSuffix(owner.tr(" min"))
    owner.interval_spin.valueChanged.connect(owner._update_cli_preview)
    trig_row.addWidget(owner.interval_spin)
    trig_row.addStretch(1)
    form.addRow(owner.tr("Frequenza:"), trig_row)

    flags_row = QHBoxLayout()
    owner.enabled_chk = QCheckBox(owner.tr("Abilitato"))
    owner.enabled_chk.stateChanged.connect(owner._update_cli_preview)
    owner.s4u_chk = QCheckBox(owner.tr("Esegui anche senza utente connesso (S4U)"))
    owner.s4u_chk.stateChanged.connect(owner._on_delivery_controls_changed)
    flags_row.addWidget(owner.enabled_chk)
    flags_row.addWidget(owner.s4u_chk)
    flags_row.addStretch(1)
    form.addRow(owner.tr("Opzioni Esecuzione:"), flags_row)
    ed_layout.addLayout(form)


def _build_job_options_stack(owner: Any, ed_layout: QVBoxLayout) -> None:
    """Costruisce e restituisce job schedulato opzioni pila di widget (`_build_job_options_stack`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        ed_layout (QVBoxLayout): Parametro relativo a ed allestimento / layout (`ed_layout`).
    """
    owner.job_options_stack = QStackedWidget()

    # Page 0: breakfast.send_daily
    bf_daily_w = QWidget()
    bf_daily_form = QFormLayout(bf_daily_w)
    bf_daily_form.setContentsMargins(0, 4, 0, 4)
    owner.bf_for_day_combo = QComboBox()
    owner.bf_for_day_combo.addItem(owner.tr("Colazioni di OGGI (es. esecuzione alle 05:00)"), "today")
    owner.bf_for_day_combo.addItem(owner.tr("Colazioni di DOMANI (es. esecuzione serale)"), "tomorrow")
    owner.bf_for_day_combo.currentIndexChanged.connect(owner._update_cli_preview)
    owner.bf_update_excel_chk = QCheckBox(owner.tr("Aggiorna automaticamente il foglio Excel settimanale"))
    owner.bf_update_excel_chk.stateChanged.connect(owner._update_cli_preview)
    owner.bf_auto_print_chk = QCheckBox(owner.tr("Stampa automaticamente il PDF in caso di variazioni"))
    owner.bf_auto_print_chk.stateChanged.connect(owner._on_delivery_controls_changed)
    owner.bf_printer_name_edit = QLineEdit()
    owner.bf_printer_name_edit.setPlaceholderText(owner.tr("[Vuoto = stampante predefinita Windows]"))
    owner.bf_printer_name_edit.textChanged.connect(owner._update_cli_preview)
    bf_daily_form.addRow(owner.tr("Giorno servizio:"), owner.bf_for_day_combo)
    bf_daily_form.addRow(owner.tr("Excel Settimanale:"), owner.bf_update_excel_chk)
    bf_daily_form.addRow(owner.tr("Stampa Automatica:"), owner.bf_auto_print_chk)
    bf_daily_form.addRow(owner.tr("Stampante (opzionale):"), owner.bf_printer_name_edit)
    owner.job_options_stack.addWidget(bf_daily_w)

    # Page 1: options.check_expired
    opt_w = QWidget()
    opt_form = QFormLayout(opt_w)
    opt_form.setContentsMargins(0, 4, 0, 4)
    owner.opt_notify_chk = QCheckBox(
        owner.tr("Invia automaticamente notifica di rilascio al cliente (Email/WhatsApp)")
    )
    owner.opt_notify_chk.stateChanged.connect(owner._update_cli_preview)
    owner.opt_report_only_activity_chk = QCheckBox(
        owner.tr("Invia report di stato solo se ci sono opzioni scadute o errori")
    )
    owner.opt_report_only_activity_chk.stateChanged.connect(owner._update_cli_preview)
    opt_form.addRow(owner.tr("Notifiche Rilascio:"), owner.opt_notify_chk)
    opt_form.addRow(owner.tr("Report di Sistema:"), owner.opt_report_only_activity_chk)
    owner.job_options_stack.addWidget(opt_w)

    # Page 2: housekeeping.send_daily
    hk_w = QWidget()
    hk_form = QFormLayout(hk_w)
    hk_form.setContentsMargins(0, 4, 0, 4)
    owner.hk_for_day_combo = QComboBox()
    owner.hk_for_day_combo.addItem(owner.tr("Situazione di DOMANI (es. invio serale alle 18:30)"), "tomorrow")
    owner.hk_for_day_combo.addItem(owner.tr("Situazione di OGGI (es. invio mattutino)"), "today")
    owner.hk_for_day_combo.currentIndexChanged.connect(owner._update_cli_preview)
    owner.hk_maint_chk = QCheckBox(owner.tr("Includi camere in manutenzione nel report"))
    owner.hk_maint_chk.stateChanged.connect(owner._update_cli_preview)
    hk_form.addRow(owner.tr("Giorno servizio:"), owner.hk_for_day_combo)
    hk_form.addRow(owner.tr("Manutenzioni:"), owner.hk_maint_chk)
    owner.job_options_stack.addWidget(hk_w)

    # Page 3: breakfast.send_weekly
    bf_wk_w = QWidget()
    bf_wk_layout = QVBoxLayout(bf_wk_w)
    bf_wk_layout.setContentsMargins(0, 4, 0, 4)
    bf_wk_info = QLabel(
        owner.tr(
            "Genera l'immagine PNG del riepilogo settimanale, archivia l'Excel e invia il riepilogo di chiusura."
        )
    )
    bf_wk_info.setWordWrap(True)
    bf_wk_info.setStyleSheet("font-weight: normal; color: #475569; font-size: 11px;")
    bf_wk_layout.addWidget(bf_wk_info)
    owner.job_options_stack.addWidget(bf_wk_w)

    # Page 4: db.backup
    db_w = QWidget()
    db_form = QFormLayout(db_w)
    db_form.setContentsMargins(0, 4, 0, 4)
    owner.db_retention_spin = QSpinBox()
    owner.db_retention_spin.setRange(1, 3650)
    owner.db_retention_spin.setSuffix(owner.tr(" giorni"))
    owner.db_retention_spin.valueChanged.connect(owner._update_cli_preview)
    owner.db_output_dir_edit = QLineEdit()
    owner.db_output_dir_edit.setPlaceholderText(owner.tr("[Cartella predefinita: data/backup/]"))
    owner.db_output_dir_edit.textChanged.connect(owner._update_cli_preview)
    db_form.addRow(owner.tr("Conservazione Backup:"), owner.db_retention_spin)
    db_form.addRow(owner.tr("Cartella Output:"), owner.db_output_dir_edit)
    owner.job_options_stack.addWidget(db_w)

    # Page 5: breakfast.send_forecast
    bf_fc_w = QWidget()
    bf_fc_form = QFormLayout(bf_fc_w)
    bf_fc_form.setContentsMargins(0, 4, 0, 4)
    owner.fc_start_day_combo = QComboBox()
    owner.fc_start_day_combo.addItem(owner.tr("Prossimi giorni a partire da DOMANI"), "tomorrow")
    owner.fc_start_day_combo.addItem(owner.tr("Prossimi giorni a partire da OGGI"), "today")
    owner.fc_start_day_combo.currentIndexChanged.connect(owner._update_cli_preview)
    owner.fc_days_spin = QSpinBox()
    owner.fc_days_spin.setRange(1, 14)
    owner.fc_days_spin.setValue(7)
    owner.fc_days_spin.setSuffix(owner.tr(" giorni"))
    owner.fc_days_spin.valueChanged.connect(owner._update_cli_preview)
    owner.fc_auto_print_chk = QCheckBox(owner.tr("Stampa automaticamente il PDF del Forecast"))
    owner.fc_auto_print_chk.stateChanged.connect(owner._on_delivery_controls_changed)
    owner.fc_printer_name_edit = QLineEdit()
    owner.fc_printer_name_edit.setPlaceholderText(owner.tr("[Vuoto = stampante predefinita Windows]"))
    owner.fc_printer_name_edit.textChanged.connect(owner._update_cli_preview)
    bf_fc_form.addRow(owner.tr("Data inizio Forecast:"), owner.fc_start_day_combo)
    bf_fc_form.addRow(owner.tr("Orizzonte Forecast:"), owner.fc_days_spin)
    bf_fc_form.addRow(owner.tr("Stampa Automatica:"), owner.fc_auto_print_chk)
    bf_fc_form.addRow(owner.tr("Stampante (opzionale):"), owner.fc_printer_name_edit)
    owner.job_options_stack.addWidget(bf_fc_w)

    # Page 6: night_audit.send_summary
    na_w = QWidget()
    na_form = QFormLayout(na_w)
    na_form.setContentsMargins(0, 4, 0, 4)

    na_range_row = QHBoxLayout()
    owner.na_range_preset_combo = QComboBox()
    owner.na_range_preset_combo.addItem(owner.tr("Ieri (giornata singola)"), "yesterday")
    owner.na_range_preset_combo.addItem(owner.tr("Oggi (giornata singola)"), "today")
    owner.na_range_preset_combo.addItem(owner.tr("Ultimi 7 giorni (fino a ieri)"), "last_7_days")
    owner.na_range_preset_combo.addItem(owner.tr("Settimana scorsa (Lun – Dom)"), "previous_week")
    owner.na_range_preset_combo.addItem(owner.tr("Mese corrente (dal 1° a ieri/oggi)"), "current_month")
    owner.na_range_preset_combo.addItem(owner.tr("Mese scorso (intero mese)"), "previous_month")
    owner.na_range_preset_combo.addItem(owner.tr("Ultimi N giorni personalizzati"), "last_n_days")
    owner.na_range_preset_combo.currentIndexChanged.connect(owner._on_na_range_preset_changed)
    na_range_row.addWidget(owner.na_range_preset_combo, 1)

    owner.na_last_n_days_spin = QSpinBox()
    owner.na_last_n_days_spin.setRange(1, 365)
    owner.na_last_n_days_spin.setValue(7)
    owner.na_last_n_days_spin.setSuffix(owner.tr(" giorni"))
    owner.na_last_n_days_spin.valueChanged.connect(owner._update_cli_preview)
    na_range_row.addWidget(owner.na_last_n_days_spin)
    na_form.addRow(owner.tr("Intervallo Report:"), na_range_row)

    na_depts_row = QHBoxLayout()
    owner.na_dept_checks = {}
    for dk, lbl in (
        ("bar", owner.tr("Bar")),
        ("restaurant", owner.tr("Ristorante")),
        ("pool_bar", owner.tr("Bar Piscina")),
        ("extra_breakfast", owner.tr("Colazioni Extra")),
    ):
        chk = QCheckBox(lbl)
        chk.setChecked(True)
        chk.stateChanged.connect(owner._update_cli_preview)
        owner.na_dept_checks[dk] = chk
        na_depts_row.addWidget(chk)
    na_depts_row.addStretch(1)
    na_form.addRow(owner.tr("Reparti inclusi:"), na_depts_row)

    owner.na_sync_from_pms_chk = QCheckBox(
        owner.tr("Sincronizza automaticamente dal PMS le giornate mancanti/aperte prima dell'invio (preserva spunte)")
    )
    owner.na_sync_from_pms_chk.setChecked(True)
    owner.na_sync_from_pms_chk.stateChanged.connect(owner._update_cli_preview)
    na_form.addRow(owner.tr("Aggiornamento PMS:"), owner.na_sync_from_pms_chk)
    owner.job_options_stack.addWidget(na_w)

    # Page 7: credits_audit.send_summary
    ca_w = QWidget()
    ca_form = QFormLayout(ca_w)
    ca_form.setContentsMargins(0, 4, 0, 4)

    ca_range_row = QHBoxLayout()
    owner.ca_range_preset_combo = QComboBox()
    owner.ca_range_preset_combo.addItem(owner.tr("Ieri (giornata singola)"), "yesterday")
    owner.ca_range_preset_combo.addItem(owner.tr("Oggi (giornata singola)"), "today")
    owner.ca_range_preset_combo.addItem(owner.tr("Ultimi 7 giorni (fino a ieri)"), "last_7_days")
    owner.ca_range_preset_combo.addItem(owner.tr("Settimana scorsa (Lun – Dom)"), "previous_week")
    owner.ca_range_preset_combo.addItem(owner.tr("Mese corrente (dal 1° a ieri/oggi)"), "current_month")
    owner.ca_range_preset_combo.addItem(owner.tr("Mese scorso (intero mese)"), "previous_month")
    owner.ca_range_preset_combo.addItem(owner.tr("Ultimi N giorni personalizzati"), "last_n_days")
    owner.ca_range_preset_combo.currentIndexChanged.connect(owner._on_ca_range_preset_changed)
    ca_range_row.addWidget(owner.ca_range_preset_combo, 1)

    owner.ca_last_n_days_spin = QSpinBox()
    owner.ca_last_n_days_spin.setRange(1, 365)
    owner.ca_last_n_days_spin.setValue(7)
    owner.ca_last_n_days_spin.setSuffix(owner.tr(" giorni"))
    owner.ca_last_n_days_spin.valueChanged.connect(owner._update_cli_preview)
    ca_range_row.addWidget(owner.ca_last_n_days_spin)
    ca_form.addRow(owner.tr("Intervallo Report:"), ca_range_row)

    ca_groups_row = QHBoxLayout()
    owner.ca_group_checks = {}
    for gk, lbl, default_on in (
        ("cards_pos", owner.tr("Carte & POS"), True),
        ("bank_transfer", owner.tr("Bonifici"), False),
        ("cash", owner.tr("Contanti"), False),
        ("other", owner.tr("Altri"), True),
    ):
        chk = QCheckBox(lbl)
        chk.setChecked(default_on)
        chk.stateChanged.connect(owner._update_cli_preview)
        owner.ca_group_checks[gk] = chk
        ca_groups_row.addWidget(chk)
    ca_groups_row.addStretch(1)
    ca_form.addRow(owner.tr("Gruppi inclusi:"), ca_groups_row)

    owner.ca_sync_from_pms_chk = QCheckBox(
        owner.tr("Sincronizza automaticamente dal PMS le giornate mancanti/aperte prima dell'invio (preserva spunte)")
    )
    owner.ca_sync_from_pms_chk.setChecked(True)
    owner.ca_sync_from_pms_chk.stateChanged.connect(owner._update_cli_preview)
    ca_form.addRow(owner.tr("Aggiornamento PMS:"), owner.ca_sync_from_pms_chk)
    owner.job_options_stack.addWidget(ca_w)

    ed_layout.addWidget(owner.job_options_stack)


def _build_delivery_override_group(owner: Any, ed_layout: QVBoxLayout) -> None:
    """Costruisce e restituisce recapito sovrascrittura gruppo (`_build_delivery_override_group`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        ed_layout (QVBoxLayout): Parametro relativo a ed allestimento / layout (`ed_layout`).
    """
    owner.delivery_group = QGroupBox(owner.tr("Invio Report (Canale e Override Destinatari per questo Task)"))
    owner.delivery_group.setStyleSheet(
        "QGroupBox { font-weight: bold; font-size: 11px; color: #1e293b; background-color: #f8fafc; "
        "border: 1px solid #cbd5e1; border-radius: 6px; margin-top: 6px; padding-top: 10px; }"
    )
    del_layout = QVBoxLayout(owner.delivery_group)
    del_layout.setSpacing(6)

    owner.delivery_defaults_info_lbl = QLabel("")
    owner.delivery_defaults_info_lbl.setWordWrap(True)
    owner.delivery_defaults_info_lbl.setStyleSheet("font-weight: normal; color: #334155; font-size: 11px;")
    del_layout.addWidget(owner.delivery_defaults_info_lbl)

    del_form = QFormLayout()
    del_form.setHorizontalSpacing(14)
    del_form.setVerticalSpacing(6)

    owner.delivery_channel_combo = QComboBox()
    owner.delivery_channel_combo.currentIndexChanged.connect(owner._on_delivery_controls_changed)
    del_form.addRow(owner.tr("Canale di Invio:"), owner.delivery_channel_combo)

    owner.override_email_edit = QLineEdit()
    owner.override_email_edit.setToolTip(
        owner.tr(
            "Lascia vuoto per inviare ai destinatari email predefiniti. "
            "Inserisci uno o più indirizzi separati da virgola o punto e virgola per sovrascriverli solo per questo task."
        )
    )
    owner.override_email_edit.textChanged.connect(owner._update_cli_preview)
    del_form.addRow(owner.tr("Override Email:"), owner.override_email_edit)

    owner.override_whatsapp_edit = QLineEdit()
    owner.override_whatsapp_edit.setPlaceholderText(
        "+39 333 1111111, +39 334 2222222, +39 335 3333333 (nessun limite)"
    )
    owner.override_whatsapp_edit.setToolTip(
        owner.tr(
            "Lascia vuoto per inviare ai numeri WhatsApp predefiniti. "
            "Inserisci 1, 2, 3 o più numeri (es. +39 333 1111111, +39 334 2222222, +39 335 3333333) "
            "separati da virgola o punto e virgola solo per questo task."
        )
    )
    owner.override_whatsapp_edit.textChanged.connect(owner._update_cli_preview)
    del_form.addRow(owner.tr("Override WhatsApp:"), owner.override_whatsapp_edit)

    owner.only_if_changed_chk = QCheckBox(
        owner.tr("Invia solo se il report è cambiato dall'ultimo invio (manuale o schedulato)")
    )
    owner.only_if_changed_chk.setToolTip(
        owner.tr(
            "Confronta il contenuto attuale del report con l'ultimo invio registrato (manuale o pianificato) "
            "per la stessa data servizio: se identico, salta l'invio."
        )
    )
    owner.only_if_changed_chk.stateChanged.connect(owner._update_cli_preview)
    del_form.addRow(owner.tr("Filtro Modifiche:"), owner.only_if_changed_chk)
    del_layout.addLayout(del_form)

    owner.last_dispatch_lbl = QLabel("")
    owner.last_dispatch_lbl.setWordWrap(True)
    owner.last_dispatch_lbl.setStyleSheet("font-weight: normal; color: #0369a1; font-size: 11px;")
    del_layout.addWidget(owner.last_dispatch_lbl)

    owner.whatsapp_s4u_warning_lbl = QLabel(
        owner.tr(
            "⚠️ Attenzione: WhatsApp Desktop e la stampa automatica PDF richiedono una sessione utente desktop attiva "
            "(disattiva l'opzione S4U oppure mantieni attivo il servizio nella sessione interattiva)."
        )
    )
    owner.whatsapp_s4u_warning_lbl.setWordWrap(True)
    owner.whatsapp_s4u_warning_lbl.setStyleSheet(
        "font-weight: normal; color: #92400e; background-color: #fef3c7; "
        "border: 1px solid #f59e0b; border-radius: 4px; padding: 6px 8px; font-size: 11px;"
    )
    owner.whatsapp_s4u_warning_lbl.setVisible(False)
    del_layout.addWidget(owner.whatsapp_s4u_warning_lbl)
    ed_layout.addWidget(owner.delivery_group)


def _build_cli_preview_and_actions(owner: Any, ed_layout: QVBoxLayout) -> None:
    """Costruisce e restituisce CLI anteprima e actions (`_build_cli_preview_and_actions`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        ed_layout (QVBoxLayout): Parametro relativo a ed allestimento / layout (`ed_layout`).
    """
    cli_row = QHBoxLayout()
    cli_lbl = QLabel(owner.tr("Comando CLI:"))
    cli_lbl.setStyleSheet("font-weight: bold;")
    owner.cli_preview_edit = QLineEdit()
    owner.cli_preview_edit.setReadOnly(True)
    owner.cli_preview_edit.setFont(QFont("Consolas", 9))
    owner.cli_preview_edit.setStyleSheet(
        "background-color: #0f172a; color: #e2e8f0; padding: 5px; border-radius: 4px;"
    )
    owner.copy_cli_btn = QPushButton(owner.tr("📋 Copia"))
    owner.copy_cli_btn.clicked.connect(owner._on_copy_cli)
    cli_row.addWidget(cli_lbl)
    cli_row.addWidget(owner.cli_preview_edit, 1)
    cli_row.addWidget(owner.copy_cli_btn)
    ed_layout.addLayout(cli_row)

    from ui.button_styles import apply_button_style

    actions_row = QHBoxLayout()
    owner.save_apply_btn = QPushButton(owner.tr("💾 Salva & Applica su Windows"))
    apply_button_style(owner.save_apply_btn, "#16a34a", padding_v=6, padding_h=12, radius=4)
    owner.save_apply_btn.clicked.connect(owner._on_save_and_apply)
    actions_row.addWidget(owner.save_apply_btn)

    owner.save_only_btn = QPushButton(owner.tr("💾 Solo Salva Configurazione"))
    owner.save_only_btn.clicked.connect(owner._on_save_only)
    actions_row.addWidget(owner.save_only_btn)

    owner.toggle_win_btn = QPushButton(owner.tr("⏸ Disabilita / Abilita"))
    owner.toggle_win_btn.clicked.connect(owner._on_toggle_windows_task)
    actions_row.addWidget(owner.toggle_win_btn)

    owner.run_now_btn = QPushButton(owner.tr("⚡ Esegui Ora"))
    apply_button_style(owner.run_now_btn, "#f59e0b", padding_v=6, padding_h=12, radius=4)
    owner.run_now_btn.clicked.connect(owner._on_run_now)
    actions_row.addWidget(owner.run_now_btn)

    owner.export_one_btn = QPushButton(owner.tr("📄 Esporta XML..."))
    owner.export_one_btn.clicked.connect(owner._on_export_selected_xml)
    actions_row.addWidget(owner.export_one_btn)

    owner.remove_win_btn = QPushButton(owner.tr("🗑️ Rimuovi"))
    owner.remove_win_btn.clicked.connect(owner._on_remove_windows_task)
    actions_row.addWidget(owner.remove_win_btn)

    owner.reset_default_btn = QPushButton(owner.tr("↩️ Default"))
    owner.reset_default_btn.clicked.connect(owner._on_reset_default)
    actions_row.addWidget(owner.reset_default_btn)
    actions_row.addStretch(1)
    ed_layout.addLayout(actions_row)


def _build_system_defaults_group(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce e restituisce sistema valori predefiniti gruppo (`_build_system_defaults_group`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        layout (QVBoxLayout): Parametro relativo a allestimento / layout (`layout`).
    """
    owner.sys_defaults_group = QGroupBox(
        owner.tr("Destinatari Predefiniti Report di Sistema (Opzioni PMS & Backup DB)")
    )
    owner.sys_defaults_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
    sys_layout = QVBoxLayout(owner.sys_defaults_group)
    sys_layout.setSpacing(6)

    sys_hint = QLabel(
        owner.tr(
            "Usati come canale e destinatari predefiniti per i task di sistema (Scadenza Opzioni PMS e Backup Firebird) "
            "quando nel singolo task non è impostato alcun override."
        )
    )
    sys_hint.setWordWrap(True)
    sys_hint.setStyleSheet("font-weight: normal; color: #475569; font-size: 11px;")
    sys_layout.addWidget(sys_hint)

    sys_form = QFormLayout()
    sys_form.setHorizontalSpacing(14)
    sys_form.setVerticalSpacing(6)

    owner.sys_report_channel_combo = QComboBox()
    owner.sys_report_channel_combo.addItem(owner.tr("Disattivato (nessun report)"), "none")
    owner.sys_report_channel_combo.addItem(owner.tr("Solo Email"), "email")
    owner.sys_report_channel_combo.addItem(owner.tr("Solo WhatsApp"), "whatsapp")
    owner.sys_report_channel_combo.addItem(owner.tr("Email + WhatsApp"), "both")
    sys_form.addRow(owner.tr("Canale Predefinito:"), owner.sys_report_channel_combo)

    owner.sys_report_email_edit = QLineEdit()
    owner.sys_report_email_edit.setPlaceholderText(
        owner.tr("es. direzione@hotel.it (vuoto = email mittente SMTP)")
    )
    sys_form.addRow(owner.tr("Email Predefinite:"), owner.sys_report_email_edit)

    owner.sys_report_whatsapp_edit = QLineEdit()
    owner.sys_report_whatsapp_edit.setPlaceholderText(owner.tr("es. +39 333 1234567, +39 334 7654321"))
    sys_form.addRow(owner.tr("WhatsApp Predefiniti:"), owner.sys_report_whatsapp_edit)
    sys_layout.addLayout(sys_form)

    from ui.button_styles import apply_button_style

    sys_btn_row = QHBoxLayout()
    owner.save_sys_defaults_btn = QPushButton(owner.tr("💾 Salva Predefiniti Sistema"))
    apply_button_style(owner.save_sys_defaults_btn, "#0f766e", padding_v=5, padding_h=12, radius=4)
    owner.save_sys_defaults_btn.clicked.connect(owner._on_save_system_defaults)
    sys_btn_row.addWidget(owner.save_sys_defaults_btn)
    sys_btn_row.addStretch(1)
    sys_layout.addLayout(sys_btn_row)
    layout.addWidget(owner.sys_defaults_group)


def _build_dispatches_group(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce e restituisce invii gruppo (`_build_dispatches_group`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        layout (QVBoxLayout): Parametro relativo a allestimento / layout (`layout`).
    """
    owner.dispatches_group = QGroupBox(owner.tr("Storico Invii Report (Manuali e Schedulati)"))
    owner.dispatches_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
    disp_layout = QVBoxLayout(owner.dispatches_group)
    disp_layout.setSpacing(6)

    disp_hdr = QHBoxLayout()
    disp_desc = QLabel(
        owner.tr(
            "Registro condiviso degli invii eseguiti (manualmente o da pianificazione). "
            "Utilizzato anche per il controllo 'Invia solo se cambiato'."
        )
    )
    disp_desc.setWordWrap(True)
    disp_desc.setStyleSheet("font-weight: normal; color: #475569; font-size: 11px;")
    disp_hdr.addWidget(disp_desc, 1)

    owner.refresh_dispatches_btn = QPushButton(owner.tr("🔄 Aggiorna Storico"))
    owner.refresh_dispatches_btn.clicked.connect(owner._refresh_dispatches_table)
    disp_hdr.addWidget(owner.refresh_dispatches_btn)
    disp_layout.addLayout(disp_hdr)

    owner.dispatches_table = QTableWidget(0, 6)
    owner.dispatches_table.setHorizontalHeaderLabels(
        [
            owner.tr("Data / Ora"),
            owner.tr("Report"),
            owner.tr("Data Servizio"),
            owner.tr("Canale"),
            owner.tr("Destinatari"),
            owner.tr("Origine"),
        ]
    )
    owner.dispatches_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    owner.dispatches_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    owner.dispatches_table.verticalHeader().setVisible(False)
    owner.dispatches_table.setMinimumHeight(140)
    d_hdr = owner.dispatches_table.horizontalHeader()
    d_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
    d_hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
    disp_layout.addWidget(owner.dispatches_table)
    layout.addWidget(owner.dispatches_group)
