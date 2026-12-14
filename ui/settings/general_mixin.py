"""Modulo `ui/settings/general_mixin.py` dedicato a generale mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import os
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QPushButton,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QCheckBox,
    QTabWidget,
    QTextEdit,
    QFileDialog,
    QMessageBox,
    QScrollArea,
    QGroupBox,
    QSpinBox,
    QDoubleSpinBox,
)
from typing import Any

from api_sdk.client import get_shared_api_client
from api_sdk.client_config import get_active_server_profile
from api_sdk.remote_catalogs import CatalogHttpCache, extract_item_translations
from core.paths import resource_path
from .common import _get_supported_languages, _notify_generator_refresh
from .registry import SettingsPageRegistry

_DEFAULT_CITY_TAX_RATE = 1.50
_DEFAULT_CITY_TAX_MAX_NIGHTS = 10
_DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE = 14


class SettingsGeneralMixin:
    """Mixin funzionale `SettingsGeneralMixin` per la gestione di impostazioni generale mixin (del pannello Impostazioni dell'interfaccia PyQt6).
    """

    def setup_general_tab(self):
        """Esegue l'operazione di configurazione generale scheda UI (`setup_general_tab`) di `SettingsGeneralMixin`.
        """
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(14)
        layout.setContentsMargins(16, 16, 16, 16)

        # Top Action Bar with prominent Save button
        top_bar = QHBoxLayout()
        header_title = QLabel(self.tr("<b>Impostazioni Generali & Predefiniti di Sistema</b>"))
        header_title.setStyleSheet("font-size: 13px; color: #0284c7;")
        top_bar.addWidget(header_title)
        top_bar.addStretch()

        from ui.button_styles import apply_button_style

        self.save_btn = QPushButton(self.tr("Salva Impostazioni Generali"))
        self.save_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
        self.save_btn.setObjectName("primaryAction")
        apply_button_style(self.save_btn, "#16a34a", padding_v=6, padding_h=18, radius=4)
        self.save_btn.clicked.connect(self.save_settings)
        top_bar.addWidget(self.save_btn)
        layout.addLayout(top_bar)

        # 1. Card: Dati Struttura & Interfaccia
        hotel_group = QGroupBox(self.tr("Dati Struttura & Interfaccia"))
        hotel_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        hotel_form = QFormLayout(hotel_group)
        hotel_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        hotel_form.setHorizontalSpacing(16)
        hotel_form.setVerticalSpacing(8)

        self.hotel_name_input = QLineEdit()
        self.ui_language_combo = QComboBox()
        from ui.shell.i18n_qt import TranslationManager
        for code, name in TranslationManager.get_available_languages():
            self.ui_language_combo.addItem(name, code)
        self.default_prefix_input = QLineEdit("+39")
        self.default_prefix_input.setPlaceholderText("+39")

        hotel_form.addRow(self.tr("Nome Hotel / Struttura:"), self.hotel_name_input)
        hotel_form.addRow(self.tr("Lingua Interfaccia (UI Language):"), self.ui_language_combo)
        hotel_form.addRow(self.tr("Prefisso Tel. Predefinito (WhatsApp):"), self.default_prefix_input)
        layout.addWidget(hotel_group)

        # 2. Card: Database Firebird 5.0 & Archiviazione PDF
        db_group = QGroupBox(self.tr("Database Firebird & Percorsi di Archiviazione"))
        db_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        db_form = QFormLayout(db_group)
        db_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        db_form.setHorizontalSpacing(16)
        db_form.setVerticalSpacing(8)

        self.db_path_input = QLineEdit()
        self.db_path_input.setPlaceholderText(
            self.tr("[Predefinito: preventivatore.fdb locale, oppure 192.168.1.50/3050:C:\\percorso\\preventivatore.fdb]")
        )
        self.db_browse_btn = QPushButton(self.tr("Sfoglia..."))
        self.db_browse_btn.clicked.connect(self._on_browse_db_path)
        self.db_reset_btn = QPushButton(self.tr("Ripristina Predefinito"))
        self.db_reset_btn.clicked.connect(self._on_reset_db_path)
        self.db_checkpoint_btn = QPushButton(self.tr("Verifica / Consolida DB"))
        self.db_checkpoint_btn.setToolTip(
            self.tr("Verifica la connessione Firebird attiva (o consolida eventuali file SQLite legacy prima di una copia).")
        )
        self.db_checkpoint_btn.clicked.connect(self._on_checkpoint_database)

        db_path_layout = QHBoxLayout()
        db_path_layout.addWidget(self.db_path_input)
        db_path_layout.addWidget(self.db_browse_btn)
        db_path_layout.addWidget(self.db_reset_btn)
        db_path_layout.addWidget(self.db_checkpoint_btn)

        self.db_status_lbl = QLabel()
        self.db_status_lbl.setWordWrap(True)
        self.db_status_lbl.setStyleSheet("font-size: 11px; color: #475569;")

        self.primary_path_input = QLineEdit()
        self.secondary_path_input = QLineEdit()

        db_form.addRow(self.tr("Database Attivo / Condiviso:"), db_path_layout)
        db_form.addRow("", self.db_status_lbl)
        db_form.addRow(self.tr("Percorso Archivio Primario (PDF):"), self.primary_path_input)
        db_form.addRow(self.tr("Percorso Archivio Secondario (PDF):"), self.secondary_path_input)
        layout.addWidget(db_group)

        # 3. Card: Regole e Valori Predefiniti Documento (Individuali vs Gruppi)
        defaults_group = QGroupBox(self.tr("Regole e Valori Predefiniti Preventivo & Conferma"))
        defaults_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        defaults_layout = QVBoxLayout(defaults_group)
        defaults_layout.setSpacing(10)

        # General Document Settings
        gen_doc_form = QFormLayout()
        gen_doc_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        gen_doc_form.setHorizontalSpacing(16)
        gen_doc_form.setVerticalSpacing(8)

        self.default_board_basis_combo = QComboBox()
        self.default_multi_option_check = QCheckBox(self.tr("Preventivo a Proposte Alternative (scelta tra più soluzioni)"))
        self.default_multi_option_check.setToolTip(self.tr("Se attivo, i nuovi preventivi individuali avranno la modalità 'Proposte alternative' attiva di default."))

        gen_doc_form.addRow(self.tr("Trattamento Predefinito:"), self.default_board_basis_combo)
        gen_doc_form.addRow(self.tr("Modalità Preventivo Individuale:"), self.default_multi_option_check)

        self.whatsapp_auto_send_check = QCheckBox(
            self.tr("Invia automaticamente messaggi WhatsApp Desktop (simula tasto Invio)")
        )
        self.whatsapp_auto_send_check.setToolTip(
            self.tr(
                "Se attivo, il sistema simula la pressione del tasto Invio su WhatsApp Desktop sia per quotazioni e conferme che per il rilascio automatico opzioni."
            )
        )
        gen_doc_form.addRow(self.tr("Invio WhatsApp Automatico:"), self.whatsapp_auto_send_check)
        defaults_layout.addLayout(gen_doc_form)

        # Dual Column Comparison: Individuali (FIT) vs Gruppi (Groups)
        dual_layout = QHBoxLayout()
        dual_layout.setSpacing(16)

        ind_box = QGroupBox(self.tr("Valori Predefiniti: Individuali (FIT)"))
        ind_box.setStyleSheet("QGroupBox { font-size: 11px; color: #1e293b; background: #f8fafc; }")
        ind_form = QFormLayout(ind_box)
        ind_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        ind_form.setHorizontalSpacing(12)
        ind_form.setVerticalSpacing(6)

        self.default_rate_plan_combo = QComboBox()
        self.default_payment_method_combo = QComboBox()
        self.default_quote_ending_combo = QComboBox()
        self.default_confirmation_ending_combo = QComboBox()
        self.default_validity_ind_check = QCheckBox(self.tr("Includi clausola di default per Individuali (Quote)"))

        ind_form.addRow(self.tr("Piano Tariffario:"), self.default_rate_plan_combo)
        ind_form.addRow(self.tr("Metodo di Pagamento:"), self.default_payment_method_combo)
        ind_form.addRow(self.tr("Chiusura Preventivo:"), self.default_quote_ending_combo)
        ind_form.addRow(self.tr("Chiusura Conferma:"), self.default_confirmation_ending_combo)
        ind_form.addRow(self.tr("Scadenza Offerta:"), self.default_validity_ind_check)
        dual_layout.addWidget(ind_box)

        grp_box = QGroupBox(self.tr("Valori Predefiniti: Gruppi"))
        grp_box.setStyleSheet("QGroupBox { font-size: 11px; color: #1e293b; background: #f8fafc; }")
        grp_form = QFormLayout(grp_box)
        grp_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        grp_form.setHorizontalSpacing(12)
        grp_form.setVerticalSpacing(6)

        self.default_rate_plan_group_combo = QComboBox()
        self.default_payment_method_group_combo = QComboBox()
        self.default_quote_ending_group_combo = QComboBox()
        self.default_confirmation_ending_group_combo = QComboBox()
        self.default_validity_grp_check = QCheckBox(self.tr("Includi clausola di default per Gruppi (Group Quote)"))

        grp_form.addRow(self.tr("Piano Tariffario Gruppi:"), self.default_rate_plan_group_combo)
        grp_form.addRow(self.tr("Metodo Pagamento Gruppi:"), self.default_payment_method_group_combo)
        grp_form.addRow(self.tr("Chiusura Preventivo Gruppi:"), self.default_quote_ending_group_combo)
        grp_form.addRow(self.tr("Chiusura Conferma Gruppi:"), self.default_confirmation_ending_group_combo)
        grp_form.addRow(self.tr("Scadenza Offerta Gruppi:"), self.default_validity_grp_check)
        dual_layout.addWidget(grp_box)

        defaults_layout.addLayout(dual_layout)

        # Validity rule box
        val_rule_form = QFormLayout()
        val_rule_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        val_rule_form.setHorizontalSpacing(16)
        val_rule_form.setVerticalSpacing(8)

        self.validity_rule_combo = QComboBox()
        self.validity_rule_combo.addItem(self.tr("Stesso giorno del Check-in (max Check-in)"), 0)
        self.validity_rule_combo.addItem(self.tr("Almeno 1 giorno prima del Check-in"), 1)
        self.validity_rule_combo.addItem(self.tr("Almeno 2 giorni prima del Check-in"), 2)
        self.validity_rule_combo.addItem(self.tr("Almeno 3 giorni prima del Check-in"), 3)
        self.validity_rule_combo.addItem(self.tr("Almeno 7 giorni prima del Check-in"), 7)

        val_rule_form.addRow(self.tr("Scadenza massima Offerta:"), self.validity_rule_combo)

        self.max_supp_qty_spin = QSpinBox()
        self.max_supp_qty_spin.setRange(1, 999)
        self.max_supp_qty_spin.setValue(20)
        self.max_supp_qty_spin.setFixedWidth(80)
        self.max_supp_qty_spin.setToolTip(self.tr("Quantità massima selezionabile per i supplementi nel generatore preventivi"))
        val_rule_form.addRow(self.tr("Quantità Massima Supplementi:"), self.max_supp_qty_spin)

        defaults_layout.addLayout(val_rule_form)
        layout.addWidget(defaults_group)

        # 3b. Card: Tassa di Soggiorno (Regolamento Comunale)
        city_tax_group = QGroupBox(self.tr("Tassa di Soggiorno (Regolamento Comunale)"))
        city_tax_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        city_tax_layout = QVBoxLayout(city_tax_group)
        city_tax_layout.setSpacing(8)

        city_tax_desc = QLabel(
            self.tr(
                "Regole applicate automaticamente quando si attiva l'opzione 'Includi Tassa di Soggiorno nel totale'. "
                "Predefinito Comune di Portici (Del. C.C. n. 6/2024): € 1,50 a persona a notte, "
                "massimo 10 pernottamenti consecutivi, esenti i minori entro il 14° anno d'età."
            )
        )
        city_tax_desc.setWordWrap(True)
        city_tax_desc.setStyleSheet("font-size: 11px; color: #475569; font-weight: normal;")
        city_tax_layout.addWidget(city_tax_desc)

        city_tax_form = QFormLayout()
        city_tax_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        city_tax_form.setHorizontalSpacing(16)
        city_tax_form.setVerticalSpacing(8)

        self.city_tax_rate_spin = QDoubleSpinBox()
        self.city_tax_rate_spin.setRange(0.0, 50.0)
        self.city_tax_rate_spin.setDecimals(2)
        self.city_tax_rate_spin.setSingleStep(0.50)
        self.city_tax_rate_spin.setValue(_DEFAULT_CITY_TAX_RATE)
        self.city_tax_rate_spin.setSuffix(self.tr(" € / pers. / notte"))
        self.city_tax_rate_spin.setFixedWidth(185)
        self.city_tax_rate_spin.setAccessibleName(self.tr("Tariffa Tassa di Soggiorno"))
        self.city_tax_rate_spin.setToolTip(
            self.tr("Importo unitario dell'imposta di soggiorno per singolo ospite imponibile e per notte.")
        )

        self.city_tax_max_nights_spin = QSpinBox()
        self.city_tax_max_nights_spin.setRange(0, 365)
        self.city_tax_max_nights_spin.setValue(_DEFAULT_CITY_TAX_MAX_NIGHTS)
        self.city_tax_max_nights_spin.setSpecialValueText(self.tr("Nessun limite (0)"))
        self.city_tax_max_nights_spin.setSuffix(self.tr(" notti"))
        self.city_tax_max_nights_spin.setFixedWidth(185)
        self.city_tax_max_nights_spin.setAccessibleName(self.tr("Numero Massimo Notti Tassabili"))
        self.city_tax_max_nights_spin.setToolTip(
            self.tr("Numero massimo di notti consecutive soggette a imposta di soggiorno (0 = nessun tetto).")
        )

        self.city_tax_exempt_age_spin = QSpinBox()
        self.city_tax_exempt_age_spin.setRange(0, 99)
        self.city_tax_exempt_age_spin.setValue(_DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE)
        self.city_tax_exempt_age_spin.setSpecialValueText(self.tr("Nessuna esenzione (0)"))
        self.city_tax_exempt_age_spin.setSuffix(self.tr(" anni"))
        self.city_tax_exempt_age_spin.setFixedWidth(185)
        self.city_tax_exempt_age_spin.setAccessibleName(self.tr("Età Esenzione Minori"))
        self.city_tax_exempt_age_spin.setToolTip(
            self.tr("Età entro cui i minori sono esenti dall'imposta (mostrata nella dicitura sui documenti).")
        )

        exempt_checks_row = QHBoxLayout()
        exempt_checks_row.setContentsMargins(0, 0, 0, 0)
        exempt_checks_row.setSpacing(18)

        self.city_tax_children_check = QCheckBox(self.tr("Applica anche ai Bambini"))
        self.city_tax_children_check.setChecked(False)
        self.city_tax_children_check.setToolTip(
            self.tr("Se disattivo (default Comune di Portici), i bambini non vengono conteggiati nel calcolo.")
        )

        self.city_tax_infants_check = QCheckBox(self.tr("Applica anche agli Infanti"))
        self.city_tax_infants_check.setChecked(False)
        self.city_tax_infants_check.setToolTip(
            self.tr("Se disattivo (default), gli infanti sono esenti dal calcolo della tassa di soggiorno.")
        )

        exempt_checks_row.addWidget(self.city_tax_children_check)
        exempt_checks_row.addWidget(self.city_tax_infants_check)
        exempt_checks_row.addStretch()

        city_tax_form.addRow(self.tr("Tariffa Giornaliera:"), self.city_tax_rate_spin)
        city_tax_form.addRow(self.tr("Limite Notti Consecutive:"), self.city_tax_max_nights_spin)
        city_tax_form.addRow(self.tr("Esenzione Minori entro:"), self.city_tax_exempt_age_spin)
        city_tax_form.addRow(self.tr("Ospiti Imponibili Aggiuntivi:"), exempt_checks_row)
        city_tax_layout.addLayout(city_tax_form)
        layout.addWidget(city_tax_group)

        # 4. Card: Testi Introduttivi Preventivi & Conferme (Multilingua)
        intro_group = QGroupBox(self.tr("Testi Introduttivi Documento (Multilingua)"))
        intro_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 11px; }")
        intro_layout = QVBoxLayout(intro_group)
        intro_desc = QLabel(
            self.tr("Testi visualizzati in apertura di Preventivo e Conferma di Prenotazione per ogni lingua supportata:")
        )
        intro_desc.setStyleSheet("font-size: 11px; color: #475569; font-weight: normal;")
        intro_layout.addWidget(intro_desc)

        self.intro_inputs: dict[str, QTextEdit] = {}
        self.conf_intro_inputs: dict[str, QTextEdit] = {}
        self.intro_lang_tabs = QTabWidget()
        intro_layout.addWidget(self.intro_lang_tabs)
        layout.addWidget(intro_group)

        # Bottom save button (duplicate for convenience)
        bottom_bar = QHBoxLayout()
        bottom_bar.addStretch()
        self.save_btn_bottom = QPushButton(self.tr("Salva Impostazioni Generali"))
        self.save_btn_bottom.setIcon(QIcon(resource_path("assets/icons/save.svg")))
        apply_button_style(self.save_btn_bottom, "#16a34a", padding_v=8, padding_h=24, radius=4)
        self.save_btn_bottom.clicked.connect(self.save_settings)
        bottom_bar.addWidget(self.save_btn_bottom)
        layout.addLayout(bottom_bar)

        scroll.setWidget(container)
        tab_layout = QVBoxLayout(self.general_tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)

        self.load_settings()

    def _on_browse_db_path(self):
        """Gestisce l'evento o il callback relativo a browse database percorso (`_on_browse_db_path`) di `SettingsGeneralMixin`.
        """
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Seleziona Database"),
            "",
            self.tr("Database (*.fdb *.db *.sqlite *.sqlite3);;Tutti i file (*.*)"),
        )
        if file_path:
            norm = os.path.normpath(file_path)
            self.db_path_input.setText(norm)

    def _on_reset_db_path(self):
        """Gestisce l'evento o il callback relativo a reimpostazione database percorso (`_on_reset_db_path`) di `SettingsGeneralMixin`.
        """
        self.db_path_input.clear()

    def _on_checkpoint_database(self):
        """Informa l'operatore che il database Firebird 5.0 è consolidato automaticamente lato Server (`_on_checkpoint_database`)."""
        QMessageBox.information(
            self,
            self.tr("Database Gestito dal Server"),
            self.tr(
                "In modalità Thin Client il database Firebird 5.0 risiede ed è consolidato automaticamente sul Server."
            ),
        )

    def _rebuild_intro_tabs(self, session: Any, settings: Any) -> None:
        """Esegue l'operazione di rebuild testo introduttivo schede UI (`_rebuild_intro_tabs`) di `SettingsGeneralMixin`.

        Args:
            session (Any): Sessione SQLAlchemy attiva oppure `None` su Thin Client HTTP.
            settings (Any): Oggetto ORM o DTO contenente le impostazioni di sistema.
        """
        self.intro_lang_tabs.clear()
        self.intro_inputs.clear()
        self.conf_intro_inputs.clear()
        for code, lang_name in _get_supported_languages(session):
            page = QWidget()
            flay = QFormLayout(page)
            flay.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
            flay.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

            q_edit = QTextEdit()
            q_edit.setAcceptRichText(False)
            q_edit.setMaximumHeight(85)
            c_edit = QTextEdit()
            c_edit.setAcceptRichText(False)
            c_edit.setMaximumHeight(85)
            if settings:
                q_edit.setPlainText(settings.get_raw_localized("intro_text", code))
                c_edit.setPlainText(
                    settings.get_raw_localized("confirmation_intro_text", code)
                )
            self.intro_inputs[code] = q_edit
            self.conf_intro_inputs[code] = c_edit
            flay.addRow(self.tr("Quote Intro ({code}):").format(code=code), q_edit)
            flay.addRow(self.tr("Confirm Intro ({code}):").format(code=code), c_edit)
            self.intro_lang_tabs.addTab(page, f"{lang_name} ({code})")

    def _populate_general_inputs(self, settings: Any) -> None:
        """Popola i campi generali UI a partire da `SystemSettings` ORM o DTO (`_populate_general_inputs`).

        Args:
            settings (Any): Oggetto impostazioni caricato.
        """
        from core.config import get_configured_ui_language

        cur_lang = get_configured_ui_language()
        idx_lang = self.ui_language_combo.findData(cur_lang)
        if idx_lang >= 0:
            self.ui_language_combo.setCurrentIndex(idx_lang)

        if settings:
            self.hotel_name_input.setText(settings.hotel_name or "")
            self.max_supp_qty_spin.setValue(getattr(settings, "max_supplement_quantity", None) or 20)
            self.primary_path_input.setText(settings.primary_archive_path or "")
            self.secondary_path_input.setText(settings.secondary_archive_path or "")
            self.default_prefix_input.setText(getattr(settings, "default_country_prefix", None) or "+39")
            self.default_multi_option_check.setChecked(bool(getattr(settings, "default_quote_multi_option", False)))
            wa_auto = getattr(settings, "whatsapp_auto_send_enter", None)
            if wa_auto is None:
                wa_auto = True
            self.whatsapp_auto_send_check.setChecked(bool(wa_auto))

            raw_rate = getattr(settings, "city_tax_rate_per_person_night", None)
            self.city_tax_rate_spin.setValue(
                float(raw_rate) if raw_rate is not None else _DEFAULT_CITY_TAX_RATE
            )
            raw_max_n = getattr(settings, "city_tax_max_nights", None)
            self.city_tax_max_nights_spin.setValue(
                int(raw_max_n) if raw_max_n is not None else _DEFAULT_CITY_TAX_MAX_NIGHTS
            )
            raw_age = getattr(settings, "city_tax_exempt_under_age", None)
            self.city_tax_exempt_age_spin.setValue(
                int(raw_age) if raw_age is not None else _DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE
            )
            self.city_tax_children_check.setChecked(
                bool(getattr(settings, "city_tax_apply_to_children", False))
            )
            self.city_tax_infants_check.setChecked(
                bool(getattr(settings, "city_tax_apply_to_infants", False))
            )

    def load_settings(self):
        """Carica le impostazioni generali dal Server tramite cache HTTP (`load_settings`)."""
        CatalogHttpCache.load_all(force_refresh=True)
        settings = CatalogHttpCache.get_system_settings()
        defaults_port = SettingsPageRegistry.get_general_defaults_port()
        if defaults_port is not None:
            defaults_port.load_defaults(self, None, settings)
        self._populate_general_inputs(settings)
        srv_url = get_active_server_profile().server_url
        self.db_path_input.clear()
        for w_db in (self.db_path_input, self.db_browse_btn, self.db_reset_btn, self.db_checkpoint_btn):
            w_db.setEnabled(False)
        self.db_status_lbl.setText(
            self.tr("🌐 Connesso al Server HTTP ({url}) — database gestito sul Server").format(url=srv_url)
        )
        self.db_status_lbl.setStyleSheet("font-size: 11px; color: #2563eb; font-weight: bold;")
        self._rebuild_intro_tabs(None, settings)

    def save_settings(self):
        """Salva le impostazioni generali sul Server tramite API HTTP (`save_settings`)."""
        settings = CatalogHttpCache.get_system_settings()
        settings.hotel_name = self.hotel_name_input.text()
        settings.primary_archive_path = self.primary_path_input.text()
        settings.secondary_archive_path = self.secondary_path_input.text()
        settings.default_country_prefix = self.default_prefix_input.text().strip() or "+39"
        settings.default_quote_multi_option = self.default_multi_option_check.isChecked()
        if hasattr(self, "whatsapp_auto_send_check"):
            settings.whatsapp_auto_send_enter = self.whatsapp_auto_send_check.isChecked()
        settings.max_supplement_quantity = self.max_supp_qty_spin.value()
        if hasattr(self, "city_tax_rate_spin"):
            settings.city_tax_rate_per_person_night = round(float(self.city_tax_rate_spin.value()), 2)
        if hasattr(self, "city_tax_max_nights_spin"):
            settings.city_tax_max_nights = int(self.city_tax_max_nights_spin.value())
        if hasattr(self, "city_tax_exempt_age_spin"):
            settings.city_tax_exempt_under_age = int(self.city_tax_exempt_age_spin.value())
        if hasattr(self, "city_tax_children_check"):
            settings.city_tax_apply_to_children = bool(self.city_tax_children_check.isChecked())
        if hasattr(self, "city_tax_infants_check"):
            settings.city_tax_apply_to_infants = bool(self.city_tax_infants_check.isChecked())

        for code, q_edit in self.intro_inputs.items():
            settings.set_localized("intro_text", code, q_edit.toPlainText())
        for code, c_edit in self.conf_intro_inputs.items():
            settings.set_localized("confirmation_intro_text", code, c_edit.toPlainText())

        defaults_port = SettingsPageRegistry.get_general_defaults_port()
        if defaults_port is not None:
            defaults_port.save_defaults(self, None, settings)

        patch_fields = (
            "hotel_name",
            "primary_archive_path",
            "secondary_archive_path",
            "default_country_prefix",
            "default_quote_multi_option",
            "whatsapp_auto_send_enter",
            "max_supplement_quantity",
            "default_rate_plan_id",
            "default_rate_plan_group_id",
            "default_board_basis_id",
            "default_payment_method_id",
            "default_payment_method_group_id",
            "default_quote_ending_id",
            "default_quote_ending_group_id",
            "default_confirmation_ending_id",
            "default_confirmation_ending_group_id",
            "validity_days_before_checkin",
            "city_tax_rate_per_person_night",
            "city_tax_max_nights",
            "city_tax_exempt_under_age",
            "city_tax_apply_to_children",
            "city_tax_apply_to_infants",
        )
        payload: dict[str, Any] = {
            k: getattr(settings, k, None) for k in patch_fields if k in settings.raw or hasattr(settings, k)
        }
        payload["translations"] = extract_item_translations(settings)
        try:
            get_shared_api_client().core.update_system_settings(payload)
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile salvare le impostazioni sul Server:\n{error}").format(error=str(exc)),
            )
            return
        CatalogHttpCache.invalidate()

        from ui.shell.i18n_qt import TranslationManager
        from core.config import get_configured_ui_language

        chosen_lang = self.ui_language_combo.currentData()
        if chosen_lang and chosen_lang != get_configured_ui_language():
            TranslationManager.set_language(chosen_lang)

        QMessageBox.information(
            self, self.tr("Success"), self.tr("Settings saved successfully.")
        )
        self.load_settings()
        _notify_generator_refresh()
