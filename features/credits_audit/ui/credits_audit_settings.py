"""Modulo `features/credits_audit/ui/credits_audit_settings.py` per la configurazione del Controllo Accrediti & Incassi."""
from __future__ import annotations

import logging
from typing import Any, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from core.service_ports import get_core_service_client
from features.credits_audit.domain import GROUP_LABELS_IT, TARGET_GROUP_KEYS
from features.settings_ui_kit import (
    SettingsSectionCard,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)

logger = logging.getLogger(__name__)


class CreditsAuditSettingsWidget(QWidget):
    """Pannello Impostazioni per mappatura `PaymentActives` → 4 gruppi e template Email/WhatsApp (`CreditsAuditSettingsWidget`).

    Attributes:
        _group_name_edits (dict[str, QLineEdit]): Campi testo nomi metodi PMS per ciascun gruppo.
        _group_ids (dict[str, list[str]]): ID `PaymentActive` rilevati dal PMS per ciascun gruppo.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Inizializza la pagina Impostazioni Controllo Accrediti (`__init__`).

        Args:
            parent (Optional[QWidget]): Widget genitore PyQt6.
        """
        super().__init__(parent)
        self._group_name_edits: dict[str, QLineEdit] = {}
        self._group_ids: dict[str, list[str]] = {k: [] for k in TARGET_GROUP_KEYS}
        self._setup_ui()
        self.load_from_server()

    def _setup_ui(self) -> None:
        """Costruisce il form Impostazioni con shell scorrevole e barra azioni superiore fissa (`_setup_ui`)."""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.btn_save = QPushButton(self.tr("Salva Impostazioni Accrediti"))
        self.btn_save.setObjectName("settingsPrimaryBtn")
        self.btn_save.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_to_server)

        page, layout, _title_lbl = build_settings_page_shell(
            self.tr("Controllo Accrediti e Incassi"),
            self.tr("Mappatura metodi di pagamento TeamSystem PMS, fonti di verifica gateway e modelli di riepilogo."),
            accent_color="#7C3AED",
            actions=[self.btn_save],
            scrollable=True,
        )

        # Card 1: Mapping PaymentActives -> 4 Gruppi
        btn_auto = QPushButton(self.tr("Auto-rileva dal PMS"))
        btn_auto.setObjectName("settingsSecondaryBtn")
        btn_auto.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        btn_auto.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_auto.clicked.connect(self._on_auto_detect)

        map_card = SettingsSectionCard(
            self.tr("Mappatura Metodi di Pagamento TeamSystem PMS"),
            accent_color="#7C3AED",
            subtitle=self.tr("Associa i metodi di pagamento attivi sul PMS ai 4 gruppi del Controllo Accrediti (nomi separati da virgola)."),
            header_actions=[btn_auto],
        )

        map_grid = QGridLayout()
        map_grid.setHorizontalSpacing(14)
        map_grid.setVerticalSpacing(10)
        for idx, gk in enumerate(TARGET_GROUP_KEYS):
            ed = QLineEdit()
            ed.setPlaceholderText(self.tr("es. Visa, Mastercard, Bancomat..."))
            self._group_name_edits[gk] = ed
            map_grid.addWidget(make_field_block(GROUP_LABELS_IT[gk], ed), idx // 2, idx % 2)

        self.verification_sources_edit = QLineEdit()
        self.verification_sources_edit.setPlaceholderText(self.tr("es. WorldLine, SumUp, TSPAY, Teya"))
        self.verification_sources_edit.setToolTip(
            self.tr("Fonti/gateway selezionabili quando spunti un accredito (es. Verificato WorldLine, SumUp, Teya).")
        )
        map_grid.addWidget(
            make_field_block(
                self.tr("Fonti / Gateway Verifica Spunta"),
                self.verification_sources_edit,
                hint=self.tr("Valori proposti nel menu di spunta accrediti, separati da virgola."),
            ),
            2,
            0,
            1,
            2,
        )
        map_grid.setColumnStretch(0, 1)
        map_grid.setColumnStretch(1, 1)
        map_card.body_layout.addLayout(map_grid)
        layout.addWidget(map_card)

        # Card 2: Recapiti e Modelli Invio
        rec_card = SettingsSectionCard(
            self.tr("Recapiti e Modelli di Invio"),
            accent_color="#0284C7",
            subtitle=self.tr("Canale predefinito, destinatari e testi per il riepilogo giornaliero degli accrediti."),
        )

        rec_grid = QGridLayout()
        rec_grid.setHorizontalSpacing(14)
        rec_grid.setVerticalSpacing(10)

        self.channel_combo = configure_responsive_combo(QComboBox(), min_chars=10)
        self.channel_combo.addItem(self.tr("Email"), "email")
        self.channel_combo.addItem(self.tr("WhatsApp"), "whatsapp")
        self.channel_combo.addItem(self.tr("Email + WhatsApp"), "both")

        self.email_recips_edit = QLineEdit()
        self.email_recips_edit.setPlaceholderText("amministrazione@hotel.it, direzione@hotel.it")
        self.wa_recips_edit = QLineEdit()
        self.wa_recips_edit.setPlaceholderText("+39 333 1234567")

        rec_grid.addWidget(make_field_block(self.tr("Canale Predefinito"), self.channel_combo), 0, 0)
        rec_grid.addWidget(make_field_block(self.tr("Destinatari Email"), self.email_recips_edit), 0, 1)
        rec_grid.addWidget(make_field_block(self.tr("Destinatari WhatsApp"), self.wa_recips_edit), 0, 2)
        rec_grid.setColumnStretch(0, 1)
        rec_grid.setColumnStretch(1, 2)
        rec_grid.setColumnStretch(2, 2)
        rec_card.body_layout.addLayout(rec_grid)

        self.email_subject_edit = QLineEdit()
        rec_card.body_layout.addWidget(
            make_field_block(self.tr("Oggetto Email Giornaliera"), self.email_subject_edit)
        )

        tpl_grid = QGridLayout()
        tpl_grid.setHorizontalSpacing(14)
        self.email_body_edit = QTextEdit()
        self.email_body_edit.setMaximumHeight(105)
        self.wa_body_edit = QTextEdit()
        self.wa_body_edit.setMaximumHeight(105)

        tpl_grid.addWidget(make_field_block(self.tr("Template Email Giornaliera"), self.email_body_edit), 0, 0)
        tpl_grid.addWidget(make_field_block(self.tr("Template WhatsApp Giornaliero"), self.wa_body_edit), 0, 1)
        tpl_grid.setColumnStretch(0, 1)
        tpl_grid.setColumnStretch(1, 1)
        rec_card.body_layout.addLayout(tpl_grid)
        layout.addWidget(rec_card)
        layout.addStretch(1)

        outer.addWidget(page)
        install_settings_wheel_guard(page)

    def load_from_server(self) -> None:
        """Carica la configurazione dal Server (`load_from_server`)."""
        try:
            cfg = get_core_service_client().get_credits_audit_config() or {}
        except Exception as exc:
            logger.debug("Unable to load credits_audit config: %s", exc)
            return
        self._apply_config(cfg)

    def _apply_config(self, cfg: dict[str, Any]) -> None:
        """Popola i controlli UI con i dati ricevuti (`_apply_config`).

        Args:
            cfg (dict[str, Any]): Dizionario configurazione.
        """
        raw_ids = cfg.get("group_payment_active_ids") or {}
        raw_names = cfg.get("group_payment_active_names") or {}
        for gk in TARGET_GROUP_KEYS:
            self._group_ids[gk] = list(raw_ids.get(gk) or [])
            self._group_name_edits[gk].setText(", ".join(raw_names.get(gk) or []))

        ch = str(cfg.get("default_delivery_channel") or "email").lower()
        idx = self.channel_combo.findData(ch)
        if idx >= 0:
            self.channel_combo.setCurrentIndex(idx)
        self.email_recips_edit.setText(str(cfg.get("email_recipients") or ""))
        self.wa_recips_edit.setText(str(cfg.get("whatsapp_recipients") or ""))
        self.email_subject_edit.setText(str(cfg.get("email_subject") or ""))
        self.email_body_edit.setPlainText(str(cfg.get("email_template") or ""))
        self.wa_body_edit.setPlainText(str(cfg.get("whatsapp_template") or ""))
        v_sources = cfg.get("verification_sources") or ["WorldLine", "SumUp", "TSPAY", "Teya"]
        self.verification_sources_edit.setText(", ".join(str(s).strip() for s in v_sources if str(s).strip()))

    def _on_auto_detect(self) -> None:
        """Richiede al Server l'auto-rilevamento dei `PaymentActives` dal PMS (`_on_auto_detect`)."""
        try:
            cfg = get_core_service_client().auto_detect_credits_audit_config()
            self._apply_config(cfg)
            QMessageBox.information(
                self,
                self.tr("Metodi rilevati"),
                self.tr("Mappatura dei metodi di pagamento TeamSystem aggiornata."),
            )
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore auto-rilevamento"), str(exc))

    def save_to_server(self) -> None:
        """Salva la configurazione corrente sul Server (`save_to_server`)."""
        names_map = {
            gk: [t.strip() for t in self._group_name_edits[gk].text().split(",") if t.strip()]
            for gk in TARGET_GROUP_KEYS
        }
        v_sources = [t.strip() for t in self.verification_sources_edit.text().split(",") if t.strip()]
        payload = {
            "group_payment_active_ids": self._group_ids,
            "group_payment_active_names": names_map,
            "verification_sources": v_sources or ["WorldLine", "SumUp", "TSPAY", "Teya"],
            "default_delivery_channel": self.channel_combo.currentData() or "email",
            "email_recipients": self.email_recips_edit.text().strip(),
            "whatsapp_recipients": self.wa_recips_edit.text().strip(),
            "email_subject": self.email_subject_edit.text().strip(),
            "email_template": self.email_body_edit.toPlainText().strip(),
            "whatsapp_template": self.wa_body_edit.toPlainText().strip(),
        }
        try:
            saved = get_core_service_client().save_credits_audit_config(payload)
            self._apply_config(saved)
            QMessageBox.information(self, self.tr("Salvato"), self.tr("Impostazioni Controllo Accrediti salvate."))
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore salvataggio"), str(exc))


def register_credits_audit_settings_tab(settings_host: Any, **_kwargs: Any) -> None:
    """Registra la pagina Impostazioni `'credits_audit'` nel `SettingsTab` tramite `SettingsPageRegistry` (`register_credits_audit_settings_tab`).

    Args:
        settings_host (Any): Istanza di `SettingsTab`.
        **_kwargs (Any): Eventuali parametri opzionali inoltrati dal registro.
    """
    holder: dict[str, Optional[CreditsAuditSettingsWidget]] = {"widget": None}

    def _build_ca() -> QWidget:
        """Costruisce pigramente il widget Impostazioni Controllo Accrediti (`_build_ca`)."""
        w = CreditsAuditSettingsWidget(parent=settings_host)
        holder["widget"] = w
        settings_host.pms_credits_audit_tab = w
        return w

    if hasattr(settings_host, "register_lazy_tab"):
        settings_host.register_lazy_tab(
            "credits_audit",
            settings_host.tr("PMS: Controllo Accrediti & Incassi"),
            _build_ca,
            attr_name="pms_credits_audit_tab",
        )
    else:
        w = _build_ca()
        settings_host.register_tab(
            "credits_audit",
            w,
            settings_host.tr("PMS: Controllo Accrediti & Incassi"),
        )
    settings_host.register_load_hook(
        "credits_audit",
        lambda: holder["widget"] is not None and holder["widget"].load_from_server(),
    )
