"""Modulo `services/email/models.py` dedicato a modelli (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Optional, Tuple


@dataclass
class IncomingEmailMessage:
    """Classe `IncomingEmailMessage` che rappresenta e gestisce in ingresso email messaggio (del servizio Email SMTP/IMAP e firme operatore).

    Attributes:
        uid (str): Parametro relativo a UID messaggio IMAP (`uid`).
        folder (str): Parametro relativo a cartella (`folder`).
        message_id (str): Identificativo univoco relativo a messaggio (`message_id`).
        references (str): Parametro relativo a riferimenti (`references`).
        subject (str): Parametro relativo a oggetto dell'email (`subject`).
        sender_name (str): Stringa o testo per mittente nome (`sender_name`).
        sender_email (str): Parametro relativo a mittente email (`sender_email`).
        reply_to_email (str): Parametro relativo a risposta a email (`reply_to_email`).
        date_str (str): Stringa o testo per data stringa (`date_str`).
        formatted_date (str): Data o timestamp di riferimento per formattato data (`formatted_date`).
        snippet (str): Parametro relativo a estratto testuale (`snippet`).
        plain_body (str): Stringa o testo per testo semplice corpo (`plain_body`).
    """

    uid: str
    folder: str = "INBOX"
    message_id: str = ""
    references: str = ""
    subject: str = ""
    sender_name: str = ""
    sender_email: str = ""
    reply_to_email: str = ""
    date_str: str = ""
    formatted_date: str = ""
    snippet: str = ""
    plain_body: str = ""
    html_body: str = ""

    @property
    def effective_reply_email(self) -> str:
        """Esegue l'operazione di effettivo risposta email (`effective_reply_email`) di `IncomingEmailMessage`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if self.reply_to_email and "@" in self.reply_to_email:
            return self.reply_to_email.strip()
        return (self.sender_email or "").strip()

    @property
    def display_sender(self) -> str:
        """Esegue l'operazione di visualizzazione mittente (`display_sender`) di `IncomingEmailMessage`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        addr = self.effective_reply_email or self.sender_email
        name = (self.sender_name or "").strip()
        if name and addr and name.lower() != addr.lower():
            return f"{name} <{addr}>"
        return addr or name or "Mittente sconosciuto"

    @property
    def first_last_name_guess(self) -> Tuple[str, str]:
        """Esegue l'operazione di primo ultimo nome guess (`first_last_name_guess`) di `IncomingEmailMessage`.

        Returns:
            Tuple[str, str]: Collezione degli elementi estratti o elaborati.
        """
        name = (self.sender_name or "").strip().strip('"').strip("'")
        if not name or "@" in name:
            return "", ""
        parts = [p for p in name.split() if p]
        if len(parts) == 1:
            return parts[0], ""
        if len(parts) >= 2:
            return parts[0], " ".join(parts[1:])
        return "", ""


@dataclass
class EmailConfig:
    """Classe `EmailConfig` che rappresenta e gestisce email configurazione (del servizio Email SMTP/IMAP e firme operatore).

    Attributes:
        smtp_host (str): Parametro relativo a SMTP host (`smtp_host`).
        smtp_port (int): Parametro relativo a SMTP porta (`smtp_port`).
        smtp_encryption (str): Parametro relativo a SMTP cifratura (`smtp_encryption`).
        smtp_username (str): Parametro relativo a SMTP nome utente (`smtp_username`).
        smtp_password (str): Parametro relativo a SMTP password (`smtp_password`).
        sender_name (str): Stringa o testo per mittente nome (`sender_name`).
        sender_email (str): Parametro relativo a mittente email (`sender_email`).
        imap_host (str): Parametro relativo a IMAP host (`imap_host`).
        imap_port (int): Parametro relativo a IMAP porta (`imap_port`).
        imap_encryption (str): Parametro relativo a IMAP cifratura (`imap_encryption`).
        imap_username (str): Parametro relativo a IMAP nome utente (`imap_username`).
        imap_password (str): Parametro relativo a IMAP password (`imap_password`).
    """

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_encryption: str = "STARTTLS"  # "STARTTLS", "SSL/TLS", "NONE"
    smtp_username: str = ""
    smtp_password: str = ""
    sender_name: str = ""
    sender_email: str = ""

    imap_host: str = ""
    imap_port: int = 993
    imap_encryption: str = "SSL/TLS"  # "SSL/TLS", "STARTTLS", "NONE"
    imap_username: str = ""
    imap_password: str = ""
    imap_sent_folder: str = "Sent"
    imap_append_sent: bool = True
    email_bcc_self: bool = False

    @property
    def is_smtp_configured(self) -> bool:
        """Verifica la condizione relativa a SMTP configurato (`is_smtp_configured`) di `EmailConfig`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool((self.smtp_host or "").strip() and (self.sender_email or "").strip())

    @property
    def is_imap_ready_for_sent(self) -> bool:
        """Verifica la condizione relativa a IMAP prontezza operativa (/ready) per Posta Inviata (`is_imap_ready_for_sent`) di `EmailConfig`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return (not self.imap_append_sent) or bool((self.imap_host or "").strip())

    @classmethod
    def from_system_settings(cls, settings, default_sender_name: str = "") -> "EmailConfig":
        """Esegue l'operazione di da sistema impostazioni (`from_system_settings`) di `EmailConfig`.

        Args:
            settings: Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
            default_sender_name (str): Stringa o testo per predefinito mittente nome (`default_sender_name`).

        Returns:
            'EmailConfig': Istanza di `'EmailConfig'` risultante dall'esecuzione.
        """
        if not settings:
            return cls(sender_name=default_sender_name or "")
        def _get(key: str, default=None):
            """Esegue l'operazione di recupero (`_get`) di `EmailConfig`.

            Args:
                key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
                default: Valore predefinito da restituire qualora la chiave o il dato non sia presente.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            if isinstance(settings, Mapping):
                return settings.get(key, default)
            return getattr(settings, key, default)

        raw_append = _get("imap_append_sent", True)
        return cls(
            smtp_host=_get("smtp_host", "") or "",
            smtp_port=int(_get("smtp_port", 587) or 587),
            smtp_encryption=_get("smtp_encryption", "STARTTLS") or "STARTTLS",
            smtp_username=_get("smtp_username", "") or "",
            smtp_password=_get("smtp_password", "") or "",
            sender_name=(
                _get("sender_name", "")
                or _get("hotel_name", "")
                or default_sender_name
                or ""
            ),
            sender_email=_get("sender_email", "") or "",
            imap_host=_get("imap_host", "") or "",
            imap_port=int(_get("imap_port", 993) or 993),
            imap_encryption=_get("imap_encryption", "SSL/TLS") or "SSL/TLS",
            imap_username=_get("imap_username", "") or "",
            imap_password=_get("imap_password", "") or "",
            imap_sent_folder=_get("imap_sent_folder", "Sent") or "Sent",
            imap_append_sent=True if raw_append is None else bool(raw_append),
            email_bcc_self=bool(_get("email_bcc_self", False)),
        )


@dataclass
class OperatorSignature:
    """Classe `OperatorSignature` che rappresenta e gestisce operatore firma email (del servizio Email SMTP/IMAP e firme operatore).

    Attributes:
        id (int): Parametro relativo a ID (`id`).
        operator_name (str): Stringa o testo per operatore nome (`operator_name`).
        department (str): Parametro relativo a department (`department`).
        html_content (str): Contenuto del messaggio o del documento formattato in HTML.
        is_default (bool): Flag booleano di controllo per verifica predefinito (`is_default`).
        sort_order (int): Parametro relativo a ordinamento ordine (`sort_order`).
    """

    id: int
    operator_name: str
    department: str
    html_content: str
    is_default: bool = False
    sort_order: int = 0


@dataclass
class EmailSendRequest:
    """Schema Pydantic `EmailSendRequest` per la validazione e serializzazione di email invio richiesta (del servizio Email SMTP/IMAP e firme operatore).

    Attributes:
        recipient (str): Destinatario singolo del messaggio o dell'email.
        subject (str): Parametro relativo a oggetto dell'email (`subject`).
        html_content (str): Contenuto del messaggio o del documento formattato in HTML.
        custom_plain_text (Optional[str]): Stringa o testo per personalizzato testo semplice testo (`custom_plain_text`).
        in_reply_to (Optional[str]): Parametro relativo a in risposta a (`in_reply_to`).
        references (Optional[str]): Parametro relativo a riferimenti (`references`).
        reply_to_uid (Optional[str]): Parametro relativo a risposta a UID messaggio IMAP (`reply_to_uid`).
        reply_to_folder (str): Parametro relativo a risposta a cartella (`reply_to_folder`).
        attachments (list[str]): Parametro relativo a allegati (`attachments`).
    """

    recipient: str
    subject: str
    html_content: str
    custom_plain_text: Optional[str] = None
    in_reply_to: Optional[str] = None
    references: Optional[str] = None
    reply_to_uid: Optional[str] = None
    reply_to_folder: str = "INBOX"
    attachments: list[str] = field(default_factory=list)


@dataclass
class EmailDraft:
    """Classe `EmailDraft` che rappresenta e gestisce email bozza (del servizio Email SMTP/IMAP e firme operatore).

    Attributes:
        to (str): Parametro relativo a a (`to`).
        subject (str): Parametro relativo a oggetto dell'email (`subject`).
        html_body (str): Stringa o testo per HTML corpo (`html_body`).
        plain_body (Optional[str]): Stringa o testo per testo semplice corpo (`plain_body`).
        attachments (list[str]): Parametro relativo a allegati (`attachments`).
        default_signature_id (Optional[int]): Identificativo univoco relativo a predefinito firma email (`default_signature_id`).
        enable_inbox_reply (bool): Flag booleano di controllo per abilitazione casella Posta in Arrivo risposta (`enable_inbox_reply`).
        initial_inbox_query (str): Parametro relativo a iniziale casella Posta in Arrivo query (`initial_inbox_query`).
        doc_reference (str): Parametro relativo a documento riferimento (`doc_reference`).
        is_confirmation (bool): Flag booleano di controllo per verifica conferma (`is_confirmation`).
        editable_plain_mode (bool): Parametro relativo a modificabile testo semplice modalità (`editable_plain_mode`).
        recipient_label (str): Stringa o testo per destinatario etichetta (`recipient_label`).
    """

    to: str = ""
    subject: str = ""
    html_body: str = ""
    plain_body: Optional[str] = None
    attachments: list[str] = field(default_factory=list)
    default_signature_id: Optional[int] = None
    enable_inbox_reply: bool = False
    initial_inbox_query: str = ""
    doc_reference: str = ""
    is_confirmation: bool = False
    editable_plain_mode: bool = False
    recipient_label: str = ""
    subtitle_text: str = ""
