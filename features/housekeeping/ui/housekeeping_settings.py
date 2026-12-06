"""Modulo `features/housekeeping/ui/housekeeping_settings.py` dedicato a Situazione Governante impostazioni (del modulo Situazione Governante)."""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from features.housekeeping.config import (
    load_housekeeping_settings,
    save_housekeeping_settings_batch,
)


class SettingsHousekeepingMixin:
    """Mixin funzionale `SettingsHousekeepingMixin` per la gestione di impostazioni Situazione Governante mixin (del modulo Situazione Governante).
    """

    def setup_housekeeping_tab(self) -> QWidget:
        """Esegue l'operazione di configurazione Situazione Governante scheda UI (`setup_housekeeping_tab`) di `SettingsHousekeepingMixin`.

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        grp_print = QGroupBox(self.tr("Opzioni Foglio Governante & Esportazioni"))
        print_lay = QVBoxLayout(grp_print)
        print_lay.setSpacing(8)

        self.hk_chk_maintenance = QCheckBox(
            self.tr("Includi sezione 'Camere Fuori Servizio / Blocchi Lunghi' in fondo al report")
        )
        print_lay.addWidget(self.hk_chk_maintenance)

        dir_row = QHBoxLayout()
        dir_lbl = QLabel(self.tr("Cartella esportazioni PDF/Excel:"))
        self.hk_export_dir_edit = QLineEdit()
        self.hk_export_dir_edit.setPlaceholderText(self.tr("Lascia vuoto per usare la cartella corrente"))
        btn_browse = QPushButton(self.tr("Sfoglia..."))
        btn_browse.clicked.connect(self._browse_hk_export_dir)
        dir_row.addWidget(dir_lbl)
        dir_row.addWidget(self.hk_export_dir_edit, 1)
        dir_row.addWidget(btn_browse)
        print_lay.addLayout(dir_row)

        channel_row = QHBoxLayout()
        channel_lbl = QLabel(self.tr("Canale invio automatico predefinito:"))
        self.hk_delivery_channel_combo = QComboBox()
        self.hk_delivery_channel_combo.addItem(self.tr("Email"), "email")
        self.hk_delivery_channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.hk_delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")
        channel_row.addWidget(channel_lbl)
        channel_row.addWidget(self.hk_delivery_channel_combo)
        channel_row.addStretch()
        print_lay.addLayout(channel_row)

        layout.addWidget(grp_print)

        grp_mail = QGroupBox(self.tr("Invio Email Reparto Piani / Governante"))
        form = QFormLayout(grp_mail)
        form.setSpacing(8)

        self.hk_email_recipients_edit = QLineEdit()
        self.hk_email_recipients_edit.setPlaceholderText("governante@hotel.it, piani@hotel.it")
        form.addRow(self.tr("Destinatari predefiniti:"), self.hk_email_recipients_edit)

        self.hk_email_subject_edit = QLineEdit()
        form.addRow(self.tr("Oggetto email:"), self.hk_email_subject_edit)

        self.hk_email_body_edit = QTextEdit()
        self.hk_email_body_edit.setAcceptRichText(False)
        self.hk_email_body_edit.setMinimumHeight(130)
        form.addRow(self.tr("Modello testo email:"), self.hk_email_body_edit)

        placeholders_lbl = QLabel(
            self.tr(
                "Segnaposto supportati: {hotel_name}, {date}, {partenze_count}, "
                "{arrivi_count}, {partenza_arrivo_count}, {fermate_count}, {total_rooms}"
            )
        )
        placeholders_lbl.setWordWrap(True)
        placeholders_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        form.addRow("", placeholders_lbl)

        layout.addWidget(grp_mail)

        grp_wa = QGroupBox(self.tr("Invio WhatsApp PDF (Win32 + whatsapp://)"))
        wa_form = QFormLayout(grp_wa)
        wa_form.setSpacing(8)

        self.hk_whatsapp_recipient_edit = QLineEdit()
        self.hk_whatsapp_recipient_edit.setPlaceholderText("+39 333 1234567")
        wa_form.addRow(self.tr("Numero WhatsApp Governante:"), self.hk_whatsapp_recipient_edit)

        self.hk_whatsapp_body_edit = QTextEdit()
        self.hk_whatsapp_body_edit.setAcceptRichText(False)
        self.hk_whatsapp_body_edit.setMaximumHeight(85)
        wa_form.addRow(self.tr("Messaggio accompagnamento PDF:"), self.hk_whatsapp_body_edit)

        layout.addWidget(grp_wa)

        info_lbl = QLabel(
            self.tr(
                "Nota TeamSystem PMS: gli arrivi non ancora fissati su scheda prenotazione vengono risolti "
                "automaticamente con lo stesso algoritmo RoomTetris del Planning (stati: Partenza, Arrivo, Partenza/Arrivo, Fermata)."
            )
        )
        info_lbl.setWordWrap(True)
        info_lbl.setStyleSheet("color: #475569; font-size: 11px;")
        layout.addWidget(info_lbl)

        btn_row = QHBoxLayout()
        from ui.button_styles import apply_button_style

        btn_save = QPushButton(self.tr("💾 Salva Impostazioni Situazione Governante"))
        apply_button_style(btn_save, "#0f766e", padding_v=7, padding_h=14, radius=4)
        btn_save.clicked.connect(lambda: self.save_housekeeping_settings(silent=False))
        btn_row.addWidget(btn_save)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addStretch()

        return widget

    def _browse_hk_export_dir(self) -> None:
        """Esegue l'operazione di browse Situazione Governante esportazione directory (`_browse_hk_export_dir`) di `SettingsHousekeepingMixin`.
        """
        current = self.hk_export_dir_edit.text().strip()
        chosen = QFileDialog.getExistingDirectory(
            self,
            self.tr("Seleziona cartella esportazioni Situazione Governante"),
            current or "",
        )
        if chosen:
            self.hk_export_dir_edit.setText(chosen)

    def load_housekeeping_settings(self) -> None:
        """Carica e inizializza Situazione Governante impostazioni (`load_housekeeping_settings`) di `SettingsHousekeepingMixin`.
        """
        cfg = load_housekeeping_settings()
        self.hk_chk_maintenance.setChecked(cfg["include_maintenance"])
        self.hk_export_dir_edit.setText(cfg["default_export_dir"])
        idx_ch = self.hk_delivery_channel_combo.findData(cfg["default_delivery_channel"])
        self.hk_delivery_channel_combo.setCurrentIndex(max(0, idx_ch))
        self.hk_email_recipients_edit.setText(", ".join(cfg["email_recipients"]))
        self.hk_email_subject_edit.setText(cfg["email_subject"])
        self.hk_email_body_edit.setPlainText(cfg["email_template"])
        self.hk_whatsapp_recipient_edit.setText(cfg["whatsapp_recipient"])
        self.hk_whatsapp_body_edit.setPlainText(cfg["whatsapp_template"])

    def save_housekeeping_settings(self, silent: bool = False) -> None:
        """Salva in modo persistente Situazione Governante impostazioni (`save_housekeeping_settings`) di `SettingsHousekeepingMixin`.

        Args:
            silent (bool): Parametro relativo a silenzioso (`silent`).
        """
        save_housekeeping_settings_batch(
            {
                "include_maintenance": self.hk_chk_maintenance.isChecked(),
                "default_export_dir": self.hk_export_dir_edit.text().strip(),
                "default_delivery_channel": str(self.hk_delivery_channel_combo.currentData() or "email"),
                "email_recipients": self.hk_email_recipients_edit.text(),
                "email_subject": self.hk_email_subject_edit.text(),
                "email_template": self.hk_email_body_edit.toPlainText(),
                "whatsapp_recipient": self.hk_whatsapp_recipient_edit.text().strip(),
                "whatsapp_template": self.hk_whatsapp_body_edit.toPlainText(),
            }
        )
        if not silent:
            QMessageBox.information(
                self,
                self.tr("Impostazioni Salvate"),
                self.tr("Impostazioni Situazione Governante salvate in config.json."),
            )


class HousekeepingSettingsPanel(QWidget, SettingsHousekeepingMixin):
    """Componente grafico PyQt6 `HousekeepingSettingsPanel` dedicato a Situazione Governante impostazioni pannello (del modulo Situazione Governante).
    """


def register_housekeeping_settings_tab(settings_host, **_kwargs) -> None:
    """Avvia, configura o prepara Situazione Governante impostazioni scheda UI (`register_housekeeping_settings_tab`) (del modulo Situazione Governante).

    Args:
        settings_host: Parametro relativo a impostazioni host (`settings_host`).
        **_kwargs: Parametro relativo a argomenti nominali (`_kwargs`).
    """
    panel = HousekeepingSettingsPanel(settings_host)
    settings_host.pms_housekeeping_panel = panel
    settings_host.load_housekeeping_settings = panel.load_housekeeping_settings
    settings_host.save_housekeeping_settings = panel.save_housekeeping_settings

    def _build_hk() -> QWidget:
        """Costruisce e restituisce Situazione Governante (`_build_hk`) (del modulo Situazione Governante).

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        widget = panel.setup_housekeeping_tab()
        panel.load_housekeeping_settings()
        settings_host.pms_housekeeping_tab = widget
        return widget

    def _save_if_built() -> None:
        """Salva in modo persistente se built (`_save_if_built`) (del modulo Situazione Governante)."""
        if hasattr(panel, "hk_chk_maintenance"):
            panel.save_housekeeping_settings(silent=True)

    if hasattr(settings_host, "register_lazy_tab"):
        settings_host.register_lazy_tab(
            "housekeeping",
            settings_host.tr("PMS: Situazione Governante"),
            _build_hk,
            attr_name="pms_housekeeping_tab",
        )
    else:
        widget = _build_hk()
        settings_host.register_tab(
            "housekeeping",
            widget,
            settings_host.tr("PMS: Situazione Governante"),
        )
    settings_host.register_load_hook("housekeeping", lambda: hasattr(panel, "hk_chk_maintenance") and panel.load_housekeeping_settings())
    settings_host.register_save_hook("pms", _save_if_built)
