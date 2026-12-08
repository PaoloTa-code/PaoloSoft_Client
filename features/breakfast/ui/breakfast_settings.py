"""Modulo `features/breakfast/ui/breakfast_settings.py` dedicato a colazioni impostazioni (del modulo Report Colazioni)."""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from features.breakfast.config import (
    DEFAULT_BREAKFAST_EMAIL_TEMPLATE,
    DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE,
    DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE,
    load_breakfast_settings,
    save_breakfast_settings_batch,
)


class SettingsBreakfastMixin:
    """Mixin funzionale `SettingsBreakfastMixin` per la gestione di impostazioni colazioni mixin (del modulo Report Colazioni).
    """

    def setup_breakfast_tab(self) -> QScrollArea:
        """Esegue l'operazione di configurazione colazioni scheda UI (`setup_breakfast_tab`) di `SettingsBreakfastMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(14)
        layout.setContentsMargins(16, 16, 16, 16)

        header_box = QVBoxLayout()
        header_title = QLabel(self.tr("<b>🥐 Configurazione Report Colazioni & Pasti</b>"))
        header_title.setStyleSheet("font-size: 14px; color: #0f172a;")
        header_desc = QLabel(
            self.tr(
                "Configura il percorso del file Excel settimanale (supporta cartelle condivise di rete), "
                "gli indirizzi email dei destinatari, le fasce d'età e le tariffe unitarie per le colazioni."
            )
        )
        header_desc.setWordWrap(True)
        header_desc.setStyleSheet("font-size: 11px; color: #64748b;")
        header_box.addWidget(header_title)
        header_box.addWidget(header_desc)
        layout.addLayout(header_box)

        # File & Email / WhatsApp Group
        files_group = QGroupBox(self.tr("File Settimanale, Destinatari & Canale Predefinito"))
        files_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
        files_layout = QFormLayout(files_group)
        files_layout.setSpacing(10)

        excel_row = QHBoxLayout()
        self.pms_breakfast_excel_input = QLineEdit()
        self.pms_breakfast_excel_input.setPlaceholderText(
            r"es. C:\hotel\Copia di Colazionii.xlsx o \\server\condivisa\Colazioni.xlsx"
        )
        browse_btn = QPushButton(self.tr("Sfoglia..."))
        browse_btn.clicked.connect(self._on_browse_breakfast_excel_file)
        excel_row.addWidget(self.pms_breakfast_excel_input, 1)
        excel_row.addWidget(browse_btn)
        files_layout.addRow(self.tr("Percorso File Excel/CSV:"), excel_row)

        from core.property_profile import get_property_profile

        profile = get_property_profile()
        self.pms_breakfast_delivery_channel_combo = QComboBox()
        self.pms_breakfast_delivery_channel_combo.addItem(self.tr("Email"), "email")
        self.pms_breakfast_delivery_channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.pms_breakfast_delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")
        files_layout.addRow(
            self.tr("Canale Predefinito Report Giornaliero:"),
            self.pms_breakfast_delivery_channel_combo,
        )

        self.pms_breakfast_email_input = QLineEdit()
        self.pms_breakfast_email_input.setPlaceholderText(profile.restaurant_email_placeholder)
        files_layout.addRow(self.tr("Destinatari Email Report:"), self.pms_breakfast_email_input)

        self.pms_breakfast_whatsapp_input = QLineEdit()
        self.pms_breakfast_whatsapp_input.setPlaceholderText(
            "+39 333 1111111, +39 334 2222222, +39 335 3333333 (separati da virgola — nessun limite)"
        )
        self.pms_breakfast_whatsapp_input.setToolTip(
            self.tr("Inserisci uno, due, tre o più numeri WhatsApp separati da virgola o punto e virgola.")
        )
        files_layout.addRow(self.tr("Destinatari WhatsApp Report:"), self.pms_breakfast_whatsapp_input)

        self.pms_breakfast_weekly_delivery_channel_combo = QComboBox()
        self.pms_breakfast_weekly_delivery_channel_combo.addItem(self.tr("Email"), "email")
        self.pms_breakfast_weekly_delivery_channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.pms_breakfast_weekly_delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")
        files_layout.addRow(
            self.tr("Canale Predefinito Chiusura Settimanale:"),
            self.pms_breakfast_weekly_delivery_channel_combo,
        )

        self.pms_breakfast_weekly_summary_email_input = QLineEdit()
        self.pms_breakfast_weekly_summary_email_input.setPlaceholderText(profile.admin_email_placeholder)
        files_layout.addRow(
            self.tr("Email Chiusura Settimanale (Screenshot Domenica):"),
            self.pms_breakfast_weekly_summary_email_input,
        )

        self.pms_breakfast_weekly_whatsapp_input = QLineEdit()
        self.pms_breakfast_weekly_whatsapp_input.setPlaceholderText(
            "+39 333 1111111, +39 334 2222222, +39 335 3333333 (separati da virgola — nessun limite)"
        )
        self.pms_breakfast_weekly_whatsapp_input.setToolTip(
            self.tr("Inserisci uno, due, tre o più numeri WhatsApp separati da virgola o punto e virgola.")
        )
        files_layout.addRow(
            self.tr("WhatsApp Chiusura Settimanale:"),
            self.pms_breakfast_weekly_whatsapp_input,
        )

        layout.addWidget(files_group)

        # Rules Group (Age & Prices)
        rules_group = QGroupBox(self.tr("Fasce d'Età & Tariffe Colazioni"))
        rules_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
        rules_layout = QFormLayout(rules_group)
        rules_layout.setSpacing(10)

        self.pms_breakfast_adult_age_spin = QSpinBox()
        self.pms_breakfast_adult_age_spin.setRange(1, 100)
        self.pms_breakfast_adult_age_spin.setValue(10)
        self.pms_breakfast_adult_age_spin.setSuffix(self.tr(" anni"))
        rules_layout.addRow(self.tr("Età Minima Adulti (>=):"), self.pms_breakfast_adult_age_spin)

        self.pms_breakfast_child_age_spin = QSpinBox()
        self.pms_breakfast_child_age_spin.setRange(0, 50)
        self.pms_breakfast_child_age_spin.setValue(3)
        self.pms_breakfast_child_age_spin.setSuffix(self.tr(" anni"))
        rules_layout.addRow(self.tr("Età Minima Bambini (>):"), self.pms_breakfast_child_age_spin)

        note_infant = QLabel(
            self.tr(
                "<i>Nota: Gli ospiti con età ≤ alla soglia minima bambini sono considerati neonati/infant "
                "e vengono completamente esclusi dal conteggio presenze e dal computo economico (0,00 €).</i>"
            )
        )
        note_infant.setStyleSheet("color: #64748b; font-size: 10px;")
        rules_layout.addRow("", note_infant)

        self.pms_breakfast_adult_price_spin = QDoubleSpinBox()
        self.pms_breakfast_adult_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_adult_price_spin.setDecimals(2)
        self.pms_breakfast_adult_price_spin.setValue(12.0)
        self.pms_breakfast_adult_price_spin.setPrefix("€ ")
        rules_layout.addRow(self.tr("Quota Adulto:"), self.pms_breakfast_adult_price_spin)

        self.pms_breakfast_child_price_spin = QDoubleSpinBox()
        self.pms_breakfast_child_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_child_price_spin.setDecimals(2)
        self.pms_breakfast_child_price_spin.setValue(6.0)
        self.pms_breakfast_child_price_spin.setPrefix("€ ")
        rules_layout.addRow(self.tr("Quota Bambino:"), self.pms_breakfast_child_price_spin)

        self.pms_breakfast_box_price_spin = QDoubleSpinBox()
        self.pms_breakfast_box_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_box_price_spin.setDecimals(2)
        self.pms_breakfast_box_price_spin.setValue(6.0)
        self.pms_breakfast_box_price_spin.setPrefix("€ ")
        rules_layout.addRow(self.tr("Quota Box Colazione:"), self.pms_breakfast_box_price_spin)

        self.pms_breakfast_room_service_price_spin = QDoubleSpinBox()
        self.pms_breakfast_room_service_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_room_service_price_spin.setDecimals(2)
        self.pms_breakfast_room_service_price_spin.setValue(DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE)
        self.pms_breakfast_room_service_price_spin.setPrefix("€ ")
        rules_layout.addRow(self.tr("Quota Room Service:"), self.pms_breakfast_room_service_price_spin)

        note_rs = QLabel(
            self.tr(
                "<i>Nota: Il Room Service è un supplemento per servizio in camera applicabile solo alle camere "
                "con almeno una colazione attiva (B&amp;B o extra aggiunta). È possibile sovrascrivere la tariffa "
                "nella finestra del Report Colazioni &amp; Pasti (a livello di report o per singola camera).</i>"
            )
        )
        note_rs.setWordWrap(True)
        note_rs.setStyleSheet("color: #64748b; font-size: 10px;")
        rules_layout.addRow("", note_rs)

        layout.addWidget(rules_group)

        # TeamSystem POS Mapping Group
        pos_group = QGroupBox(self.tr("Collegamento Articoli POS TeamSystem"))
        pos_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
        pos_layout = QFormLayout(pos_group)
        pos_layout.setSpacing(10)

        extra_row = QHBoxLayout()
        self.pms_extra_breakfast_pos_combo = QComboBox()
        extra_apply_btn = QPushButton(self.tr("Applica tariffa"))
        extra_apply_btn.clicked.connect(self._apply_extra_breakfast_pos_price)
        extra_row.addWidget(self.pms_extra_breakfast_pos_combo, 1)
        extra_row.addWidget(extra_apply_btn)
        pos_layout.addRow(self.tr("Articolo POS Colazione Extra:"), extra_row)

        rs_row = QHBoxLayout()
        self.pms_room_service_pos_combo = QComboBox()
        rs_apply_btn = QPushButton(self.tr("Applica tariffa"))
        rs_apply_btn.clicked.connect(self._apply_room_service_pos_price)
        rs_row.addWidget(self.pms_room_service_pos_combo, 1)
        rs_row.addWidget(rs_apply_btn)
        pos_layout.addRow(self.tr("Articolo POS Room Service:"), rs_row)

        note_pos = QLabel(
            self.tr(
                "<i>Se non collegato, PaoloSoft usa il fallback automatico per reparto "
                "('Colazione Extra' / 'Servizi'). La tariffa effettiva resta sempre modificabile nella tabella colazioni.</i>"
            )
        )
        note_pos.setWordWrap(True)
        note_pos.setStyleSheet("color: #64748b; font-size: 10px;")
        pos_layout.addRow("", note_pos)

        layout.addWidget(pos_group)

        # Email Template Group
        template_group = QGroupBox(self.tr("Modello Testo Email Colazioni & Segnaposto"))
        template_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
        template_layout = QVBoxLayout(template_group)
        template_layout.setSpacing(8)

        tpl_desc = QLabel(
            self.tr(
                "Personalizza il testo del messaggio email con cui viene trasmesso il report colazioni. "
                "I seguenti segnaposto verranno sostituiti automaticamente con i dati reali del giorno:\n"
                "• <b>{data_colazione}</b> : Data della colazione (es. martedì 10/11/2026)\n"
                "• <b>{data_rilevazione}</b> : Data odierna di rilevazione/estrazione del report\n"
                "• <b>{camere_in_attesa}</b> : Dicitura automatica sulle camere che devono ancora effettuare il check-in\n"
                "• <b>{elenco_camere_in_attesa}</b> : Elenco sintetico delle sole camere senza check-in (es. '#102, #305')\n"
                "• <b>{totale_camere}</b> : Totale camere con colazione\n"
                "• <b>{totale_pax}</b> : Totale persone/coperti colazione\n"
                "• <b>{forecast_7_giorni}</b> : Riepilogo colazioni prossimi 7 giorni senza Room Only (aggiunto in automatico se omesso)\n"
                "• <b>{nome_hotel}</b> : Nome della struttura ricettiva\n"
                "<i>Nota: La firma dell'operatore viene aggiunta dinamicamente in calce tramite il selettore 'Firma Operatore' nel dialogo d'invio.</i>"
            )
        )
        tpl_desc.setStyleSheet("color: #475569; font-size: 11px;")
        tpl_desc.setWordWrap(True)
        template_layout.addWidget(tpl_desc)

        self.pms_breakfast_email_template_edit = QTextEdit()
        self.pms_breakfast_email_template_edit.setAcceptRichText(False)
        self.pms_breakfast_email_template_edit.setMinimumHeight(120)
        self.pms_breakfast_email_template_edit.setStyleSheet(
            "padding: 8px; font-size: 12px; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        template_layout.addWidget(self.pms_breakfast_email_template_edit)

        tpl_btns = QHBoxLayout()
        from core.ui_ports import apply_button_style

        reset_tpl_btn = QPushButton(self.tr("Ripristina Testo Predefinito"))
        apply_button_style(
            reset_tpl_btn,
            "#f1f5f9",
            fg="#334155",
            border="#cbd5e1",
            padding_v=5,
            padding_h=12,
            radius=4,
            font_weight="normal",
            font_size=11,
        )
        reset_tpl_btn.clicked.connect(self._reset_breakfast_email_template)
        tpl_btns.addWidget(reset_tpl_btn)
        tpl_btns.addStretch()
        template_layout.addLayout(tpl_btns)

        layout.addWidget(template_group)

        # Morning Update / Delta Template Group (05:00 AM scheduled alert)
        update_tpl_group = QGroupBox(self.tr("Modello Messaggio Aggiornamento / Variazioni (es. ore 05:00)"))
        update_tpl_group.setStyleSheet("QGroupBox { font-weight: bold; font-size: 12px; color: #0f172a; }")
        upd_layout = QVBoxLayout(update_tpl_group)
        upd_layout.setSpacing(8)

        upd_desc = QLabel(
            self.tr(
                "Testo personalizzabile inviato automaticamente dal task mattutino (es. 05:00) quando vengono rilevate "
                "variazioni rispetto al report del pomeriggio precedente (es. puoi aggiungere: "
                "<i>\"Troverai il nuovo Report Colazioni cartaceo sul desk del bar.\"</i>).\n"
                "Segnaposto supportati:\n"
                "• <b>{data_colazione}</b>, <b>{ora_invio}</b>, <b>{ora_precedente}</b>, <b>{nome_hotel}</b>\n"
                "• <b>{riepilogo_variazioni}</b> : Blocco completo con camere aggiunte, modificate e rimosse\n"
                "• <b>{camere_aggiunte}</b> : Elenco sintetico camere nuove con numero e pax (es. #104 (2A), #208 (1A))\n"
                "• <b>{camere_modificate}</b>, <b>{camere_rimosse}</b> : Elenco camere modificate o rimosse/escluse\n"
                "• <b>{totale_precedente}</b>, <b>{totale_attuale}</b>, <b>{totale_camere}</b>, <b>{totale_pax}</b>, <b>{delta_camere}</b>, <b>{delta_pax}</b>\n"
                "• <b>{forecast_7_giorni}</b> : Riepilogo colazioni prossimi 7 giorni senza Room Only (aggiunto in automatico se omesso)\n"
                "• <b>{note_escluse}</b> : Nota separata su eventuali no-show o partenze anticipate senza BOX"
            )
        )
        upd_desc.setStyleSheet("color: #475569; font-size: 11px;")
        upd_desc.setWordWrap(True)
        upd_layout.addWidget(upd_desc)

        self.pms_breakfast_update_email_template_edit = QTextEdit()
        self.pms_breakfast_update_email_template_edit.setAcceptRichText(False)
        self.pms_breakfast_update_email_template_edit.setMinimumHeight(140)
        self.pms_breakfast_update_email_template_edit.setStyleSheet(
            "padding: 8px; font-size: 12px; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        upd_layout.addWidget(self.pms_breakfast_update_email_template_edit)

        upd_btns = QHBoxLayout()
        reset_upd_btn = QPushButton(self.tr("Ripristina Testo Predefinito Aggiornamento"))
        apply_button_style(
            reset_upd_btn,
            "#f1f5f9",
            fg="#334155",
            border="#cbd5e1",
            padding_v=5,
            padding_h=12,
            radius=4,
            font_weight="normal",
            font_size=11,
        )
        reset_upd_btn.clicked.connect(self._reset_breakfast_update_email_template)
        upd_btns.addWidget(reset_upd_btn)
        upd_btns.addStretch()
        upd_layout.addLayout(upd_btns)

        layout.addWidget(update_tpl_group)
        layout.addStretch()

        # Standalone save footer bar for Breakfast Settings
        footer_bar = QHBoxLayout()
        self.save_breakfast_btn = QPushButton(self.tr("💾 Salva Impostazioni Colazioni"))
        apply_button_style(
            self.save_breakfast_btn,
            "#16a34a",
            padding_v=8,
            padding_h=18,
            radius=5,
            font_size=12,
        )
        self.save_breakfast_btn.clicked.connect(lambda: self.save_breakfast_settings(silent=False))
        footer_bar.addWidget(self.save_breakfast_btn)

        self.breakfast_status_lbl = QLabel("")
        self.breakfast_status_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        footer_bar.addWidget(self.breakfast_status_lbl, stretch=1)
        layout.addLayout(footer_bar)

        scroll.setWidget(container)
        return scroll

    def _reset_breakfast_email_template(self) -> None:
        """Rimuove o azzera colazioni email modello (template) (`_reset_breakfast_email_template`) di `SettingsBreakfastMixin`.
        """
        if hasattr(self, "pms_breakfast_email_template_edit"):
            self.pms_breakfast_email_template_edit.setPlainText(DEFAULT_BREAKFAST_EMAIL_TEMPLATE)

    def _reset_breakfast_update_email_template(self) -> None:
        """Rimuove o azzera colazioni aggiornamento email modello (template) (`_reset_breakfast_update_email_template`) di `SettingsBreakfastMixin`.
        """
        if hasattr(self, "pms_breakfast_update_email_template_edit"):
            self.pms_breakfast_update_email_template_edit.setPlainText(
                DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE
            )

    def _on_browse_breakfast_excel_file(self) -> None:
        """Gestisce l'evento o il callback relativo a browse colazioni Excel file (`_on_browse_breakfast_excel_file`) di `SettingsBreakfastMixin`.
        """
        curr = self.pms_breakfast_excel_input.text().strip()
        chosen, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Seleziona o crea file Excel/CSV Settimanale Colazioni"),
            curr or "Copia di Colazionii.xlsx",
            self.tr("File Excel (*.xlsx);;File CSV (*.csv);;Tutti i file (*.*)"),
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if chosen:
            self.pms_breakfast_excel_input.setText(chosen)

    def load_breakfast_settings(self) -> None:
        """Carica e inizializza colazioni impostazioni (`load_breakfast_settings`) di `SettingsBreakfastMixin`.
        """
        cfg = load_breakfast_settings()
        if hasattr(self, "pms_breakfast_excel_input"):
            self.pms_breakfast_excel_input.setText(cfg["breakfast_excel_path"])
        if hasattr(self, "pms_breakfast_delivery_channel_combo"):
            idx = self.pms_breakfast_delivery_channel_combo.findData(cfg["breakfast_delivery_channel"])
            self.pms_breakfast_delivery_channel_combo.setCurrentIndex(max(0, idx))
        if hasattr(self, "pms_breakfast_email_input"):
            self.pms_breakfast_email_input.setText(cfg["breakfast_email_recipients"])
        if hasattr(self, "pms_breakfast_whatsapp_input"):
            self.pms_breakfast_whatsapp_input.setText(cfg["breakfast_whatsapp_recipients"])
        if hasattr(self, "pms_breakfast_weekly_delivery_channel_combo"):
            idx_wk = self.pms_breakfast_weekly_delivery_channel_combo.findData(
                cfg["breakfast_weekly_delivery_channel"]
            )
            self.pms_breakfast_weekly_delivery_channel_combo.setCurrentIndex(max(0, idx_wk))
        if hasattr(self, "pms_breakfast_weekly_summary_email_input"):
            self.pms_breakfast_weekly_summary_email_input.setText(
                cfg["breakfast_weekly_summary_recipients"]
            )
        if hasattr(self, "pms_breakfast_weekly_whatsapp_input"):
            self.pms_breakfast_weekly_whatsapp_input.setText(cfg["breakfast_weekly_whatsapp_recipients"])
        if hasattr(self, "pms_breakfast_adult_age_spin"):
            self.pms_breakfast_adult_age_spin.setValue(cfg["breakfast_min_adult_age"])
        if hasattr(self, "pms_breakfast_child_age_spin"):
            self.pms_breakfast_child_age_spin.setValue(cfg["breakfast_min_child_age"])
        if hasattr(self, "pms_breakfast_adult_price_spin"):
            self.pms_breakfast_adult_price_spin.setValue(cfg["breakfast_adult_price"])
        if hasattr(self, "pms_breakfast_child_price_spin"):
            self.pms_breakfast_child_price_spin.setValue(cfg["breakfast_child_price"])
        if hasattr(self, "pms_breakfast_box_price_spin"):
            self.pms_breakfast_box_price_spin.setValue(cfg["breakfast_box_price"])
        if hasattr(self, "pms_breakfast_room_service_price_spin"):
            self.pms_breakfast_room_service_price_spin.setValue(cfg["breakfast_room_service_price"])
        if hasattr(self, "pms_breakfast_email_template_edit"):
            self.pms_breakfast_email_template_edit.setPlainText(cfg["breakfast_email_template"])
        if hasattr(self, "pms_breakfast_update_email_template_edit"):
            self.pms_breakfast_update_email_template_edit.setPlainText(
                cfg["breakfast_update_email_template"]
            )
        self._populate_breakfast_pos_combos(cfg)

    def _populate_breakfast_pos_combos(self, cfg: dict) -> None:
        """Popola le combobox degli articoli POS per Colazione Extra e Room Service (`_populate_breakfast_pos_combos`).

        Args:
            cfg (dict): Configurazione colazioni letta dal Server.
        """
        products = []
        try:
            from api_sdk.remote_catalogs import CatalogHttpCache

            cat = CatalogHttpCache.get_pos_catalog(force_refresh=False, allow_browser_refresh=False)
            products = [p for p in (getattr(cat, "products", ()) or ()) if bool(getattr(p, "active", True))]
        except Exception:
            products = []

        specs = (
            ("pms_extra_breakfast_pos_combo", "pms_extra_breakfast", "Colazione Extra"),
            ("pms_room_service_pos_combo", "pms_room_service", "Room Service"),
        )
        for attr_name, prefix, fallback_lbl in specs:
            combo = getattr(self, attr_name, None)
            if combo is None:
                continue
            saved_pid = str(cfg.get(f"{prefix}_product_id") or "").strip()
            saved_cid = str(cfg.get(f"{prefix}_category_id") or "").strip()
            saved_cname = str(cfg.get(f"{prefix}_category_name") or "").strip()
            saved_vid = str(cfg.get(f"{prefix}_vat_id") or "").strip()
            saved_desc = str(cfg.get(f"{prefix}_description") or "").strip()

            combo.blockSignals(True)
            combo.clear()
            combo.addItem(self.tr("-- Nessuno (usa fallback automatico) --"), None)
            found_idx = -1
            for p in products:
                meta = {
                    "product_id": str(getattr(p, "id", "") or "").strip(),
                    "category_id": str(getattr(p, "charge_category_id", "") or "").strip(),
                    "category_name": str(getattr(p, "charge_category_name", "") or "").strip(),
                    "vat_id": str(getattr(p, "vat_id", "") or "").strip(),
                    "description": str(getattr(p, "description", "") or "").strip(),
                    "unit_price_eur": float(getattr(p, "unit_price_eur", 0.0) or 0.0),
                }
                dept_tag = meta["category_name"] or "POS"
                combo.addItem(
                    f"{meta['description']} — € {meta['unit_price_eur']:.2f} ({dept_tag})",
                    meta,
                )
                if saved_pid and meta["product_id"] == saved_pid:
                    found_idx = combo.count() - 1
            if saved_pid and found_idx < 0:
                synthetic_meta = {
                    "product_id": saved_pid,
                    "category_id": saved_cid,
                    "category_name": saved_cname,
                    "vat_id": saved_vid,
                    "description": saved_desc or fallback_lbl,
                    "unit_price_eur": 0.0,
                }
                dept_tag = saved_cname or "POS"
                combo.addItem(
                    f"{synthetic_meta['description']} ({dept_tag} · salvato)",
                    synthetic_meta,
                )
                found_idx = combo.count() - 1
            combo.setCurrentIndex(max(0, found_idx))
            combo.blockSignals(False)

    def _apply_extra_breakfast_pos_price(self) -> None:
        """Applica la tariffa dell'articolo POS selezionato allo spinbox Quota Adulto (`_apply_extra_breakfast_pos_price`)."""
        combo = getattr(self, "pms_extra_breakfast_pos_combo", None)
        spin = getattr(self, "pms_breakfast_adult_price_spin", None)
        if combo is None or spin is None:
            return
        meta = combo.currentData()
        if isinstance(meta, dict) and float(meta.get("unit_price_eur") or 0.0) > 0.0:
            spin.setValue(float(meta["unit_price_eur"]))

    def _apply_room_service_pos_price(self) -> None:
        """Applica la tariffa dell'articolo POS selezionato allo spinbox Quota Room Service (`_apply_room_service_pos_price`)."""
        combo = getattr(self, "pms_room_service_pos_combo", None)
        spin = getattr(self, "pms_breakfast_room_service_price_spin", None)
        if combo is None or spin is None:
            return
        meta = combo.currentData()
        if isinstance(meta, dict) and float(meta.get("unit_price_eur") or 0.0) > 0.0:
            spin.setValue(float(meta["unit_price_eur"]))

    def save_breakfast_settings(self, silent: bool = False) -> None:
        """Salva in modo persistente colazioni impostazioni (`save_breakfast_settings`) di `SettingsBreakfastMixin`.

        Args:
            silent (bool): Parametro relativo a silenzioso (`silent`).
        """
        payload: dict[str, object] = {}
        if hasattr(self, "pms_breakfast_excel_input"):
            payload["breakfast_excel_path"] = self.pms_breakfast_excel_input.text().strip()
        if hasattr(self, "pms_breakfast_delivery_channel_combo"):
            ch = str(self.pms_breakfast_delivery_channel_combo.currentData() or "email").strip().lower()
            payload["breakfast_delivery_channel"] = ch if ch in ("email", "whatsapp", "both") else "email"
        if hasattr(self, "pms_breakfast_email_input"):
            payload["breakfast_email_recipients"] = self.pms_breakfast_email_input.text().strip()
        if hasattr(self, "pms_breakfast_whatsapp_input"):
            payload["breakfast_whatsapp_recipients"] = self.pms_breakfast_whatsapp_input.text().strip()
        if hasattr(self, "pms_breakfast_weekly_delivery_channel_combo"):
            wch = str(self.pms_breakfast_weekly_delivery_channel_combo.currentData() or "email").strip().lower()
            payload["breakfast_weekly_delivery_channel"] = wch if wch in ("email", "whatsapp", "both") else "email"
        if hasattr(self, "pms_breakfast_weekly_summary_email_input"):
            payload["breakfast_weekly_summary_recipients"] = self.pms_breakfast_weekly_summary_email_input.text().strip()
        if hasattr(self, "pms_breakfast_weekly_whatsapp_input"):
            payload["breakfast_weekly_whatsapp_recipients"] = self.pms_breakfast_weekly_whatsapp_input.text().strip()
        if hasattr(self, "pms_breakfast_adult_age_spin"):
            payload["breakfast_min_adult_age"] = max(1, min(int(self.pms_breakfast_adult_age_spin.value()), 100))
        if hasattr(self, "pms_breakfast_child_age_spin"):
            payload["breakfast_min_child_age"] = max(0, min(int(self.pms_breakfast_child_age_spin.value()), 50))
        if hasattr(self, "pms_breakfast_adult_price_spin"):
            payload["breakfast_adult_price"] = max(0.0, float(self.pms_breakfast_adult_price_spin.value()))
        if hasattr(self, "pms_breakfast_child_price_spin"):
            payload["breakfast_child_price"] = max(0.0, float(self.pms_breakfast_child_price_spin.value()))
        if hasattr(self, "pms_breakfast_box_price_spin"):
            payload["breakfast_box_price"] = max(0.0, float(self.pms_breakfast_box_price_spin.value()))
        if hasattr(self, "pms_breakfast_room_service_price_spin"):
            payload["breakfast_room_service_price"] = max(0.0, float(self.pms_breakfast_room_service_price_spin.value()))
        if hasattr(self, "pms_breakfast_email_template_edit"):
            payload["breakfast_email_template"] = self.pms_breakfast_email_template_edit.toPlainText().strip()
        if hasattr(self, "pms_breakfast_update_email_template_edit"):
            payload["breakfast_update_email_template"] = self.pms_breakfast_update_email_template_edit.toPlainText().strip()
        for attr_name, prefix in (
            ("pms_extra_breakfast_pos_combo", "pms_extra_breakfast"),
            ("pms_room_service_pos_combo", "pms_room_service"),
        ):
            combo = getattr(self, attr_name, None)
            if combo is None:
                continue
            meta = combo.currentData()
            if isinstance(meta, dict) and str(meta.get("product_id") or "").strip():
                payload[f"{prefix}_product_id"] = str(meta.get("product_id") or "").strip()
                payload[f"{prefix}_category_id"] = str(meta.get("category_id") or "").strip()
                payload[f"{prefix}_category_name"] = str(meta.get("category_name") or "").strip()
                payload[f"{prefix}_vat_id"] = str(meta.get("vat_id") or "").strip()
                payload[f"{prefix}_description"] = str(meta.get("description") or "").strip()
            else:
                payload[f"{prefix}_product_id"] = ""
                payload[f"{prefix}_category_id"] = ""
                payload[f"{prefix}_category_name"] = ""
                payload[f"{prefix}_vat_id"] = ""
                payload[f"{prefix}_description"] = ""

        if payload:
            save_breakfast_settings_batch(payload)

        if hasattr(self, "breakfast_status_lbl"):
            self.breakfast_status_lbl.setText(self.tr("✅ Impostazioni Colazioni salvate!"))
            self.breakfast_status_lbl.setStyleSheet(
                "color: #16a34a; font-weight: bold; font-size: 11px;"
            )
        if not silent:
            QMessageBox.information(
                self,
                self.tr("Impostazioni Colazioni"),
                self.tr("Le impostazioni del Report Colazioni sono state salvate correttamente."),
            )


class BreakfastSettingsPanel(QWidget, SettingsBreakfastMixin):
    """Componente grafico PyQt6 `BreakfastSettingsPanel` dedicato a colazioni impostazioni pannello (del modulo Report Colazioni).
    """


def register_breakfast_settings_tab(settings_host, **_kwargs) -> None:
    """Avvia, configura o prepara colazioni impostazioni scheda UI (`register_breakfast_settings_tab`) (del modulo Report Colazioni).

    Args:
        settings_host: Parametro relativo a impostazioni host (`settings_host`).
        **_kwargs: Parametro relativo a argomenti nominali (`_kwargs`).
    """
    panel = BreakfastSettingsPanel(settings_host)
    settings_host.pms_breakfast_panel = panel
    settings_host.load_breakfast_settings = panel.load_breakfast_settings
    settings_host.save_breakfast_settings = panel.save_breakfast_settings

    def _build_breakfast() -> QWidget:
        """Costruisce e restituisce colazioni (`_build_breakfast`) (del modulo Report Colazioni).

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        widget = panel.setup_breakfast_tab()
        panel.load_breakfast_settings()
        settings_host.pms_breakfast_tab = widget
        return widget

    def _save_if_built() -> None:
        """Salva in modo persistente se built (`_save_if_built`) (del modulo Report Colazioni)."""
        if hasattr(panel, "pms_breakfast_excel_input"):
            panel.save_breakfast_settings(silent=True)

    if hasattr(settings_host, "register_lazy_tab"):
        settings_host.register_lazy_tab(
            "breakfast",
            settings_host.tr("PMS: Report Colazioni"),
            _build_breakfast,
            attr_name="pms_breakfast_tab",
        )
    else:
        widget = _build_breakfast()
        settings_host.register_tab(
            "breakfast",
            widget,
            settings_host.tr("PMS: Report Colazioni"),
        )
    settings_host.register_load_hook("breakfast", lambda: hasattr(panel, "pms_breakfast_excel_input") and panel.load_breakfast_settings())
    settings_host.register_save_hook("pms", _save_if_built)
