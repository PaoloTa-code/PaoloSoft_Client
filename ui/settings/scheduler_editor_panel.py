"""Modulo `ui/settings/scheduler_editor_panel.py` dedicato a scheduler editor pannello (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from .theme import (
    SETTINGS_SECTION_META,
    SettingsSectionCard,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)


def build_scheduler_widget_ui(
    owner: Any,
    weekday_choices: tuple[tuple[str, str], ...],
) -> None:
    """Costruisce l'interfaccia grafica della pagina Scheduler con barra superiore fissa e card elevate (`build_scheduler_widget_ui`).

    Args:
        owner (Any): Oggetto proprietario `SchedulerSettingsWidget`.
        weekday_choices (tuple[tuple[str, str], ...]): Scelte dei giorni della settimana `(eng, it)`.
    """
    outer = QVBoxLayout(owner)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)

    meta = SETTINGS_SECTION_META.get("scheduler")

    owner.refresh_btn = QPushButton(owner.tr("Aggiorna Stato"))
    owner.refresh_btn.setObjectName("settingsGhostBtn")
    owner.refresh_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 14))
    owner.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.refresh_btn.clicked.connect(owner.load_data)

    owner.server_scheduler_toggle_btn = QPushButton(owner.tr("▶ Attiva Scheduler Server"))
    owner.server_scheduler_toggle_btn.setObjectName("settingsPrimaryBtn")
    owner.server_scheduler_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.server_scheduler_toggle_btn.clicked.connect(owner._on_toggle_server_scheduler)
    owner.server_scheduler_toggle_btn.setVisible(False)

    owner.export_all_btn = QPushButton(owner.tr("Esporta XML..."))
    owner.export_all_btn.setObjectName("settingsGhostBtn")
    owner.export_all_btn.clicked.connect(owner._on_export_all_xml)

    owner.register_all_btn = QPushButton(owner.tr("Registra Tutti"))
    owner.register_all_btn.setObjectName("settingsBlueBtn")
    owner.register_all_btn.clicked.connect(owner._on_register_all)

    page, layout, title_lbl = build_settings_page_shell(
        owner.tr("Pianificazione Automatica (Scheduler Server)"),
        meta.subtitle if meta else owner.tr("Configura operazioni automatiche, canali, destinatari e storico invii."),
        accent_color=meta.accent_color if meta else "#D97706",
        actions=[
            owner.refresh_btn,
            owner.server_scheduler_toggle_btn,
            owner.export_all_btn,
            owner.register_all_btn,
        ],
        scrollable=True,
    )
    owner.title_lbl = title_lbl

    _build_status_banner(owner, layout)
    _build_tasks_table(owner, layout)
    _build_task_editor_group(owner, layout, weekday_choices)
    _build_system_defaults_group(owner, layout)
    _build_dispatches_group(owner, layout)

    layout.addStretch(1)
    outer.addWidget(page)
    install_settings_wheel_guard(page)


def _build_status_banner(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce la barra di stato live per Scheduler Server, Desktop WhatsApp e coda Outbox (`_build_status_banner`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        layout (QVBoxLayout): Layout principale del corpo pagina.
    """
    owner.automation_banner = QFrame()
    owner.automation_banner.setObjectName("settingsCard")
    banner_lay = QHBoxLayout(owner.automation_banner)
    banner_lay.setContentsMargins(14, 10, 14, 10)
    banner_lay.setSpacing(14)

    owner.scheduler_engine_status_lbl = QLabel(owner.tr("Scheduler Server: verifica..."))
    owner.scheduler_engine_status_lbl.setStyleSheet("border: none; font-weight: 700; color: #334155; font-size: 12px;")
    owner.scheduler_engine_status_lbl.setVisible(False)
    banner_lay.addWidget(owner.scheduler_engine_status_lbl)

    owner.desktop_status_lbl = QLabel(owner.tr("Desktop WhatsApp: verifica..."))
    owner.desktop_status_lbl.setStyleSheet("border: none; font-weight: 700; color: #334155; font-size: 12px;")
    banner_lay.addWidget(owner.desktop_status_lbl)

    owner.outbox_status_lbl = QLabel(owner.tr("Coda WhatsApp (Outbox): 0 in attesa"))
    owner.outbox_status_lbl.setStyleSheet("border: none; font-weight: 700; color: #334155; font-size: 12px;")
    banner_lay.addWidget(owner.outbox_status_lbl, 1)

    owner.retry_outbox_btn = QPushButton(owner.tr("Riprova Coda"))
    owner.retry_outbox_btn.setObjectName("settingsGhostBtn")
    owner.retry_outbox_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 13))
    owner.retry_outbox_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.retry_outbox_btn.clicked.connect(owner._on_retry_outbox_now)
    banner_lay.addWidget(owner.retry_outbox_btn)

    owner.diagnostics_btn = QPushButton(owner.tr("Diagnostica"))
    owner.diagnostics_btn.setObjectName("settingsSecondaryBtn")
    owner.diagnostics_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.diagnostics_btn.clicked.connect(owner._on_run_diagnostics)
    banner_lay.addWidget(owner.diagnostics_btn)
    layout.addWidget(owner.automation_banner)


def _build_tasks_table(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce la card tabellare delle operazioni pianificate (`_build_tasks_table`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        layout (QVBoxLayout): Layout principale del corpo pagina.
    """
    tasks_card = SettingsSectionCard(
        owner.tr("Operazioni Pianificate"),
        accent_color="#D97706",
        subtitle=owner.tr("Seleziona una riga per modificare frequenza, opzioni specifiche, canale e destinatari."),
    )
    owner.tasks_table = QTableWidget(0, 6)
    owner.tasks_table.setHorizontalHeaderLabels([
        owner.tr("Operazione"),
        owner.tr("Pianificazione"),
        owner.tr("Canale / Destinatari"),
        owner.tr("Stato Scheduler"),
        owner.tr("Prossima Esecuzione"),
        owner.tr("Ultimo Risultato"),
    ])
    owner.tasks_table.setAlternatingRowColors(True)
    owner.tasks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    owner.tasks_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
    owner.tasks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    owner.tasks_table.verticalHeader().setVisible(False)
    owner.tasks_table.verticalHeader().setDefaultSectionSize(34)
    owner.tasks_table.setMinimumHeight(200)
    header = owner.tasks_table.horizontalHeader()
    header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
    header.resizeSection(2, 210)
    header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
    owner.tasks_table.itemSelectionChanged.connect(owner._on_table_selection_changed)
    tasks_card.body_layout.addWidget(owner.tasks_table)
    layout.addWidget(tasks_card)


def _build_task_editor_group(
    owner: Any,
    layout: QVBoxLayout,
    weekday_choices: tuple[tuple[str, str], ...],
) -> None:
    """Costruisce la card di configurazione del task attualmente selezionato (`_build_task_editor_group`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        layout (QVBoxLayout): Layout principale del corpo pagina.
        weekday_choices (tuple[tuple[str, str], ...]): Giorni della settimana localizzati.
    """
    owner.editor_group = SettingsSectionCard(
        owner.tr("Configurazione Task Selezionato"),
        accent_color="#0284C7",
    )
    ed_layout = owner.editor_group.body_layout

    owner.task_desc_lbl = QLabel("")
    owner.task_desc_lbl.setWordWrap(True)
    owner.task_desc_lbl.setStyleSheet("font-weight: normal; color: #334155; font-size: 12px;")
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
    """Costruisce i controlli di frequenza e abilitazione del task selezionato (`_build_schedule_form`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        ed_layout (QVBoxLayout): Layout corpo della card editor.
        weekday_choices (tuple[tuple[str, str], ...]): Giorni della settimana localizzati.
    """
    form = QFormLayout()
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(8)

    owner.task_name_lbl = QLineEdit()
    owner.task_name_lbl.setReadOnly(True)
    owner.task_name_lbl.setStyleSheet("background-color: #F8FAFC; color: #475569;")
    form.addRow(owner.tr("Identificativo Task:"), owner.task_name_lbl)

    trig_row = QHBoxLayout()
    trig_row.setSpacing(8)
    owner.trigger_kind_combo = configure_responsive_combo(QComboBox(), min_chars=14)
    owner.trigger_kind_combo.addItem(owner.tr("Ogni giorno (orario fisso)"), "daily")
    owner.trigger_kind_combo.addItem(owner.tr("Ripetizione ogni N minuti"), "interval")
    owner.trigger_kind_combo.addItem(owner.tr("Settimanale (giorno e ora)"), "weekly")
    owner.trigger_kind_combo.addItem(owner.tr("Mensile (giorno del mese e ora)"), "monthly")
    owner.trigger_kind_combo.currentIndexChanged.connect(owner._on_trigger_kind_changed)
    trig_row.addWidget(owner.trigger_kind_combo, 1)

    owner.weekday_combo = configure_responsive_combo(QComboBox(), min_chars=8)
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
    flags_row.setSpacing(16)
    owner.enabled_chk = QCheckBox(owner.tr("Task abilitato"))
    owner.enabled_chk.stateChanged.connect(owner._update_cli_preview)
    owner.s4u_chk = QCheckBox(owner.tr("Esegui anche senza utente connesso (S4U)"))
    owner.s4u_chk.stateChanged.connect(owner._on_delivery_controls_changed)
    flags_row.addWidget(owner.enabled_chk)
    flags_row.addWidget(owner.s4u_chk)
    flags_row.addStretch(1)
    form.addRow(owner.tr("Opzioni Esecuzione:"), flags_row)
    ed_layout.addLayout(form)


def _build_job_options_stack(owner: Any, ed_layout: QVBoxLayout) -> None:
    """Costruisce lo stack di opzioni specifiche per ciascun tipo di job pianificato (`_build_job_options_stack`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        ed_layout (QVBoxLayout): Layout corpo della card editor.
    """
    owner.job_options_stack = QStackedWidget()

    # Page 0: breakfast.send_daily
    bf_daily_w = QWidget()
    bf_daily_w.setObjectName("settingsTransparentBox")
    bf_daily_form = QFormLayout(bf_daily_w)
    bf_daily_form.setContentsMargins(0, 4, 0, 4)
    owner.bf_for_day_combo = configure_responsive_combo(QComboBox(), min_chars=14)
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
    opt_w.setObjectName("settingsTransparentBox")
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
    hk_w.setObjectName("settingsTransparentBox")
    hk_form = QFormLayout(hk_w)
    hk_form.setContentsMargins(0, 4, 0, 4)
    owner.hk_for_day_combo = configure_responsive_combo(QComboBox(), min_chars=14)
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
    bf_wk_w.setObjectName("settingsTransparentBox")
    bf_wk_layout = QVBoxLayout(bf_wk_w)
    bf_wk_layout.setContentsMargins(0, 4, 0, 4)
    bf_wk_info = QLabel(
        owner.tr(
            "Genera l'immagine PNG del riepilogo settimanale, archivia l'Excel e invia il riepilogo di chiusura."
        )
    )
    bf_wk_info.setWordWrap(True)
    bf_wk_info.setObjectName("settingsFieldHint")
    bf_wk_layout.addWidget(bf_wk_info)
    owner.job_options_stack.addWidget(bf_wk_w)

    # Page 4: db.backup
    db_w = QWidget()
    db_w.setObjectName("settingsTransparentBox")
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
    bf_fc_w.setObjectName("settingsTransparentBox")
    bf_fc_form = QFormLayout(bf_fc_w)
    bf_fc_form.setContentsMargins(0, 4, 0, 4)
    owner.fc_start_day_combo = configure_responsive_combo(QComboBox(), min_chars=14)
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
    na_w.setObjectName("settingsTransparentBox")
    na_form = QFormLayout(na_w)
    na_form.setContentsMargins(0, 4, 0, 4)

    na_range_row = QHBoxLayout()
    owner.na_range_preset_combo = configure_responsive_combo(QComboBox(), min_chars=14)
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
    ca_w.setObjectName("settingsTransparentBox")
    ca_form = QFormLayout(ca_w)
    ca_form.setContentsMargins(0, 4, 0, 4)

    ca_range_row = QHBoxLayout()
    owner.ca_range_preset_combo = configure_responsive_combo(QComboBox(), min_chars=14)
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
        ("cards_pos", owner.tr("Carte e POS"), True),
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
    """Costruisce la sub-card per canale e override destinatari del task selezionato (`_build_delivery_override_group`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        ed_layout (QVBoxLayout): Layout corpo della card editor.
    """
    owner.delivery_group = QFrame()
    owner.delivery_group.setObjectName("settingsSubCard")
    del_layout = QVBoxLayout(owner.delivery_group)
    del_layout.setContentsMargins(14, 12, 14, 12)
    del_layout.setSpacing(8)

    del_title = QLabel(owner.tr("Invio Report — Canale e Override Destinatari per questo Task"))
    del_title.setStyleSheet("color: #0F2942; font-size: 12px; font-weight: 700; background-color: transparent;")
    del_layout.addWidget(del_title)

    owner.delivery_defaults_info_lbl = QLabel("")
    owner.delivery_defaults_info_lbl.setWordWrap(True)
    owner.delivery_defaults_info_lbl.setObjectName("settingsFieldHint")
    del_layout.addWidget(owner.delivery_defaults_info_lbl)

    del_grid = QGridLayout()
    del_grid.setHorizontalSpacing(14)
    del_grid.setVerticalSpacing(8)

    owner.delivery_channel_combo = configure_responsive_combo(QComboBox(), min_chars=10)
    owner.delivery_channel_combo.currentIndexChanged.connect(owner._on_delivery_controls_changed)

    owner.override_email_edit = QLineEdit()
    owner.override_email_edit.setPlaceholderText(owner.tr("Lascia vuoto per usare destinatari predefiniti"))
    owner.override_email_edit.textChanged.connect(owner._update_cli_preview)

    owner.override_whatsapp_edit = QLineEdit()
    owner.override_whatsapp_edit.setPlaceholderText("+39 333 1111111, +39 334 2222222")
    owner.override_whatsapp_edit.textChanged.connect(owner._update_cli_preview)

    del_grid.addWidget(make_field_block(owner.tr("Canale di Invio"), owner.delivery_channel_combo), 0, 0)
    del_grid.addWidget(make_field_block(owner.tr("Override Email"), owner.override_email_edit), 0, 1)
    del_grid.addWidget(make_field_block(owner.tr("Override WhatsApp"), owner.override_whatsapp_edit), 0, 2)
    del_grid.setColumnStretch(0, 1)
    del_grid.setColumnStretch(1, 2)
    del_grid.setColumnStretch(2, 2)
    del_layout.addLayout(del_grid)

    owner.only_if_changed_chk = QCheckBox(
        owner.tr("Invia solo se il report è cambiato dall'ultimo invio (manuale o schedulato)")
    )
    owner.only_if_changed_chk.stateChanged.connect(owner._update_cli_preview)
    del_layout.addWidget(owner.only_if_changed_chk)

    owner.last_dispatch_lbl = QLabel("")
    owner.last_dispatch_lbl.setWordWrap(True)
    owner.last_dispatch_lbl.setStyleSheet("font-weight: 600; color: #0369A1; font-size: 11.5px;")
    del_layout.addWidget(owner.last_dispatch_lbl)

    owner.whatsapp_s4u_warning_lbl = QLabel(
        owner.tr(
            "Attenzione: WhatsApp Desktop e stampa automatica PDF richiedono una sessione utente desktop attiva "
            "(disattiva S4U o mantieni attivo il Desktop Bridge)."
        )
    )
    owner.whatsapp_s4u_warning_lbl.setWordWrap(True)
    owner.whatsapp_s4u_warning_lbl.setStyleSheet(
        "font-weight: normal; color: #92400E; background-color: #FEF3C7; "
        "border: 1px solid #F59E0B; border-radius: 5px; padding: 6px 10px; font-size: 11.5px;"
    )
    owner.whatsapp_s4u_warning_lbl.setVisible(False)
    del_layout.addWidget(owner.whatsapp_s4u_warning_lbl)
    ed_layout.addWidget(owner.delivery_group)


def _build_cli_preview_and_actions(owner: Any, ed_layout: QVBoxLayout) -> None:
    """Costruisce la riga di anteprima comando CLI e la barra azioni del task selezionato (`_build_cli_preview_and_actions`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        ed_layout (QVBoxLayout): Layout corpo della card editor.
    """
    cli_row = QHBoxLayout()
    cli_row.setSpacing(8)
    cli_lbl = QLabel(owner.tr("Comando:"))
    cli_lbl.setObjectName("settingsFieldLabel")
    owner.cli_preview_edit = QLineEdit()
    owner.cli_preview_edit.setReadOnly(True)
    owner.cli_preview_edit.setFont(QFont("Consolas", 9))
    owner.cli_preview_edit.setStyleSheet(
        "background-color: #0F172A; color: #E2E8F0; border: 1px solid #334155; "
        "padding: 6px 10px; border-radius: 6px;"
    )
    owner.copy_cli_btn = QPushButton(owner.tr("Copia"))
    owner.copy_cli_btn.setObjectName("settingsGhostBtn")
    owner.copy_cli_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/copy.svg"), "#334155", 13))
    owner.copy_cli_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.copy_cli_btn.clicked.connect(owner._on_copy_cli)
    cli_row.addWidget(cli_lbl)
    cli_row.addWidget(owner.cli_preview_edit, 1)
    cli_row.addWidget(owner.copy_cli_btn)
    ed_layout.addLayout(cli_row)

    actions_row = QHBoxLayout()
    actions_row.setSpacing(6)

    owner.save_apply_btn = QPushButton(owner.tr("Salva e Applica"))
    owner.save_apply_btn.setObjectName("settingsPrimaryBtn")
    owner.save_apply_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 13))
    owner.save_apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.save_apply_btn.clicked.connect(owner._on_save_and_apply)
    actions_row.addWidget(owner.save_apply_btn)

    owner.save_only_btn = QPushButton(owner.tr("Solo Salva"))
    owner.save_only_btn.setObjectName("settingsSecondaryBtn")
    owner.save_only_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.save_only_btn.clicked.connect(owner._on_save_only)
    actions_row.addWidget(owner.save_only_btn)

    owner.run_now_btn = QPushButton(owner.tr("Esegui Ora"))
    owner.run_now_btn.setObjectName("settingsWarningBtn")
    owner.run_now_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.run_now_btn.clicked.connect(owner._on_run_now)
    actions_row.addWidget(owner.run_now_btn)

    owner.toggle_win_btn = QPushButton(owner.tr("Abilita / Disabilita"))
    owner.toggle_win_btn.setObjectName("settingsGhostBtn")
    owner.toggle_win_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.toggle_win_btn.clicked.connect(owner._on_toggle_windows_task)
    actions_row.addWidget(owner.toggle_win_btn)

    owner.export_one_btn = QPushButton(owner.tr("Esporta XML..."))
    owner.export_one_btn.setObjectName("settingsGhostBtn")
    owner.export_one_btn.clicked.connect(owner._on_export_selected_xml)
    actions_row.addWidget(owner.export_one_btn)

    owner.reset_default_btn = QPushButton(owner.tr("Default"))
    owner.reset_default_btn.setObjectName("settingsGhostBtn")
    owner.reset_default_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.reset_default_btn.clicked.connect(owner._on_reset_default)
    actions_row.addWidget(owner.reset_default_btn)

    actions_row.addStretch(1)

    owner.remove_win_btn = QPushButton(owner.tr("Rimuovi"))
    owner.remove_win_btn.setObjectName("settingsDangerBtn")
    owner.remove_win_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 13))
    owner.remove_win_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.remove_win_btn.clicked.connect(owner._on_remove_windows_task)
    actions_row.addWidget(owner.remove_win_btn)

    ed_layout.addLayout(actions_row)


def _build_system_defaults_group(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce la card collassabile per i destinatari predefiniti dei report di sistema (`_build_system_defaults_group`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        layout (QVBoxLayout): Layout principale del corpo pagina.
    """
    owner.save_sys_defaults_btn = QPushButton(owner.tr("Salva Predefiniti Sistema"))
    owner.save_sys_defaults_btn.setObjectName("settingsPrimaryBtn")
    owner.save_sys_defaults_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 13))
    owner.save_sys_defaults_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.save_sys_defaults_btn.clicked.connect(owner._on_save_system_defaults)

    owner.sys_defaults_group = SettingsSectionCard(
        owner.tr("Destinatari Predefiniti Report di Sistema (Opzioni PMS e Backup DB)"),
        accent_color="#0F766E",
        subtitle=owner.tr("Usati per Scadenza Opzioni PMS e Backup Firebird quando nel task non è impostato un override."),
        header_actions=[owner.save_sys_defaults_btn],
        collapsible=True,
        collapsed=True,
    )

    sys_grid = QGridLayout()
    sys_grid.setHorizontalSpacing(14)
    sys_grid.setVerticalSpacing(10)

    owner.sys_report_channel_combo = configure_responsive_combo(QComboBox(), min_chars=12)
    owner.sys_report_channel_combo.addItem(owner.tr("Disattivato (nessun report)"), "none")
    owner.sys_report_channel_combo.addItem(owner.tr("Solo Email"), "email")
    owner.sys_report_channel_combo.addItem(owner.tr("Solo WhatsApp"), "whatsapp")
    owner.sys_report_channel_combo.addItem(owner.tr("Email + WhatsApp"), "both")

    owner.sys_report_email_edit = QLineEdit()
    owner.sys_report_email_edit.setPlaceholderText(owner.tr("es. direzione@hotel.it (vuoto = mittente SMTP)"))

    owner.sys_report_whatsapp_edit = QLineEdit()
    owner.sys_report_whatsapp_edit.setPlaceholderText(owner.tr("es. +39 333 1234567, +39 334 7654321"))

    sys_grid.addWidget(make_field_block(owner.tr("Canale Predefinito"), owner.sys_report_channel_combo), 0, 0)
    sys_grid.addWidget(make_field_block(owner.tr("Email Predefinite"), owner.sys_report_email_edit), 0, 1)
    sys_grid.addWidget(make_field_block(owner.tr("WhatsApp Predefiniti"), owner.sys_report_whatsapp_edit), 0, 2)
    sys_grid.setColumnStretch(0, 1)
    sys_grid.setColumnStretch(1, 2)
    sys_grid.setColumnStretch(2, 2)
    owner.sys_defaults_group.body_layout.addLayout(sys_grid)
    layout.addWidget(owner.sys_defaults_group)


def _build_dispatches_group(owner: Any, layout: QVBoxLayout) -> None:
    """Costruisce la card collassabile dello storico invii report (`_build_dispatches_group`).

    Args:
        owner (Any): Istanza `SchedulerSettingsWidget`.
        layout (QVBoxLayout): Layout principale del corpo pagina.
    """
    owner.refresh_dispatches_btn = QPushButton(owner.tr("Aggiorna Storico"))
    owner.refresh_dispatches_btn.setObjectName("settingsGhostBtn")
    owner.refresh_dispatches_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 13))
    owner.refresh_dispatches_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    owner.refresh_dispatches_btn.clicked.connect(owner._refresh_dispatches_table)

    owner.dispatches_group = SettingsSectionCard(
        owner.tr("Storico Invii Report (Manuali e Schedulati)"),
        accent_color="#475569",
        subtitle=owner.tr("Registro condiviso degli invii eseguiti, utilizzato anche dal controllo 'Invia solo se cambiato'."),
        header_actions=[owner.refresh_dispatches_btn],
        collapsible=True,
        collapsed=True,
    )

    owner.dispatches_table = QTableWidget(0, 6)
    owner.dispatches_table.setHorizontalHeaderLabels([
        owner.tr("Data / Ora"),
        owner.tr("Report"),
        owner.tr("Data Servizio"),
        owner.tr("Canale"),
        owner.tr("Destinatari"),
        owner.tr("Origine"),
    ])
    owner.dispatches_table.setAlternatingRowColors(True)
    owner.dispatches_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    owner.dispatches_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    owner.dispatches_table.verticalHeader().setVisible(False)
    owner.dispatches_table.verticalHeader().setDefaultSectionSize(32)
    owner.dispatches_table.setMinimumHeight(150)
    d_hdr = owner.dispatches_table.horizontalHeader()
    d_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
    d_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
    d_hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
    owner.dispatches_group.body_layout.addWidget(owner.dispatches_table)
    layout.addWidget(owner.dispatches_group)
