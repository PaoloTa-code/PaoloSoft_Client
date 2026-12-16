"""Modulo `features/housekeeping/ui/housekeeping_settings.py` dedicato a Situazione Governante impostazioni (del modulo Situazione Governante)."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QWidget,
)

from core.paths import resource_path
from features.housekeeping.config import (
    load_housekeeping_settings,
    save_housekeeping_settings_batch,
)
from features.settings_ui_kit import (
    SettingsInfoBanner,
    SettingsSectionCard,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)


class SettingsHousekeepingMixin:
    """Mixin funzionale `SettingsHousekeepingMixin` per la gestione di impostazioni Situazione Governante mixin (del modulo Situazione Governante).
    """

    def setup_housekeeping_tab(self) -> QWidget:
        """Esegue l'operazione di configurazione Situazione Governante scheda UI (`setup_housekeeping_tab`) di `SettingsHousekeepingMixin`.

        Returns:
            QWidget: Pagina shell scorrevole con barra azioni fissa superiore.
        """
        btn_save = QPushButton(self.tr("Salva Impostazioni Governante"))
        btn_save.setObjectName("settingsPrimaryBtn")
        btn_save.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_save.clicked.connect(lambda: self.save_housekeeping_settings(silent=False))

        page, layout, _title_lbl = build_settings_page_shell(
            self.tr("Situazione Governante (Housekeeping)"),
            self.tr("Opzioni foglio governante, cartella esportazioni PDF/Excel e recapiti Email/WhatsApp reparto piani."),
            accent_color="#0F766E",
            actions=[btn_save],
            scrollable=True,
        )

        # Card 1: Opzioni Foglio ed Esportazioni
        card_print = SettingsSectionCard(
            self.tr("Opzioni Foglio Governante ed Esportazioni"),
            accent_color="#0F766E",
        )
        self.hk_chk_maintenance = QCheckBox(
            self.tr("Includi sezione 'Camere Fuori Servizio / Blocchi Lunghi' in fondo al report")
        )
        card_print.body_layout.addWidget(self.hk_chk_maintenance)

        print_grid = QGridLayout()
        print_grid.setHorizontalSpacing(14)
        print_grid.setVerticalSpacing(10)

        dir_wrap = QWidget()
        dir_wrap.setObjectName("settingsTransparentBox")
        dir_row = QHBoxLayout(dir_wrap)
        dir_row.setContentsMargins(0, 0, 0, 0)
        dir_row.setSpacing(6)
        self.hk_export_dir_edit = QLineEdit()
        self.hk_export_dir_edit.setPlaceholderText(self.tr("Lascia vuoto per usare la cartella corrente"))
        btn_browse = QPushButton(self.tr("Sfoglia..."))
        btn_browse.setObjectName("settingsGhostBtn")
        btn_browse.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_browse.clicked.connect(self._browse_hk_export_dir)
        dir_row.addWidget(self.hk_export_dir_edit, 1)
        dir_row.addWidget(btn_browse)

        self.hk_delivery_channel_combo = configure_responsive_combo(QComboBox(), min_chars=12)
        self.hk_delivery_channel_combo.addItem(self.tr("Email"), "email")
        self.hk_delivery_channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.hk_delivery_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")

        print_grid.addWidget(make_field_block(self.tr("Cartella Esportazioni PDF / Excel"), dir_wrap), 0, 0)
        print_grid.addWidget(
            make_field_block(self.tr("Canale Invio Automatico Predefinito"), self.hk_delivery_channel_combo),
            0,
            1,
        )
        print_grid.setColumnStretch(0, 2)
        print_grid.setColumnStretch(1, 1)
        card_print.body_layout.addLayout(print_grid)
        layout.addWidget(card_print)

        # Card 2: Email Reparto Piani
        card_mail = SettingsSectionCard(
            self.tr("Invio Email Reparto Piani / Governante"),
            accent_color="#0284C7",
            subtitle=self.tr("Destinatari e modello del riepilogo email inviato al reparto Housekeeping."),
        )
        mail_grid = QGridLayout()
        mail_grid.setHorizontalSpacing(14)
        mail_grid.setVerticalSpacing(10)

        self.hk_email_recipients_edit = QLineEdit()
        self.hk_email_recipients_edit.setPlaceholderText("governante@hotel.it, piani@hotel.it")
        self.hk_email_subject_edit = QLineEdit()
        self.hk_email_body_edit = QTextEdit()
        self.hk_email_body_edit.setAcceptRichText(False)
        self.hk_email_body_edit.setMinimumHeight(120)

        mail_grid.addWidget(make_field_block(self.tr("Destinatari Predefiniti"), self.hk_email_recipients_edit), 0, 0)
        mail_grid.addWidget(make_field_block(self.tr("Oggetto Email"), self.hk_email_subject_edit), 0, 1)
        mail_grid.setColumnStretch(0, 1)
        mail_grid.setColumnStretch(1, 1)
        card_mail.body_layout.addLayout(mail_grid)
        card_mail.body_layout.addWidget(
            make_field_block(
                self.tr("Modello Testo Email"),
                self.hk_email_body_edit,
                hint=self.tr(
                    "Segnaposto supportati: {hotel_name}, {date}, {partenze_count}, "
                    "{arrivi_count}, {partenza_arrivo_count}, {fermate_count}, {total_rooms}."
                ),
            )
        )
        layout.addWidget(card_mail)

        # Card 3: WhatsApp PDF
        card_wa = SettingsSectionCard(
            self.tr("Invio WhatsApp PDF (Desktop Bridge)"),
            accent_color="#0F766E",
        )
        self.hk_whatsapp_recipient_edit = QLineEdit()
        self.hk_whatsapp_recipient_edit.setPlaceholderText("+39 333 1234567")
        self.hk_whatsapp_body_edit = QTextEdit()
        self.hk_whatsapp_body_edit.setAcceptRichText(False)
        self.hk_whatsapp_body_edit.setMaximumHeight(90)

        card_wa.body_layout.addWidget(
            make_field_block(self.tr("Numero WhatsApp Governante"), self.hk_whatsapp_recipient_edit)
        )
        card_wa.body_layout.addWidget(
            make_field_block(self.tr("Messaggio Accompagnamento PDF"), self.hk_whatsapp_body_edit)
        )
        layout.addWidget(card_wa)

        layout.addWidget(
            SettingsInfoBanner(
                self.tr(
                    "<b>Nota TeamSystem PMS:</b> gli arrivi non ancora fissati su scheda prenotazione vengono risolti "
                    "automaticamente con lo stesso algoritmo RoomTetris del Planning (stati: Partenza, Arrivo, Partenza/Arrivo, Fermata)."
                ),
                tone="info",
            )
        )
        layout.addStretch(1)

        install_settings_wheel_guard(page)
        return page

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
