"""Modulo `features/breakfast/ui/breakfast_settings.py` dedicato a colazioni impostazioni (del modulo Report Colazioni)."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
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
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from features.breakfast.config import (
    DEFAULT_BREAKFAST_EMAIL_TEMPLATE,
    DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE,
    DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE,
    load_breakfast_settings,
    save_breakfast_settings_batch,
)
from features.settings_ui_kit import (
    SettingsInfoBanner,
    SettingsSectionCard,
    apply_status_pill_style,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)


class SettingsBreakfastMixin:
    """Mixin funzionale `SettingsBreakfastMixin` per la gestione di impostazioni colazioni mixin (del modulo Report Colazioni).
    """

    def setup_breakfast_tab(self) -> QWidget:
        """Esegue l'operazione di configurazione colazioni scheda UI (`setup_breakfast_tab`) di `SettingsBreakfastMixin`.

        Returns:
            QWidget: Pagina shell configurata con barra azioni superiore fissa e card sezioni colazioni.
        """
        self.breakfast_status_lbl = QLabel("")
        self.breakfast_status_lbl.setVisible(False)

        self.save_breakfast_btn = QPushButton(self.tr("Salva Impostazioni Colazioni"))
        self.save_breakfast_btn.setObjectName("settingsPrimaryBtn")
        self.save_breakfast_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.save_breakfast_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_breakfast_btn.clicked.connect(lambda: self.save_breakfast_settings(silent=False))

        page, layout, _title_lbl = build_settings_page_shell(
            self.tr("Report Colazioni e Pasti"),
            self.tr(
                "Percorso Excel settimanale, destinatari Email/WhatsApp, fasce d'età, tariffe unitarie, articoli POS e modelli email."
            ),
            accent_color="#0F766E",
            badge_widget=self.breakfast_status_lbl,
            actions=[self.save_breakfast_btn],
            scrollable=True,
        )

        from core.property_profile import get_property_profile

        profile = get_property_profile()

        # Card 1: File Settimanale e Canali di Consegna
        files_card = SettingsSectionCard(
            self.tr("File Settimanale e Canali di Consegna"),
            accent_color="#0F766E",
            subtitle=self.tr("Supporta cartelle condivise LAN per l'Excel settimanale e recapiti distinti per invio giornaliero e chiusura domenica."),
        )

        excel_wrap = QWidget()
        excel_wrap.setObjectName("settingsTransparentBox")
        excel_row = QHBoxLayout(excel_wrap)
        excel_row.setContentsMargins(0, 0, 0, 0)
        excel_row.setSpacing(8)
        self.pms_breakfast_excel_input = QLineEdit()
        self.pms_breakfast_excel_input.setPlaceholderText(
            r"es. C:\hotel\Copia di Colazionii.xlsx o \\server\condivisa\Colazioni.xlsx"
        )
        browse_btn = QPushButton(self.tr("Sfoglia..."))
        browse_btn.setObjectName("settingsGhostBtn")
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(self._on_browse_breakfast_excel_file)
        excel_row.addWidget(self.pms_breakfast_excel_input, 1)
        excel_row.addWidget(browse_btn)
        files_card.body_layout.addWidget(make_field_block(self.tr("Percorso File Excel / CSV Settimanale"), excel_wrap))

        delivery_grid = QGridLayout()
        delivery_grid.setHorizontalSpacing(14)
        delivery_grid.setVerticalSpacing(0)

        daily_box = QFrame()
        daily_box.setObjectName("settingsSubCard")
        daily_lay = QVBoxLayout(daily_box)
        daily_lay.setContentsMargins(14, 12, 14, 12)
        daily_lay.setSpacing(8)
        daily_hdr = QLabel(self.tr("Report Giornaliero"))
        daily_hdr.setStyleSheet(
            "color: #0F2942; font-size: 12.5px; font-weight: 700; "
            "border-bottom: 1px solid #E2E8F0; padding-bottom: 5px; background-color: transparent;"
        )
        daily_lay.addWidget(daily_hdr)

        self.pms_breakfast_delivery_channel_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.pms_breakfast_delivery_channel_combo.addItem(self.tr("Email"), "email")
        self.pms_breakfast_delivery_channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.pms_breakfast_delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")

        self.pms_breakfast_email_input = QLineEdit()
        self.pms_breakfast_email_input.setPlaceholderText(profile.restaurant_email_placeholder)

        self.pms_breakfast_whatsapp_input = QLineEdit()
        self.pms_breakfast_whatsapp_input.setPlaceholderText("+39 333 1111111, +39 334 2222222")
        self.pms_breakfast_whatsapp_input.setToolTip(
            self.tr("Inserisci uno o più numeri WhatsApp separati da virgola o punto e virgola.")
        )

        daily_lay.addWidget(make_field_block(self.tr("Canale Predefinito"), self.pms_breakfast_delivery_channel_combo))
        daily_lay.addWidget(make_field_block(self.tr("Destinatari Email"), self.pms_breakfast_email_input))
        daily_lay.addWidget(make_field_block(self.tr("Destinatari WhatsApp"), self.pms_breakfast_whatsapp_input))

        weekly_box = QFrame()
        weekly_box.setObjectName("settingsSubCard")
        weekly_lay = QVBoxLayout(weekly_box)
        weekly_lay.setContentsMargins(14, 12, 14, 12)
        weekly_lay.setSpacing(8)
        weekly_hdr = QLabel(self.tr("Chiusura Settimanale (Domenica)"))
        weekly_hdr.setStyleSheet(
            "color: #0F2942; font-size: 12.5px; font-weight: 700; "
            "border-bottom: 1px solid #E2E8F0; padding-bottom: 5px; background-color: transparent;"
        )
        weekly_lay.addWidget(weekly_hdr)

        self.pms_breakfast_weekly_delivery_channel_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.pms_breakfast_weekly_delivery_channel_combo.addItem(self.tr("Email"), "email")
        self.pms_breakfast_weekly_delivery_channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.pms_breakfast_weekly_delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")

        self.pms_breakfast_weekly_summary_email_input = QLineEdit()
        self.pms_breakfast_weekly_summary_email_input.setPlaceholderText(profile.admin_email_placeholder)

        self.pms_breakfast_weekly_whatsapp_input = QLineEdit()
        self.pms_breakfast_weekly_whatsapp_input.setPlaceholderText("+39 333 1111111, +39 334 2222222")
        self.pms_breakfast_weekly_whatsapp_input.setToolTip(
            self.tr("Inserisci uno o più numeri WhatsApp separati da virgola o punto e virgola.")
        )

        weekly_lay.addWidget(
            make_field_block(self.tr("Canale Predefinito"), self.pms_breakfast_weekly_delivery_channel_combo)
        )
        weekly_lay.addWidget(
            make_field_block(self.tr("Destinatari Email (Screenshot)"), self.pms_breakfast_weekly_summary_email_input)
        )
        weekly_lay.addWidget(make_field_block(self.tr("Destinatari WhatsApp"), self.pms_breakfast_weekly_whatsapp_input))

        delivery_grid.addWidget(daily_box, 0, 0)
        delivery_grid.addWidget(weekly_box, 0, 1)
        delivery_grid.setColumnStretch(0, 1)
        delivery_grid.setColumnStretch(1, 1)
        files_card.body_layout.addLayout(delivery_grid)
        layout.addWidget(files_card)

        # Card 2: Fasce d'Età e Tariffe Unitari
        rules_card = SettingsSectionCard(
            self.tr("Fasce d'Età e Tariffe Unitarie"),
            accent_color="#0F766E",
            subtitle=self.tr("Gli ospiti con età ≤ alla soglia bambini sono considerati infant ed esclusi dal conteggio (0,00 €)."),
        )
        age_grid = QGridLayout()
        age_grid.setHorizontalSpacing(14)
        age_grid.setVerticalSpacing(10)

        self.pms_breakfast_adult_age_spin = QSpinBox()
        self.pms_breakfast_adult_age_spin.setRange(1, 100)
        self.pms_breakfast_adult_age_spin.setValue(10)
        self.pms_breakfast_adult_age_spin.setSuffix(self.tr(" anni"))

        self.pms_breakfast_child_age_spin = QSpinBox()
        self.pms_breakfast_child_age_spin.setRange(0, 50)
        self.pms_breakfast_child_age_spin.setValue(3)
        self.pms_breakfast_child_age_spin.setSuffix(self.tr(" anni"))

        age_grid.addWidget(make_field_block(self.tr("Età Minima Adulti (≥)"), self.pms_breakfast_adult_age_spin), 0, 0)
        age_grid.addWidget(make_field_block(self.tr("Età Minima Bambini (>)"), self.pms_breakfast_child_age_spin), 0, 1)
        age_grid.setColumnStretch(0, 1)
        age_grid.setColumnStretch(1, 1)
        rules_card.body_layout.addLayout(age_grid)

        price_grid = QGridLayout()
        price_grid.setHorizontalSpacing(14)
        price_grid.setVerticalSpacing(10)

        self.pms_breakfast_adult_price_spin = QDoubleSpinBox()
        self.pms_breakfast_adult_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_adult_price_spin.setDecimals(2)
        self.pms_breakfast_adult_price_spin.setValue(12.0)
        self.pms_breakfast_adult_price_spin.setPrefix("€ ")

        self.pms_breakfast_child_price_spin = QDoubleSpinBox()
        self.pms_breakfast_child_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_child_price_spin.setDecimals(2)
        self.pms_breakfast_child_price_spin.setValue(6.0)
        self.pms_breakfast_child_price_spin.setPrefix("€ ")

        self.pms_breakfast_box_price_spin = QDoubleSpinBox()
        self.pms_breakfast_box_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_box_price_spin.setDecimals(2)
        self.pms_breakfast_box_price_spin.setValue(6.0)
        self.pms_breakfast_box_price_spin.setPrefix("€ ")

        self.pms_breakfast_room_service_price_spin = QDoubleSpinBox()
        self.pms_breakfast_room_service_price_spin.setRange(0.0, 1000.0)
        self.pms_breakfast_room_service_price_spin.setDecimals(2)
        self.pms_breakfast_room_service_price_spin.setValue(DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE)
        self.pms_breakfast_room_service_price_spin.setPrefix("€ ")

        price_grid.addWidget(make_field_block(self.tr("Quota Adulto"), self.pms_breakfast_adult_price_spin), 0, 0)
        price_grid.addWidget(make_field_block(self.tr("Quota Bambino"), self.pms_breakfast_child_price_spin), 0, 1)
        price_grid.addWidget(make_field_block(self.tr("Quota Box Colazione"), self.pms_breakfast_box_price_spin), 0, 2)
        price_grid.addWidget(
            make_field_block(self.tr("Quota Room Service"), self.pms_breakfast_room_service_price_spin),
            0,
            3,
        )
        for col_i in range(4):
            price_grid.setColumnStretch(col_i, 1)
        rules_card.body_layout.addLayout(price_grid)

        rules_card.body_layout.addWidget(
            SettingsInfoBanner(
                self.tr(
                    "Il <b>Room Service</b> è un supplemento applicabile solo alle camere con almeno una colazione attiva "
                    "(B&amp;B o extra aggiunta) e resta sempre sovrascrivibile nel Report Colazioni."
                ),
                tone="neutral",
            )
        )
        layout.addWidget(rules_card)

        # Card 3: Collegamento Articoli POS TeamSystem
        pos_card = SettingsSectionCard(
            self.tr("Collegamento Articoli POS TeamSystem"),
            accent_color="#1D4ED8",
            subtitle=self.tr("Se non collegato, PaoloSoft utilizza il fallback automatico per reparto ('Colazione Extra' / 'Servizi')."),
        )
        pos_grid = QGridLayout()
        pos_grid.setHorizontalSpacing(14)
        pos_grid.setVerticalSpacing(10)

        extra_wrap = QWidget()
        extra_wrap.setObjectName("settingsTransparentBox")
        extra_row = QHBoxLayout(extra_wrap)
        extra_row.setContentsMargins(0, 0, 0, 0)
        extra_row.setSpacing(6)
        self.pms_extra_breakfast_pos_combo = configure_responsive_combo(QComboBox(), min_chars=12)
        extra_apply_btn = QPushButton(self.tr("Applica tariffa"))
        extra_apply_btn.setObjectName("settingsGhostBtn")
        extra_apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        extra_apply_btn.clicked.connect(self._apply_extra_breakfast_pos_price)
        extra_row.addWidget(self.pms_extra_breakfast_pos_combo, 1)
        extra_row.addWidget(extra_apply_btn)

        rs_wrap = QWidget()
        rs_wrap.setObjectName("settingsTransparentBox")
        rs_row = QHBoxLayout(rs_wrap)
        rs_row.setContentsMargins(0, 0, 0, 0)
        rs_row.setSpacing(6)
        self.pms_room_service_pos_combo = configure_responsive_combo(QComboBox(), min_chars=12)
        rs_apply_btn = QPushButton(self.tr("Applica tariffa"))
        rs_apply_btn.setObjectName("settingsGhostBtn")
        rs_apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        rs_apply_btn.clicked.connect(self._apply_room_service_pos_price)
        rs_row.addWidget(self.pms_room_service_pos_combo, 1)
        rs_row.addWidget(rs_apply_btn)

        pos_grid.addWidget(make_field_block(self.tr("Articolo POS Colazione Extra"), extra_wrap), 0, 0)
        pos_grid.addWidget(make_field_block(self.tr("Articolo POS Room Service"), rs_wrap), 0, 1)
        pos_grid.setColumnStretch(0, 1)
        pos_grid.setColumnStretch(1, 1)
        pos_card.body_layout.addLayout(pos_grid)
        layout.addWidget(pos_card)

        # Card 4 (Collassabile): Modello Email Colazioni Giornaliero
        reset_tpl_btn = QPushButton(self.tr("Ripristina Predefinito"))
        reset_tpl_btn.setObjectName("settingsGhostBtn")
        reset_tpl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_tpl_btn.clicked.connect(self._reset_breakfast_email_template)

        template_card = SettingsSectionCard(
            self.tr("Modello Email Report Colazioni (Giornaliero)"),
            accent_color="#475569",
            subtitle=self.tr("Personalizza testo e segnaposto del messaggio di trasmissione del report giornaliero."),
            header_actions=[reset_tpl_btn],
            collapsible=True,
            collapsed=True,
        )
        template_card.body_layout.addWidget(
            SettingsInfoBanner(
                self.tr(
                    "<b>Segnaposto:</b> {data_colazione}, {data_rilevazione}, {camere_in_attesa}, "
                    "{elenco_camere_in_attesa}, {totale_camere}, {totale_pax}, {forecast_7_giorni}, {nome_hotel}. "
                    "La firma operatore viene aggiunta automaticamente dal selettore nel dialogo d'invio."
                ),
                tone="neutral",
            )
        )
        self.pms_breakfast_email_template_edit = QTextEdit()
        self.pms_breakfast_email_template_edit.setAcceptRichText(False)
        self.pms_breakfast_email_template_edit.setMinimumHeight(130)
        template_card.body_layout.addWidget(self.pms_breakfast_email_template_edit)
        layout.addWidget(template_card)

        # Card 5 (Collassabile): Modello Aggiornamento Mattutino (05:00)
        reset_upd_btn = QPushButton(self.tr("Ripristina Predefinito"))
        reset_upd_btn.setObjectName("settingsGhostBtn")
        reset_upd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_upd_btn.clicked.connect(self._reset_breakfast_update_email_template)

        update_tpl_card = SettingsSectionCard(
            self.tr("Modello Messaggio Aggiornamento / Variazioni (es. ore 05:00)"),
            accent_color="#475569",
            subtitle=self.tr("Messaggio automatico inviato dal task mattutino in caso di variazioni rispetto al giorno precedente."),
            header_actions=[reset_upd_btn],
            collapsible=True,
            collapsed=True,
        )
        update_tpl_card.body_layout.addWidget(
            SettingsInfoBanner(
                self.tr(
                    "<b>Segnaposto:</b> {data_colazione}, {ora_invio}, {ora_precedente}, {nome_hotel}, "
                    "{riepilogo_variazioni}, {camere_aggiunte}, {camere_modificate}, {camere_rimosse}, "
                    "{totale_precedente}, {totale_attuale}, {totale_camere}, {totale_pax}, {delta_camere}, {delta_pax}, "
                    "{forecast_7_giorni}, {note_escluse}."
                ),
                tone="neutral",
            )
        )
        self.pms_breakfast_update_email_template_edit = QTextEdit()
        self.pms_breakfast_update_email_template_edit.setAcceptRichText(False)
        self.pms_breakfast_update_email_template_edit.setMinimumHeight(140)
        update_tpl_card.body_layout.addWidget(self.pms_breakfast_update_email_template_edit)
        layout.addWidget(update_tpl_card)
        layout.addStretch(1)

        install_settings_wheel_guard(page)
        return page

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
            self.breakfast_status_lbl.setText(self.tr("Impostazioni salvate"))
            apply_status_pill_style(self.breakfast_status_lbl, "success", compact=True)
            self.breakfast_status_lbl.setVisible(True)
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
