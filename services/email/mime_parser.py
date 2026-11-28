"""Modulo `services/email/mime_parser.py` dedicato a messaggio MIME parser (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations

import base64
import email
import html
import logging
import os
import re
import socket
from email.header import Header, decode_header
from email.message import Message as EmailMessage
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid, parseaddr, parsedate_to_datetime
from typing import List, Optional, Tuple

from services.email.models import EmailConfig, IncomingEmailMessage

logger = logging.getLogger(__name__)

EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$"
)


def decode_mime_header_value(raw_val: Optional[str]) -> str:
    """Analizza ed estrae messaggio MIME intestazione valore (`decode_mime_header_value`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        raw_val (Optional[str]): Parametro relativo a grezzo valore (`raw_val`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not raw_val:
        return ""
    try:
        chunks = decode_header(str(raw_val))
        out: list[str] = []
        for part, enc in chunks:
            if isinstance(part, bytes):
                charset = enc or "utf-8"
                try:
                    out.append(part.decode(charset, errors="replace"))
                except LookupError:
                    out.append(part.decode("utf-8", errors="replace"))
            else:
                out.append(str(part))
        return re.sub(r"\s+", " ", "".join(out)).strip()
    except Exception:
        return str(raw_val).strip()


def format_email_date(raw_date: Optional[str]) -> str:
    """Formatta e genera l'output per email data (`format_email_date`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        raw_date (Optional[str]): Data o timestamp di riferimento per grezzo data (`raw_date`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not raw_date:
        return ""
    try:
        dt = parsedate_to_datetime(str(raw_date).strip())
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%d/%m/%Y %H:%M")
    except Exception:
        return str(raw_date).strip()[:22]


def _sanitize_header_value(value: Optional[str]) -> str:
    """Normalizza e trasforma intestazione valore (`_sanitize_header_value`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        value (Optional[str]): Valore da assegnare, convertire o validare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not value:
        return ""
    return re.sub(r"[\r\n]+", " ", str(value)).strip()


def sanitize_incoming_html(raw_html: str) -> str:
    """Normalizza e trasforma in ingresso HTML (`sanitize_incoming_html`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        raw_html (str): Stringa o testo per grezzo HTML (`raw_html`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not raw_html:
        return ""
    cleaned = raw_html
    for tag in ("script", "style", "head", "iframe", "object", "embed", "applet", "svg", "form", "noscript"):
        cleaned = re.sub(rf"(?is)<{tag}\b[^>]*>.*?</{tag}>", "", cleaned)
        cleaned = re.sub(rf"(?is)<{tag}\b[^>]*/?>", "", cleaned)
    cleaned = re.sub(r"(?is)<(?:meta|link|base)\b[^>]*/?>", "", cleaned)
    body_match = re.search(r"(?is)<body[^>]*>(.*?)</body>", cleaned)
    if body_match:
        cleaned = body_match.group(1)
    cleaned = re.sub(r"(?i)</?html[^>]*>", "", cleaned)
    cleaned = re.sub(r"(?i)<!doctype[^>]*>", "", cleaned)
    # Strip inline event handlers (onclick=, onerror=, onload=, etc.)
    cleaned = re.sub(r"""(?i)\s+on[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""", "", cleaned)
    # Neutralize dangerous URI schemes inside href/src/action attributes
    cleaned = re.sub(
        r"""(?i)\b(href|src|action)\s*=\s*(["'])\s*(?:javascript|vbscript|data\s*:\s*text/html)\s*:[^"']*\2""",
        r'\1=\2#\2',
        cleaned,
    )
    cleaned = re.sub(
        r"""(?i)\b(href|src|action)\s*=\s*(?:javascript|vbscript|data\s*:\s*text/html)\s*:[^\s>]+""",
        r'\1="#"',
        cleaned,
    )
    return cleaned.strip()


def extract_snippet_lines(plain_text: str, max_lines: int = 3, max_chars: int = 220) -> str:
    """Analizza ed estrae estratto testuale righe (`extract_snippet_lines`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        plain_text (str): Stringa o testo per testo semplice testo (`plain_text`).
        max_lines (int): Parametro relativo a massimo righe (`max_lines`).
        max_chars (int): Parametro relativo a massimo chars (`max_chars`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not plain_text:
        return ""
    lines: list[str] = []
    quoted_fallback: list[str] = []
    for raw_line in plain_text.splitlines():
        cleaned_line = re.sub(r"\s+", " ", raw_line).strip()
        if not cleaned_line:
            continue
        if cleaned_line.startswith(">"):
            if len(quoted_fallback) < max_lines:
                quoted_fallback.append(cleaned_line)
            continue
        lines.append(cleaned_line)
        if len(lines) >= max_lines:
            break
    joined = "\n".join(lines if lines else quoted_fallback)
    if len(joined) > max_chars:
        return joined[: max_chars - 1].rstrip() + "…"
    return joined


def parse_raw_email_bytes(
    raw_bytes: bytes,
    uid: str = "",
    folder: str = "INBOX",
) -> IncomingEmailMessage:
    """Analizza ed estrae grezzo email byte (`parse_raw_email_bytes`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        raw_bytes (bytes): Parametro relativo a grezzo byte (`raw_bytes`).
        uid (str): Parametro relativo a UID messaggio IMAP (`uid`).
        folder (str): Parametro relativo a cartella (`folder`).

    Returns:
        IncomingEmailMessage: Istanza di `IncomingEmailMessage` risultante dall'esecuzione.
    """
    msg: EmailMessage = email.message_from_bytes(raw_bytes)

    subject = decode_mime_header_value(msg.get("Subject", ""))
    message_id = (msg.get("Message-ID") or msg.get("Message-Id") or "").strip()
    references_raw = msg.get("References") or ""
    references = re.sub(r"\s+", " ", str(references_raw)).strip()
    date_str = (msg.get("Date") or "").strip()
    formatted_date = format_email_date(date_str)

    from_decoded = decode_mime_header_value(msg.get("From", ""))
    sender_name, sender_email = parseaddr(from_decoded)
    sender_name = decode_mime_header_value(sender_name).strip().strip('"')
    sender_email = (sender_email or "").strip()

    reply_to_decoded = decode_mime_header_value(msg.get("Reply-To", ""))
    _, reply_to_email = parseaddr(reply_to_decoded)
    reply_to_email = (reply_to_email or "").strip()

    plain_parts: list[str] = []
    html_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            content_type = (part.get_content_type() or "").lower()
            disposition = str(part.get("Content-Disposition") or "").lower()
            if "attachment" in disposition:
                continue
            if content_type not in ("text/plain", "text/html"):
                continue
            payload = part.get_payload(decode=True)
            if not isinstance(payload, bytes):
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                decoded_text = payload.decode(charset, errors="replace")
            except LookupError:
                decoded_text = payload.decode("utf-8", errors="replace")
            if content_type == "text/plain":
                plain_parts.append(decoded_text)
            elif content_type == "text/html":
                html_parts.append(decoded_text)
    else:
        content_type = (msg.get_content_type() or "text/plain").lower()
        payload = msg.get_payload(decode=True)
        if isinstance(payload, bytes):
            charset = msg.get_content_charset() or "utf-8"
            try:
                decoded_text = payload.decode(charset, errors="replace")
            except LookupError:
                decoded_text = payload.decode("utf-8", errors="replace")
            if content_type == "text/html":
                html_parts.append(decoded_text)
            else:
                plain_parts.append(decoded_text)

    html_body = "\n".join(html_parts).strip()
    plain_body = "\n".join(plain_parts).strip()
    if not plain_body and html_body:
        plain_body = html_to_plain_text(html_body)

    snippet = extract_snippet_lines(plain_body)

    return IncomingEmailMessage(
        uid=str(uid),
        folder=folder,
        message_id=message_id,
        references=references,
        subject=subject or "(Nessun oggetto)",
        sender_name=sender_name,
        sender_email=sender_email,
        reply_to_email=reply_to_email,
        date_str=date_str,
        formatted_date=formatted_date,
        snippet=snippet,
        plain_body=plain_body,
        html_body=html_body,
    )


def encode_imap_utf7(folder_name: str) -> str:
    """Formatta e genera l'output per IMAP Modified UTF-7 (`encode_imap_utf7`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        folder_name (str): Stringa o testo per cartella nome (`folder_name`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not folder_name:
        return ""
    out: list[str] = []
    non_ascii_buf: list[str] = []

    def _flush_buf() -> None:
        """Esegue l'operazione di scaricamento buffer buf (`_flush_buf`) (del servizio Email SMTP/IMAP e firme operatore).
        """
        if not non_ascii_buf:
            return
        chunk = "".join(non_ascii_buf).encode("utf-16-be")
        b64 = base64.b64encode(chunk).decode("ascii").rstrip("=").replace("/", ",")
        out.append(f"&{b64}-")
        non_ascii_buf.clear()

    for ch in folder_name:
        code = ord(ch)
        if 0x20 <= code <= 0x7E:
            _flush_buf()
            if ch == "&":
                out.append("&-")
            else:
                out.append(ch)
        else:
            non_ascii_buf.append(ch)
    _flush_buf()
    return "".join(out)


def decode_imap_utf7(encoded_name: str) -> str:
    """Analizza ed estrae IMAP Modified UTF-7 (`decode_imap_utf7`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        encoded_name (str): Stringa o testo per codificato nome (`encoded_name`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not encoded_name or "&" not in encoded_name:
        return encoded_name or ""

    def _replace(match: re.Match) -> str:
        """Esegue l'operazione di sostituzione (`_replace`) (del servizio Email SMTP/IMAP e firme operatore).

        Args:
            match (re.Match): Parametro relativo a corrispondenza (`match`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        b64_part = match.group(1)
        if not b64_part:
            return "&"
        std_b64 = b64_part.replace(",", "/")
        pad = (-len(std_b64)) % 4
        if pad:
            std_b64 += "=" * pad
        try:
            return base64.b64decode(std_b64).decode("utf-16-be")
        except Exception:
            return match.group(0)

    return re.sub(r"&([A-Za-z0-9+,]*)-", _replace, encoded_name)


def validate_email_address(raw_email: str) -> Tuple[bool, Optional[str]]:
    """Verifica e valida email indirizzo (`validate_email_address`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        raw_email (str): Parametro relativo a grezzo email (`raw_email`).

    Returns:
        Tuple[bool, Optional[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if not raw_email or not str(raw_email).strip():
        return False, "Indirizzo email non specificato."
    cleaned = str(raw_email).strip()
    if not EMAIL_REGEX.match(cleaned):
        return False, "Formato email non valido (es. nome@dominio.it)."
    return True, None


_EMAIL_SUBJECT_LABELS: dict[str, dict[str, str]] = {
    "IT": {"quote": "Preventivo di Soggiorno", "confirmation": "Conferma di Prenotazione", "ref": "Rif"},
    "EN": {"quote": "Stay Quotation", "confirmation": "Booking Confirmation", "ref": "Ref"},
    "DE": {"quote": "Aufenthaltsangebot", "confirmation": "Buchungsbestätigung", "ref": "Ref"},
    "FR": {"quote": "Devis de Séjour", "confirmation": "Confirmation de Réservation", "ref": "Réf"},
    "ES": {"quote": "Presupuesto de Estancia", "confirmation": "Confirmación de Reserva", "ref": "Ref"},
}


def build_email_subject(
    reference_code: str,
    is_confirmation: bool = False,
    *,
    language: str = "IT",
    custom_template: Optional[str] = None,
) -> str:
    """Costruisce e restituisce email oggetto dell'email (`build_email_subject`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        reference_code (str): Stringa o testo per riferimento codice (`reference_code`).
        is_confirmation (bool): Flag booleano di controllo per verifica conferma (`is_confirmation`).
        language (str): Codice lingua ISO del documento (es. `'IT'`, `'EN'`, `'DE'`, `'FR'`, `'ES'`).
        custom_template (Optional[str]): Template opzionale personalizzato con segnaposto `{ref}`.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean_ref = (reference_code or "").strip()
    if custom_template and str(custom_template).strip():
        try:
            rendered = str(custom_template).strip().replace("{ref}", clean_ref).replace("{{ref}}", clean_ref)
            return rendered.strip()
        except Exception:
            pass
    lang_code = str(language or "IT").strip().upper()
    bundle = _EMAIL_SUBJECT_LABELS.get(lang_code) or _EMAIL_SUBJECT_LABELS["IT"]
    base_title = bundle["confirmation"] if is_confirmation else bundle["quote"]
    if clean_ref:
        return f"{base_title} {bundle['ref']}: {clean_ref}"
    return base_title


def build_reply_subject(
    original_subject: str,
    reference_code: str = "",
    is_confirmation: bool = False,
) -> str:
    """Costruisce e restituisce risposta oggetto dell'email (`build_reply_subject`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        original_subject (str): Stringa o testo per originale oggetto dell'email (`original_subject`).
        reference_code (str): Stringa o testo per riferimento codice (`reference_code`).
        is_confirmation (bool): Flag booleano di controllo per verifica conferma (`is_confirmation`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    orig_clean = (original_subject or "").strip()
    if not orig_clean or orig_clean == "(Nessun oggetto)":
        return build_email_subject(reference_code, is_confirmation=is_confirmation)

    stripped_subj = re.sub(r"^(?:(?:re|r|rif|aw)\s*:\s*)+", "", orig_clean, flags=re.IGNORECASE).strip()
    if not stripped_subj:
        stripped_subj = orig_clean

    clean_ref = (reference_code or "").strip()
    if not clean_ref or clean_ref.lower() in stripped_subj.lower():
        return f"Re: {stripped_subj}"

    doc_label = "Conferma Rif" if is_confirmation else "Preventivo Rif"
    return f"Re: {stripped_subj} ({doc_label}: {clean_ref})"


def format_quoted_reply_html(incoming: IncomingEmailMessage) -> str:
    """Formatta e genera l'output per citato risposta HTML (`format_quoted_reply_html`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        incoming (IncomingEmailMessage): Parametro relativo a in ingresso (`incoming`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not incoming:
        return ""
    date_part = html.escape(incoming.formatted_date or incoming.date_str or "")
    sender_name = html.escape(incoming.sender_name or incoming.effective_reply_email or "Ospite")
    sender_addr = html.escape(incoming.effective_reply_email or incoming.sender_email or "")
    sender_html = (
        f"<b>{sender_name}</b> &lt;{sender_addr}&gt;"
        if sender_addr and sender_name.lower() != sender_addr.lower()
        else f"<b>{sender_addr or sender_name}</b>"
    )
    if date_part:
        attribution = f"Il giorno {date_part}, {sender_html} ha scritto:"
    else:
        attribution = f"{sender_html} ha scritto:"

    if incoming.html_body and incoming.html_body.strip():
        inner_html = sanitize_incoming_html(incoming.html_body)
    else:
        escaped_plain = html.escape(incoming.plain_body or incoming.snippet or "")
        inner_html = escaped_plain.replace("\n", "<br>\n")

    return (
        "\n<!-- START QUOTED EMAIL -->\n"
        '<div class="email-reply-quote" style="margin-top: 28px; padding-top: 16px; border-top: 1px solid #cbd5e1; '
        'font-family: Arial, sans-serif; font-size: 13px; color: #334155;">\n'
        f'  <div style="color: #64748b; font-size: 12px; margin-bottom: 10px;">{attribution}</div>\n'
        '  <blockquote style="margin: 0 0 0 8px; padding: 4px 0 4px 12px; border-left: 3px solid #94a3b8; color: #334155;">\n'
        f"    {inner_html}\n"
        "  </blockquote>\n"
        "</div>\n"
        "<!-- END QUOTED EMAIL -->\n"
    )


def format_quoted_reply_plain(incoming: IncomingEmailMessage) -> str:
    """Formatta e genera l'output per citato risposta testo semplice (`format_quoted_reply_plain`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        incoming (IncomingEmailMessage): Parametro relativo a in ingresso (`incoming`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not incoming:
        return ""
    date_part = incoming.formatted_date or incoming.date_str or ""
    sender_str = incoming.display_sender
    header_line = (
        f"Il giorno {date_part}, {sender_str} ha scritto:"
        if date_part
        else f"{sender_str} ha scritto:"
    )
    raw_body = (
        incoming.plain_body or html_to_plain_text(incoming.html_body) or incoming.snippet or ""
    ).strip()
    quoted_lines = [f"> {line}" if line.strip() else ">" for line in raw_body.splitlines()]
    return f"\n\n{header_line}\n" + "\n".join(quoted_lines)


def plain_text_to_basic_html(plain_text: str) -> str:
    """Esegue l'operazione di testo semplice testo a basic HTML (`plain_text_to_basic_html`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        plain_text (str): Stringa o testo per testo semplice testo (`plain_text`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    escaped_text = (
        (plain_text or "")
        .strip()
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )
    return (
        "<div style='font-family: Arial, Helvetica, sans-serif; font-size: 14px; line-height: 1.6; color: #1e293b;'>\n"
        f"{escaped_text}\n"
        "</div>"
    )


def html_to_plain_text(html_content: str) -> str:
    """Esegue l'operazione di HTML a testo semplice testo (`html_to_plain_text`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        html_content (str): Contenuto del messaggio o del documento formattato in HTML.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not html_content:
        return ""
    text = html_content
    text = re.sub(r"(?i)<style[\s\S]*?</style>", "", text)
    text = re.sub(r"(?i)<script[\s\S]*?</script>", "", text)
    text = re.sub(r"(?i)<h[1-6][^>]*>", "\n\n", text)
    text = re.sub(r"(?i)</h[1-6]>", "\n", text)
    text = re.sub(r"(?i)<p[^>]*>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "\n  • ", text)
    text = re.sub(r"(?i)</li>", "", text)
    text = re.sub(r"(?i)<tr[^>]*>", "\n", text)
    text = re.sub(r"(?i)<td[^>]*>", "  |  ", text)
    text = re.sub(r"(?i)<div[^>]*>", "\n", text)
    text = re.sub(r"(?i)</div>", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def build_outbound_mime_message(
    *,
    clean_recipients: List[str],
    subject: str,
    html_content: str,
    config: EmailConfig,
    custom_plain_text: Optional[str] = None,
    in_reply_to: Optional[str] = None,
    references: Optional[str] = None,
    attachments: Optional[List[str]] = None,
) -> Tuple[bytes, List[str]]:
    """Costruisce e restituisce in uscita messaggio MIME messaggio (`build_outbound_mime_message`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        clean_recipients (List[str]): Parametro relativo a pulizia destinatari (`clean_recipients`).
        subject (str): Parametro relativo a oggetto dell'email (`subject`).
        html_content (str): Contenuto del messaggio o del documento formattato in HTML.
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
        custom_plain_text (Optional[str]): Stringa o testo per personalizzato testo semplice testo (`custom_plain_text`).
        in_reply_to (Optional[str]): Parametro relativo a in risposta a (`in_reply_to`).
        references (Optional[str]): Parametro relativo a riferimenti (`references`).
        attachments (Optional[List[str]]): Parametro relativo a allegati (`attachments`).

    Returns:
        Tuple[bytes, List[str]]: Collezione degli elementi estratti o elaborati.
    """
    plain_text = custom_plain_text or html_to_plain_text(html_content)

    has_attachments = bool(attachments and any(os.path.isfile(a) for a in attachments))
    if has_attachments:
        msg = MIMEMultipart("mixed")
        alt_part = MIMEMultipart("alternative")
        alt_part.attach(MIMEText(plain_text, "plain", "utf-8"))
        alt_part.attach(MIMEText(html_content, "html", "utf-8"))
        msg.attach(alt_part)

        for att_path in attachments or []:
            if os.path.isfile(att_path):
                fname = _sanitize_header_value(os.path.basename(att_path)) or "allegato"
                try:
                    with open(att_path, "rb") as af:
                        part = MIMEApplication(af.read())
                    part.add_header("Content-Disposition", "attachment", filename=("utf-8", "", fname))
                    msg.attach(part)
                except Exception as att_err:
                    logger.warning("Could not attach file '%s': %s", att_path, att_err)
    else:
        msg = MIMEMultipart("alternative")
        msg.attach(MIMEText(plain_text, "plain", "utf-8"))
        msg.attach(MIMEText(html_content, "html", "utf-8"))

    clean_subject = _sanitize_header_value(subject)
    msg["Subject"] = Header(clean_subject, "utf-8")
    clean_sender_name = _sanitize_header_value(config.sender_name)
    clean_sender_email = _sanitize_header_value(config.sender_email)
    sender_hdr = (
        formataddr((clean_sender_name, clean_sender_email))
        if clean_sender_name
        else clean_sender_email
    )
    msg["From"] = sender_hdr
    sanitized_recipients = [_sanitize_header_value(r) for r in clean_recipients if _sanitize_header_value(r)]
    msg["To"] = ", ".join(sanitized_recipients)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(
        domain=_sanitize_header_value(config.smtp_host) or socket.getfqdn() or "paolosoft.local"
    )

    clean_irt = _sanitize_header_value(in_reply_to)
    clean_refs = _sanitize_header_value(references)
    if clean_irt:
        msg["In-Reply-To"] = clean_irt
        if clean_refs:
            if clean_irt not in clean_refs:
                clean_refs = f"{clean_refs} {clean_irt}"
            msg["References"] = clean_refs
        else:
            msg["References"] = clean_irt
    elif clean_refs:
        msg["References"] = clean_refs

    # RFC 5322: BCC recipients go strictly in the SMTP envelope, NEVER in a MIME "Bcc:" header
    recipients_list = list(sanitized_recipients)
    if config.email_bcc_self and clean_sender_email:
        if clean_sender_email.lower() not in {r.lower() for r in recipients_list}:
            recipients_list.append(clean_sender_email)

    return msg.as_bytes(), recipients_list
