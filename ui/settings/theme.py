"""Sistema di design, metadati di ricerca semantica e stili condivisi per `ui/settings/` (`ui/settings/theme.py`).

Re-esporta i componenti grafici di `features.settings_ui_kit` aggiungendo il catalogo di
ricerca semantica (`SETTINGS_SECTION_META`) per tutte le 25 sezioni delle Impostazioni e
il foglio di stile dedicato ai dialoghi modali CRUD/Firme/Sale Meeting.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from features.settings_ui_kit import (
    SETTINGS_COLORS,
    SettingsInfoBanner,
    SettingsSectionCard,
    apply_status_pill_style,
    build_settings_page_shell,
    build_settings_stylesheet,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)


@dataclass(frozen=True)
class SettingsSectionMeta:
    """Metadati descrittivi e parole chiave di ricerca rapida di una sezione Impostazioni (`SettingsSectionMeta`).

    Attributes:
        key (str): Chiave univoca della sezione registrata in `SettingsTab`.
        category_key (str): Identificativo logico della categoria di appartenenza.
        accent_color (str): Colore esadecimale coerente con la categoria.
        icon_relpath (str): Percorso relativo in `assets/icons/` per l'icona SVG della voce.
        subtitle (str): Descrizione sintetica mostrata nell'intestazione della shell.
        keywords (tuple[str, ...]): Termini e sinonimi indicizzati dalla barra di ricerca istantanea.
    """

    key: str
    category_key: str
    accent_color: str
    icon_relpath: str
    subtitle: str
    keywords: tuple[str, ...] = ()


SETTINGS_SECTION_META: dict[str, SettingsSectionMeta] = {
    "general": SettingsSectionMeta(
        key="general",
        category_key="system",
        accent_color="#0F2942",
        icon_relpath="assets/icons/modules/settings.svg",
        subtitle="Dati struttura, lingua interfaccia, archivio PDF, predefiniti preventivi, Tassa di Soggiorno e testi introduttivi.",
        keywords=(
            "hotel", "struttura", "lingua", "prefisso", "whatsapp", "pdf", "archivio",
            "database", "firebird", "predefiniti", "individuali", "gruppi", "scadenza",
            "supplementi", "tassa", "soggiorno", "portici", "comune", "city tax",
            "intro", "introduttivi", "proposte", "alternative",
        ),
    ),
    "languages": SettingsSectionMeta(
        key="languages",
        category_key="system",
        accent_color="#0F2942",
        icon_relpath="assets/icons/modules/home.svg",
        subtitle="Gestisci i codici lingua disponibili per preventivi, conferme, clausole e testi multilingua.",
        keywords=("lingue", "languages", "it", "en", "de", "fr", "es", "traduzioni", "multilingua"),
    ),
    "rooms": SettingsSectionMeta(
        key="rooms",
        category_key="catalog",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/quotes_new.svg",
        subtitle="Catalogo delle tipologie camera, ordine di visualizzazione e abbinamento codice tipologia PMS.",
        keywords=("camere", "room", "tipologie", "deluxe", "standard", "suite", "pms_room_code", "alloggi"),
    ),
    "meeting_rooms": SettingsSectionMeta(
        key="meeting_rooms",
        category_key="catalog",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/quotes_dashboard.svg",
        subtitle="Sale meeting, capienze, tariffe nette, allestimenti e collegamento alle risorse orarie PMS.",
        keywords=("sale", "meeting", "congressi", "eventi", "allestimenti", "layout", "platea", "capienza", "risorsa oraria"),
    ),
    "board_bases": SettingsSectionMeta(
        key="board_bases",
        category_key="catalog",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/breakfast.svg",
        subtitle="Trattamenti alberghieri (Room Only, B&B, Mezza Pensione, Pensione Completa) e default.",
        keywords=("trattamenti", "board", "bb", "mezza pensione", "pensione completa", "colazione", "pasti"),
    ),
    "rate_plans": SettingsSectionMeta(
        key="rate_plans",
        category_key="catalog",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/quotes_new.svg",
        subtitle="Piani tariffari, condizioni di cancellazione multilingua e piani predefiniti per FIT e Gruppi.",
        keywords=("tariffe", "piani", "rate", "flessibile", "non rimborsabile", "cancellazione", "condizioni"),
    ),
    "supplements": SettingsSectionMeta(
        key="supplements",
        category_key="catalog",
        accent_color="#0F766E",
        icon_relpath="assets/icons/add.svg",
        subtitle="Servizi extra, logiche di calcolo (per notte/persona/soggiorno) e collegamento articoli POS PMS.",
        keywords=("supplementi", "extra", "garage", "parcheggio", "culla", "transfer", "pos", "prezzo"),
    ),
    "payments": SettingsSectionMeta(
        key="payments",
        category_key="catalog",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/credits_audit.svg",
        subtitle="Metodi di pagamento, coordinate bancarie e istruzioni distinte per Preventivi e Conferme.",
        keywords=("pagamenti", "bonifico", "iban", "carta", "caparra", "acconto", "condizioni pagamento"),
    ),
    "sections": SettingsSectionMeta(
        key="sections",
        category_key="templates",
        accent_color="#475569",
        icon_relpath="assets/icons/modules/quotes_dashboard.svg",
        subtitle="Clausole e sezioni modulari dei documenti, ordine predefinito e attivazione per tipo/target.",
        keywords=("sezioni", "clausole", "template", "check-in", "tassa soggiorno", "scadenza offerta", "politiche"),
    ),
    "endings": SettingsSectionMeta(
        key="endings",
        category_key="templates",
        accent_color="#475569",
        icon_relpath="assets/icons/edit.svg",
        subtitle="Paragrafi conclusivi e saluti finali personalizzati per Preventivi e Conferme.",
        keywords=("chiusura", "saluti", "ending", "conclusione", "firma", "testi finali"),
    ),
    "statuses": SettingsSectionMeta(
        key="statuses",
        category_key="templates",
        accent_color="#475569",
        icon_relpath="assets/icons/check.svg",
        subtitle="Stati del ciclo di vita dei documenti in archivio (Inviato, Confermato, Opzionato, Cancellato).",
        keywords=("stati", "status", "confermato", "opzionato", "cancellato", "archivio", "workflow"),
    ),
    "email": SettingsSectionMeta(
        key="email",
        category_key="integrations",
        accent_color="#0284C7",
        icon_relpath="assets/icons/email.svg",
        subtitle="Server SMTP di invio, archiviazione IMAP Posta Inviata, crittografia TLS/SSL e diagnostica.",
        keywords=("email", "posta", "smtp", "imap", "password", "mittente", "bcc", "cartelle", "ssl", "starttls"),
    ),
    "signatures": SettingsSectionMeta(
        key="signatures",
        category_key="integrations",
        accent_color="#0284C7",
        icon_relpath="assets/icons/edit.svg",
        subtitle="Firme HTML professionali degli operatori (Booking, Ricevimento, Direzione) con anteprima.",
        keywords=("firme", "signature", "operatore", "html", "reparto", "booking", "reception"),
    ),
    "gateway": SettingsSectionMeta(
        key="gateway",
        category_key="integrations",
        accent_color="#0284C7",
        icon_relpath="assets/icons/modules/credits_audit.svg",
        subtitle="Credenziali Teya Business, causale sicura con segnaposto live, predefiniti link e header HTTP.",
        keywords=("gateway", "teya", "pagamento online", "link", "causale", "riferimento", "caparra", "carta", "header"),
    ),
    "pms": SettingsSectionMeta(
        key="pms",
        category_key="pms",
        accent_color="#1D4ED8",
        icon_relpath="assets/icons/modules/settings.svg",
        subtitle="Credenziali TeamSystem Hospitality Cloud, esecuzione headless, header HTTP e test accesso.",
        keywords=("pms", "teamsystem", "credenziali", "login", "url", "headless", "connessione", "header"),
    ),
    "pms_notes": SettingsSectionMeta(
        key="pms_notes",
        category_key="pms",
        accent_color="#1D4ED8",
        icon_relpath="assets/icons/edit.svg",
        subtitle="Modelli per la Nota Prenotazione (Conferme e Opzioni) con chip segnaposto e anteprima live.",
        keywords=("note", "prenotazione", "template", "segnaposto", "preset", "opzione", "rilascio"),
    ),
    "pms_rooms": SettingsSectionMeta(
        key="pms_rooms",
        category_key="pms",
        accent_color="#1D4ED8",
        icon_relpath="assets/icons/modules/quotes_new.svg",
        subtitle="Mappatura Tipologie Camera verso TeamSystem PMS e testi predefiniti per Soggiorno, Pulizia e Pasti.",
        keywords=("alloggi", "mappatura", "camere", "tipologie", "pulizia", "pasti", "soggiorno", "note camera"),
    ),
    "pms_pos": SettingsSectionMeta(
        key="pms_pos",
        category_key="pms",
        accent_color="#1D4ED8",
        icon_relpath="assets/icons/modules/night_audit.svg",
        subtitle="Catalogo POS TeamSystem diviso per reparti, importazione supplementi e mappatura veicoli check-in.",
        keywords=("pos", "catalogo", "reparti", "articoli", "veicoli", "auto", "van", "bus", "moto", "parcheggio", "garage"),
    ),
    "pms_expiration": SettingsSectionMeta(
        key="pms_expiration",
        category_key="pms",
        accent_color="#1D4ED8",
        icon_relpath="assets/icons/modules/scheduler.svg",
        subtitle="Monitoraggio scadenze opzioni PMS, rilascio automatico e verifica immediata on-demand.",
        keywords=("scadenze", "opzioni", "rilascio", "cancellazione", "automatica", "scadute", "expiration"),
    ),
    "pms_notify": SettingsSectionMeta(
        key="pms_notify",
        category_key="pms",
        accent_color="#1D4ED8",
        icon_relpath="assets/icons/email.svg",
        subtitle="Modelli multilingua Email e WhatsApp inviati al cliente al rilascio automatico di un'opzione.",
        keywords=("notifiche", "rilascio", "opzioni", "scadenza", "whatsapp", "email", "multilingua"),
    ),
    "breakfast": SettingsSectionMeta(
        key="breakfast",
        category_key="pms",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/breakfast.svg",
        subtitle="Percorso Excel settimanale, destinatari Email/WhatsApp, fasce d'età, tariffe, POS e modelli email.",
        keywords=("colazioni", "breakfast", "pasti", "excel", "bambini", "adulti", "box", "room service", "tariffe", "pos"),
    ),
    "housekeeping": SettingsSectionMeta(
        key="housekeeping",
        category_key="pms",
        accent_color="#0F766E",
        icon_relpath="assets/icons/modules/housekeeping.svg",
        subtitle="Opzioni foglio governante, cartella esportazioni PDF/Excel, destinatari Email e WhatsApp reparto piani.",
        keywords=("governante", "housekeeping", "piani", "pulizie", "manutenzioni", "pdf", "whatsapp", "roomtetris"),
    ),
    "night_audit": SettingsSectionMeta(
        key="night_audit",
        category_key="pms",
        accent_color="#7C3AED",
        icon_relpath="assets/icons/modules/night_audit.svg",
        subtitle="Mappatura 4 reparti POS, regole parole chiave, simulatore live e modelli riepilogo giornaliero/periodo.",
        keywords=("night audit", "controllo addebiti", "bar", "ristorante", "piscina", "colazioni extra", "keyword", "anomalie"),
    ),
    "credits_audit": SettingsSectionMeta(
        key="credits_audit",
        category_key="pms",
        accent_color="#7C3AED",
        icon_relpath="assets/icons/modules/credits_audit.svg",
        subtitle="Mappatura metodi di pagamento PMS (Carte/POS, Bonifici, Contanti), fonti verifica e modelli riepilogo.",
        keywords=("accrediti", "incassi", "credits", "pos", "carte", "bonifici", "contanti", "worldline", "sumup", "tspay"),
    ),
    "scheduler": SettingsSectionMeta(
        key="scheduler",
        category_key="automation",
        accent_color="#D97706",
        icon_relpath="assets/icons/modules/scheduler.svg",
        subtitle="Pianificazione automatica task sul Server (Colazioni, Opzioni, Governante, Backup, Audit) e storico invii.",
        keywords=("scheduler", "task", "pianificazione", "automatico", "cron", "backup", "outbox", "whatsapp", "storico", "orario"),
    ),
    "microservices": SettingsSectionMeta(
        key="microservices",
        category_key="automation",
        accent_color="#D97706",
        icon_relpath="assets/icons/modules/microservices.svg",
        subtitle="Endpoint Server Unificato & Desktop Agent WhatsApp, stato /health, notifiche Tray e cronologia job.",
        keywords=("microservizi", "server", "endpoint", "health", "swagger", "tray", "notifiche", "job", "cronologia", "porta"),
    ),
    "checkin_ai": SettingsSectionMeta(
        key="checkin_ai",
        category_key="automation",
        accent_color="#7C3AED",
        icon_relpath="assets/icons/modules/checkin.svg",
        subtitle="Modello Vision locale Ollama GPU, context window (num_ctx), VRAM keep_alive, Flash Attention e KV Cache.",
        keywords=("ai", "ocr", "checkin", "check-in", "ollama", "gpu", "vram", "qwen", "num_ctx", "flash attention", "kv cache", "prefill"),
    ),
}


def build_dialog_header(title: str, subtitle: str = "", *, parent: Optional[QWidget] = None) -> QFrame:
    """Costruisce l'intestazione Hospitality Navy coerente per i dialoghi modali di Impostazioni (`build_dialog_header`).

    Args:
        title (str): Titolo principale del dialogo.
        subtitle (str): Eventuale sottotitolo descrittivo mostrato sotto il titolo.
        parent (Optional[QWidget]): Widget padre opzionale.

    Returns:
        QFrame: Frame intestazione `#settingsDialogHeader`.
    """
    hdr = QFrame(parent)
    hdr.setObjectName("settingsDialogHeader")
    lay = QVBoxLayout(hdr)
    lay.setContentsMargins(18, 13, 18, 13)
    lay.setSpacing(3)

    t_lbl = QLabel(title)
    t_lbl.setStyleSheet(
        "color: #FFFFFF; font-size: 14.5px; font-weight: 700; background-color: transparent;"
    )
    lay.addWidget(t_lbl)

    if subtitle:
        s_lbl = QLabel(subtitle)
        s_lbl.setWordWrap(True)
        s_lbl.setStyleSheet(
            "color: #CBD5E1; font-size: 11.5px; background-color: transparent;"
        )
        lay.addWidget(s_lbl)
    return hdr


def build_settings_dialog_stylesheet() -> str:
    """Restituisce lo stile coerente per i dialoghi modali di Impostazioni (`CrudDialog`, `MeetingRoomDialog`, `EmailSignatureDialog`).

    Returns:
        str: Foglio di stile QSS pulito per dialoghi di configurazione.
    """
    return """
    QDialog {
        background-color: #F1F5F9;
        color: #0F172A;
    }
    QFrame#settingsDialogHeader {
        background-color: #0F2942;
        border: none;
        border-bottom: 1px solid #0B1F33;
    }
    QFrame#settingsCard {
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
    }
    QFrame#settingsSubCard {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 7px;
    }
    QWidget#settingsTransparentBox {
        background-color: transparent;
        border: none;
    }
    QLabel#settingsFieldLabel {
        color: #334155;
        font-size: 11.5px;
        font-weight: 600;
        background-color: transparent;
    }
    QLabel#settingsFieldHint {
        color: #64748B;
        font-size: 11px;
        background-color: transparent;
    }
    QDialog QLineEdit,
    QDialog QComboBox,
    QDialog QSpinBox,
    QDialog QDoubleSpinBox,
    QDialog QTextEdit,
    QDialog QPlainTextEdit {
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 5px 9px;
        font-size: 12.5px;
    }
    QDialog QLineEdit:focus,
    QDialog QComboBox:focus,
    QDialog QSpinBox:focus,
    QDialog QDoubleSpinBox:focus,
    QDialog QTextEdit:focus,
    QDialog QPlainTextEdit:focus {
        border: 1.5px solid #0284C7;
    }
    QDialog QCheckBox {
        color: #0F172A;
        font-size: 12.5px;
        spacing: 8px;
        background-color: transparent;
    }
    QDialog QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border: 1.5px solid #94A3B8;
        border-radius: 4px;
        background-color: #FFFFFF;
    }
    QDialog QCheckBox::indicator:hover {
        border-color: #0284C7;
    }
    QDialog QCheckBox::indicator:checked {
        background-color: #0284C7;
        border-color: #0284C7;
    }
    QDialog QGroupBox {
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        margin-top: 12px;
        padding: 14px 12px 12px 12px;
        font-weight: 700;
        color: #0F2942;
    }
    QDialog QGroupBox::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 6px;
        background-color: #FFFFFF;
    }
    QDialog QTabWidget::pane {
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        background-color: #FFFFFF;
        top: -1px;
    }
    QDialog QTabBar::tab {
        background-color: #F1F5F9;
        color: #475569;
        border: 1px solid #CBD5E1;
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 6px 12px;
        margin-right: 3px;
        font-size: 12px;
        font-weight: 600;
    }
    QDialog QTabBar::tab:selected {
        background-color: #FFFFFF;
        color: #0F2942;
        border-top: 2px solid #0284C7;
    }
    QDialog QTableWidget {
        background-color: #FFFFFF;
        alternate-background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        gridline-color: #E2E8F0;
        selection-background-color: #DBEAFE;
        selection-color: #0F2942;
    }
    QDialog QHeaderView::section {
        background-color: #F8FAFC;
        color: #334155;
        font-weight: 700;
        font-size: 11.5px;
        padding: 6px 8px;
        border: none;
        border-bottom: 1px solid #CBD5E1;
    }
    QPushButton#settingsPrimaryBtn {
        background-color: #15803D;
        color: #FFFFFF;
        border: 1px solid #166534;
        border-radius: 6px;
        padding: 7px 16px;
        font-size: 12.5px;
        font-weight: 700;
    }
    QPushButton#settingsPrimaryBtn:hover { background-color: #166534; }
    QPushButton#settingsBlueBtn {
        background-color: #0284C7;
        color: #FFFFFF;
        border: 1px solid #0369A1;
        border-radius: 6px;
        padding: 7px 15px;
        font-size: 12.5px;
        font-weight: 700;
    }
    QPushButton#settingsBlueBtn:hover { background-color: #0369A1; }
    QPushButton#settingsSecondaryBtn {
        background-color: #EFF6FF;
        color: #1E40AF;
        border: 1px solid #BFDBFE;
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton#settingsSecondaryBtn:hover { background-color: #DBEAFE; }
    QPushButton#settingsSecondaryBtn:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }
    QPushButton#settingsGhostBtn {
        background-color: #F8FAFC;
        color: #334155;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton#settingsGhostBtn:hover { background-color: #E2E8F0; color: #0F172A; }
    QPushButton#settingsGhostBtn:disabled {
        background-color: #F8FAFC;
        color: #94A3B8;
        border-color: #E2E8F0;
    }
    QPushButton#settingsDangerBtn {
        background-color: #FEF2F2;
        color: #B91C1C;
        border: 1px solid #FECACA;
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton#settingsDangerBtn:hover { background-color: #FEE2E2; }
    QPushButton#settingsDangerBtn:disabled {
        background-color: #F8FAFC;
        color: #94A3B8;
        border-color: #E2E8F0;
    }
    """


__all__ = [
    "SETTINGS_COLORS",
    "SETTINGS_SECTION_META",
    "SettingsInfoBanner",
    "SettingsSectionCard",
    "SettingsSectionMeta",
    "apply_status_pill_style",
    "build_dialog_header",
    "build_settings_dialog_stylesheet",
    "build_settings_page_shell",
    "build_settings_stylesheet",
    "configure_responsive_combo",
    "install_settings_wheel_guard",
    "make_field_block",
    "tinted_svg_icon",
]
