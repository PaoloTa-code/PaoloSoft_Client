"""Modulo `ui/settings/general_mixin.py` dedicato a generale mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import os
from typing import Any
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client import get_shared_api_client
from api_sdk.client_config import get_active_server_profile
from api_sdk.remote_catalogs import CatalogHttpCache, extract_item_translations
from core.paths import resource_path
from .common import _get_supported_languages, _notify_generator_refresh
from .registry import SettingsPageRegistry
from .theme import (
    SETTINGS_SECTION_META,
    SettingsInfoBanner,
    SettingsSectionCard,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)

_DEFAULT_CITY_TAX_RATE = 1.50
_DEFAULT_CITY_TAX_MAX_NIGHTS = 10
_DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE = 14


class SettingsGeneralMixin:
    """Mixin funzionale `SettingsGeneralMixin` per la gestione di impostazioni generale mixin (del pannello Impostazioni dell'interfaccia PyQt6).
    """

    def setup_general_tab(self):
        """Esegue l'operazione di configurazione generale scheda UI (`setup_general_tab`) di `SettingsGeneralMixin`.
        """
        meta = SETTINGS_SECTION_META.get("general")

        self.save_btn = QPushButton(self.tr("Salva Impostazioni Generali"))
        self.save_btn.setObjectName("settingsPrimaryBtn")
        self.save_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_settings)
        self.save_btn_bottom = self.save_btn

        page_shell, layout, _title_lbl = build_settings_page_shell(
            self.tr("Impostazioni Generali e Predefiniti"),
            meta.subtitle if meta else "",
            accent_color=meta.accent_color if meta else "#0F2942",
            actions=[self.save_btn],
            scrollable=True,
        )

        # 1. Card: Dati Struttura e Interfaccia
        hotel_card = SettingsSectionCard(
            self.tr("Dati Struttura e Interfaccia"),
            accent_color="#0F2942",
            subtitle=self.tr("Intestazione dell'hotel sui documenti, lingua dell'applicazione e prefisso telefonico."),
        )
        hotel_grid = QGridLayout()
        hotel_grid.setHorizontalSpacing(14)
        hotel_grid.setVerticalSpacing(10)

        self.hotel_name_input = QLineEdit()
        self.hotel_name_input.setPlaceholderText(self.tr("es. Tre Fontane Luxury Resort"))
        self.ui_language_combo = QComboBox()
        configure_responsive_combo(self.ui_language_combo, min_chars=12)
        from ui.shell.i18n_qt import TranslationManager
        for code, name in TranslationManager.get_available_languages():
            self.ui_language_combo.addItem(name, code)
        self.default_prefix_input = QLineEdit("+39")
        self.default_prefix_input.setPlaceholderText("+39")

        hotel_grid.addWidget(make_field_block(self.tr("Nome Hotel / Struttura"), self.hotel_name_input), 0, 0, 1, 2)
        hotel_grid.addWidget(make_field_block(self.tr("Lingua Interfaccia (UI)"), self.ui_language_combo), 1, 0)
        hotel_grid.addWidget(
            make_field_block(self.tr("Prefisso Telefonico Predefinito (WhatsApp)"), self.default_prefix_input),
            1,
            1,
        )
        hotel_grid.setColumnStretch(0, 1)
        hotel_grid.setColumnStretch(1, 1)
        hotel_card.body_layout.addLayout(hotel_grid)
        layout.addWidget(hotel_card)

        # 2. Card: Connessione Server e Archiviazione PDF
        db_card = SettingsSectionCard(
            self.tr("Connessione Server e Archiviazione PDF"),
            accent_color="#0284C7",
            subtitle=self.tr("Il database Firebird 5.0 è gestito centralmente sul Server; configura le cartelle PDF condivise."),
        )
        self._db_status_banner = SettingsInfoBanner(
            self.tr("Connessione al Server HTTP in corso..."),
            tone="info",
        )
        self.db_status_lbl = self._db_status_banner.text_lbl
        db_card.body_layout.addWidget(self._db_status_banner)

        # Controlli legacy DB nascosti sul Thin Client (preservati per compatibilità con metodi esistenti)
        self._legacy_db_hidden = QWidget()
        self._legacy_db_hidden.setVisible(False)
        legacy_db_lay = QHBoxLayout(self._legacy_db_hidden)
        self.db_path_input = QLineEdit()
        self.db_browse_btn = QPushButton(self.tr("Sfoglia..."))
        self.db_browse_btn.clicked.connect(self._on_browse_db_path)
        self.db_reset_btn = QPushButton(self.tr("Ripristina Predefinito"))
        self.db_reset_btn.clicked.connect(self._on_reset_db_path)
        self.db_checkpoint_btn = QPushButton(self.tr("Verifica / Consolida DB"))
        self.db_checkpoint_btn.clicked.connect(self._on_checkpoint_database)
        for w_leg in (self.db_path_input, self.db_browse_btn, self.db_reset_btn, self.db_checkpoint_btn):
            legacy_db_lay.addWidget(w_leg)
        db_card.body_layout.addWidget(self._legacy_db_hidden)

        arch_grid = QGridLayout()
        arch_grid.setHorizontalSpacing(14)
        arch_grid.setVerticalSpacing(10)
        self.primary_path_input = QLineEdit()
        self.primary_path_input.setPlaceholderText(self.tr("es. \\\\SERVER\\Preventivi\\Archivio"))
        self.secondary_path_input = QLineEdit()
        self.secondary_path_input.setPlaceholderText(self.tr("Percorso secondario opzionale di backup PDF"))
        arch_grid.addWidget(make_field_block(self.tr("Percorso Archivio Primario (PDF)"), self.primary_path_input), 0, 0)
        arch_grid.addWidget(make_field_block(self.tr("Percorso Archivio Secondario (PDF)"), self.secondary_path_input), 0, 1)
        arch_grid.setColumnStretch(0, 1)
        arch_grid.setColumnStretch(1, 1)
        db_card.body_layout.addLayout(arch_grid)
        layout.addWidget(db_card)

        # 3. Card: Regole e Valori Predefiniti Preventivi e Conferme
        defaults_card = SettingsSectionCard(
            self.tr("Valori Predefiniti Preventivi e Conferme"),
            accent_color="#0F766E",
            subtitle=self.tr("Impostazioni precompilate automaticamente alla creazione di nuovi documenti FIT e Gruppi."),
        )

        top_rules_grid = QGridLayout()
        top_rules_grid.setHorizontalSpacing(14)
        top_rules_grid.setVerticalSpacing(10)

        self.default_board_basis_combo = QComboBox()
        configure_responsive_combo(self.default_board_basis_combo, min_chars=10)

        self.validity_rule_combo = QComboBox()
        configure_responsive_combo(self.validity_rule_combo, min_chars=10)
        self.validity_rule_combo.addItem(self.tr("Stesso giorno del Check-in (max Check-in)"), 0)
        self.validity_rule_combo.addItem(self.tr("Almeno 1 giorno prima del Check-in"), 1)
        self.validity_rule_combo.addItem(self.tr("Almeno 2 giorni prima del Check-in"), 2)
        self.validity_rule_combo.addItem(self.tr("Almeno 3 giorni prima del Check-in"), 3)
        self.validity_rule_combo.addItem(self.tr("Almeno 7 giorni prima del Check-in"), 7)

        self.max_supp_qty_spin = QSpinBox()
        self.max_supp_qty_spin.setRange(1, 999)
        self.max_supp_qty_spin.setValue(20)
        self.max_supp_qty_spin.setToolTip(
            self.tr("Quantità massima selezionabile per i supplementi nel generatore preventivi.")
        )

        top_rules_grid.addWidget(make_field_block(self.tr("Trattamento Predefinito"), self.default_board_basis_combo), 0, 0)
        top_rules_grid.addWidget(make_field_block(self.tr("Scadenza Massima Offerta"), self.validity_rule_combo), 0, 1)
        top_rules_grid.addWidget(make_field_block(self.tr("Quantità Massima Supplementi"), self.max_supp_qty_spin), 0, 2)
        top_rules_grid.setColumnStretch(0, 2)
        top_rules_grid.setColumnStretch(1, 2)
        top_rules_grid.setColumnStretch(2, 1)
        defaults_card.body_layout.addLayout(top_rules_grid)

        checks_box = QFrame()
        checks_box.setObjectName("settingsSubCard")
        checks_lay = QVBoxLayout(checks_box)
        checks_lay.setContentsMargins(12, 10, 12, 10)
        checks_lay.setSpacing(6)

        self.default_multi_option_check = QCheckBox(
            self.tr("Preventivo individuale a Proposte Alternative (scelta tra più soluzioni)")
        )
        self.default_multi_option_check.setToolTip(
            self.tr("Se attivo, i nuovi preventivi individuali aprono la modalità 'Proposte alternative' di default.")
        )
        self.whatsapp_auto_send_check = QCheckBox(
            self.tr("Invia automaticamente messaggi WhatsApp Desktop (simula pressione Invio)")
        )
        self.whatsapp_auto_send_check.setToolTip(
            self.tr(
                "Se attivo, il sistema simula la pressione del tasto Invio su WhatsApp Desktop per preventivi, "
                "conferme e notifiche di rilascio opzioni."
            )
        )
        checks_lay.addWidget(self.default_multi_option_check)
        checks_lay.addWidget(self.whatsapp_auto_send_check)
        defaults_card.body_layout.addWidget(checks_box)

        # Confronto affiancato: Individuali (FIT) vs Gruppi
        dual_grid = QGridLayout()
        dual_grid.setHorizontalSpacing(14)
        dual_grid.setVerticalSpacing(0)

        ind_box = QFrame()
        ind_box.setObjectName("settingsSubCard")
        ind_lay = QVBoxLayout(ind_box)
        ind_lay.setContentsMargins(14, 12, 14, 12)
        ind_lay.setSpacing(8)
        ind_title = QLabel(self.tr("Individuali (FIT)"))
        ind_title.setStyleSheet(
            "color: #0F2942; font-size: 12.5px; font-weight: 700; "
            "border-bottom: 1px solid #E2E8F0; padding-bottom: 5px; background-color: transparent;"
        )
        ind_lay.addWidget(ind_title)

        self.default_rate_plan_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_payment_method_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_quote_ending_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_confirmation_ending_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_validity_ind_check = QCheckBox(self.tr("Includi clausola Scadenza Offerta di default"))

        ind_lay.addWidget(make_field_block(self.tr("Piano Tariffario"), self.default_rate_plan_combo))
        ind_lay.addWidget(make_field_block(self.tr("Metodo di Pagamento"), self.default_payment_method_combo))
        ind_lay.addWidget(make_field_block(self.tr("Chiusura Preventivo"), self.default_quote_ending_combo))
        ind_lay.addWidget(make_field_block(self.tr("Chiusura Conferma"), self.default_confirmation_ending_combo))
        ind_lay.addWidget(self.default_validity_ind_check)

        grp_box = QFrame()
        grp_box.setObjectName("settingsSubCard")
        grp_lay = QVBoxLayout(grp_box)
        grp_lay.setContentsMargins(14, 12, 14, 12)
        grp_lay.setSpacing(8)
        grp_title = QLabel(self.tr("Gruppi"))
        grp_title.setStyleSheet(
            "color: #0F2942; font-size: 12.5px; font-weight: 700; "
            "border-bottom: 1px solid #E2E8F0; padding-bottom: 5px; background-color: transparent;"
        )
        grp_lay.addWidget(grp_title)

        self.default_rate_plan_group_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_payment_method_group_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_quote_ending_group_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_confirmation_ending_group_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.default_validity_grp_check = QCheckBox(self.tr("Includi clausola Scadenza Offerta per Gruppi"))

        grp_lay.addWidget(make_field_block(self.tr("Piano Tariffario Gruppi"), self.default_rate_plan_group_combo))
        grp_lay.addWidget(make_field_block(self.tr("Metodo Pagamento Gruppi"), self.default_payment_method_group_combo))
        grp_lay.addWidget(make_field_block(self.tr("Chiusura Preventivo Gruppi"), self.default_quote_ending_group_combo))
        grp_lay.addWidget(make_field_block(self.tr("Chiusura Conferma Gruppi"), self.default_confirmation_ending_group_combo))
        grp_lay.addWidget(self.default_validity_grp_check)

        dual_grid.addWidget(ind_box, 0, 0)
        dual_grid.addWidget(grp_box, 0, 1)
        dual_grid.setColumnStretch(0, 1)
        dual_grid.setColumnStretch(1, 1)
        defaults_card.body_layout.addLayout(dual_grid)
        layout.addWidget(defaults_card)

        # 4. Card: Tassa di Soggiorno (Regolamento Comunale)
        city_tax_card = SettingsSectionCard(
            self.tr("Tassa di Soggiorno (Regolamento Comunale)"),
            accent_color="#0F766E",
            subtitle=self.tr(
                "Regole applicate quando si attiva 'Includi Tassa di Soggiorno nel totale' "
                "(predefinito Comune di Portici — Del. C.C. n. 6/2024: € 1,50/pers./notte, max 10 notti, esenti < 14 anni)."
            ),
        )
        tax_grid = QGridLayout()
        tax_grid.setHorizontalSpacing(14)
        tax_grid.setVerticalSpacing(10)

        self.city_tax_rate_spin = QDoubleSpinBox()
        self.city_tax_rate_spin.setRange(0.0, 50.0)
        self.city_tax_rate_spin.setDecimals(2)
        self.city_tax_rate_spin.setSingleStep(0.50)
        self.city_tax_rate_spin.setValue(_DEFAULT_CITY_TAX_RATE)
        self.city_tax_rate_spin.setSuffix(self.tr(" € / pers. / notte"))
        self.city_tax_rate_spin.setAccessibleName(self.tr("Tariffa Tassa di Soggiorno"))
        self.city_tax_rate_spin.setToolTip(
            self.tr("Importo unitario dell'imposta di soggiorno per singolo ospite imponibile e per notte.")
        )

        self.city_tax_max_nights_spin = QSpinBox()
        self.city_tax_max_nights_spin.setRange(0, 365)
        self.city_tax_max_nights_spin.setValue(_DEFAULT_CITY_TAX_MAX_NIGHTS)
        self.city_tax_max_nights_spin.setSpecialValueText(self.tr("Nessun limite (0)"))
        self.city_tax_max_nights_spin.setSuffix(self.tr(" notti"))
        self.city_tax_max_nights_spin.setAccessibleName(self.tr("Numero Massimo Notti Tassabili"))
        self.city_tax_max_nights_spin.setToolTip(
            self.tr("Numero massimo di notti consecutive soggette a imposta di soggiorno (0 = nessun tetto).")
        )

        self.city_tax_exempt_age_spin = QSpinBox()
        self.city_tax_exempt_age_spin.setRange(0, 99)
        self.city_tax_exempt_age_spin.setValue(_DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE)
        self.city_tax_exempt_age_spin.setSpecialValueText(self.tr("Nessuna esenzione (0)"))
        self.city_tax_exempt_age_spin.setSuffix(self.tr(" anni"))
        self.city_tax_exempt_age_spin.setAccessibleName(self.tr("Età Esenzione Minori"))
        self.city_tax_exempt_age_spin.setToolTip(
            self.tr("Età entro cui i minori sono esenti dall'imposta (mostrata nella dicitura sui documenti).")
        )

        tax_grid.addWidget(make_field_block(self.tr("Tariffa Giornaliera"), self.city_tax_rate_spin), 0, 0)
        tax_grid.addWidget(make_field_block(self.tr("Limite Notti Consecutive"), self.city_tax_max_nights_spin), 0, 1)
        tax_grid.addWidget(make_field_block(self.tr("Esenzione Minori entro"), self.city_tax_exempt_age_spin), 0, 2)
        tax_grid.setColumnStretch(0, 1)
        tax_grid.setColumnStretch(1, 1)
        tax_grid.setColumnStretch(2, 1)
        city_tax_card.body_layout.addLayout(tax_grid)

        exempt_checks_row = QHBoxLayout()
        exempt_checks_row.setContentsMargins(0, 2, 0, 0)
        exempt_checks_row.setSpacing(20)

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
        exempt_checks_row.addStretch(1)
        city_tax_card.body_layout.addLayout(exempt_checks_row)
        layout.addWidget(city_tax_card)

        # 5. Card: Testi Introduttivi Documento (Multilingua, collassabile)
        intro_card = SettingsSectionCard(
            self.tr("Testi Introduttivi Documento (Multilingua)"),
            accent_color="#475569",
            subtitle=self.tr("Paragrafi di apertura stampati su Preventivi e Conferme per ogni lingua configurata."),
            collapsible=True,
            collapsed=False,
        )
        self.intro_inputs: dict[str, QTextEdit] = {}
        self.conf_intro_inputs: dict[str, QTextEdit] = {}
        self.intro_lang_tabs = QTabWidget()
        intro_card.body_layout.addWidget(self.intro_lang_tabs)
        layout.addWidget(intro_card)
        layout.addStretch(1)

        tab_layout = QVBoxLayout(self.general_tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(page_shell)

        install_settings_wheel_guard(page_shell)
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
            page.setObjectName("settingsTransparentBox")
            p_lay = QVBoxLayout(page)
            p_lay.setContentsMargins(12, 12, 12, 12)
            p_lay.setSpacing(10)

            q_edit = QTextEdit()
            q_edit.setAcceptRichText(False)
            q_edit.setMinimumHeight(74)
            q_edit.setMaximumHeight(96)
            c_edit = QTextEdit()
            c_edit.setAcceptRichText(False)
            c_edit.setMinimumHeight(74)
            c_edit.setMaximumHeight(96)
            if settings:
                q_edit.setPlainText(settings.get_raw_localized("intro_text", code))
                c_edit.setPlainText(
                    settings.get_raw_localized("confirmation_intro_text", code)
                )
            self.intro_inputs[code] = q_edit
            self.conf_intro_inputs[code] = c_edit
            p_lay.addWidget(make_field_block(self.tr("Introduzione Preventivo ({code})").format(code=code), q_edit))
            p_lay.addWidget(make_field_block(self.tr("Introduzione Conferma ({code})").format(code=code), c_edit))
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
            self.tr("<b>Server HTTP attivo:</b> {url} — Database Firebird 5.0 gestito centralmente dal Server.").format(
                url=srv_url
            )
        )
        if hasattr(self, "_db_status_banner"):
            self._db_status_banner.set_tone("info")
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
            self,
            self.tr("Impostazioni Salvate"),
            self.tr("Le impostazioni generali sono state salvate con successo."),
        )
        self.load_settings()
        _notify_generator_refresh()
