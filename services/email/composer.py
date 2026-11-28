"""Modulo `services/email/composer.py` dedicato a compositore (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations

import html
import re
from typing import Optional

from services.email.models import IncomingEmailMessage, OperatorSignature
from services.email.signatures import (
    compose_html_with_signature,
    format_signature_plain_email,
)
from services.email.transport import (
    format_quoted_reply_html,
    plain_text_to_basic_html,
    validate_email_address,
)


def parse_and_validate_recipients(
    raw_value: str,
    *,
    allow_multiple: bool = False,
) -> tuple[bool, Optional[str]]:
    """Analizza ed estrae e validazione destinatari (`parse_and_validate_recipients`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        raw_value (str): Parametro relativo a grezzo valore (`raw_value`).
        allow_multiple (bool): Flag booleano di controllo per abilitazione multiple (`allow_multiple`).

    Returns:
        tuple[bool, Optional[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if not allow_multiple:
        return validate_email_address(raw_value)
    recipients = [r.strip() for r in re.split(r"[,;]+", raw_value or "") if r.strip()]
    if not recipients:
        return False, "Inserire almeno un indirizzo email destinatario."
    for rec in recipients:
        valid, err = validate_email_address(rec)
        if not valid:
            return False, err or f"Indirizzo email non valido: '{rec}'."
    return True, None


def format_inbox_list_item_text(msg: IncomingEmailMessage) -> str:
    """Formatta e genera l'output per casella Posta in Arrivo elenco elemento testo (`format_inbox_list_item_text`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        msg (IncomingEmailMessage): Messaggio descrittivo o payload da inviare/registrare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    date_str = msg.formatted_date or msg.date_str or "Data N/D"
    sender_str = msg.display_sender
    subj_str = (msg.subject or "(Nessun oggetto)").strip()
    snippet_raw = (msg.snippet or msg.plain_body or "").strip()
    if snippet_raw:
        snippet_lines = [line.strip() for line in snippet_raw.splitlines() if line.strip()][:2]
        preview_txt = " / ".join(snippet_lines)
        if len(preview_txt) > 150:
            preview_txt = preview_txt[:149].rstrip() + "…"
        preview_line = f'💬 "{preview_txt}"'
    else:
        preview_line = "💬 (Nessun testo in anteprima)"
    return f"📅 {date_str}  •  👤 {sender_str}\n📌 {subj_str}\n{preview_line}"


def format_reply_snippet_html(msg: IncomingEmailMessage) -> str:
    """Formatta e genera l'output per risposta estratto testuale HTML (`format_reply_snippet_html`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        msg (IncomingEmailMessage): Messaggio descrittivo o payload da inviare/registrare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    snippet_txt = (msg.snippet or msg.plain_body or "").strip()
    snippet_escaped = (
        html.escape(snippet_txt).replace("\n", "<br>")
        if snippet_txt
        else "<i>(Nessun testo)</i>"
    )
    return (
        f"<b>💬 Messaggio a cui stai rispondendo "
        f"({html.escape(msg.formatted_date or msg.date_str)} — "
        f"{html.escape(msg.display_sender)}):</b><br>"
        f"«{snippet_escaped}»"
    )


def compose_email_html_body(
    *,
    base_html: str,
    current_html: str,
    signature_html: str,
    editable_plain_mode: bool = False,
    plain_text_body: str = "",
    manual_preview_override: bool = False,
    quoted_reply_email: Optional[IncomingEmailMessage] = None,
    include_quoted: bool = False,
) -> str:
    """Formatta e genera l'output per email HTML corpo (`compose_email_html_body`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        base_html (str): Stringa o testo per base HTML (`base_html`).
        current_html (str): Stringa o testo per corrente HTML (`current_html`).
        signature_html (str): Stringa o testo per firma email HTML (`signature_html`).
        editable_plain_mode (bool): Parametro relativo a modificabile testo semplice modalità (`editable_plain_mode`).
        plain_text_body (str): Stringa o testo per testo semplice testo corpo (`plain_text_body`).
        manual_preview_override (bool): Parametro relativo a manuale anteprima sovrascrittura (`manual_preview_override`).
        quoted_reply_email (Optional[IncomingEmailMessage]): Parametro relativo a citato risposta email (`quoted_reply_email`).
        include_quoted (bool): Flag booleano di controllo per inclusione citato (`include_quoted`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    quoted_html = (
        format_quoted_reply_html(quoted_reply_email)
        if include_quoted and quoted_reply_email is not None
        else ""
    )
    if editable_plain_mode:
        if manual_preview_override and current_html.strip():
            base = current_html
        else:
            base = plain_text_to_basic_html(plain_text_body)
        return compose_html_with_signature(
            base,
            signature_html,
            quoted_reply_html=quoted_html,
            strip_quoted=True,
            plain_separator="\n\n",
        )

    current_content = current_html if current_html.strip() else base_html
    return compose_html_with_signature(
        current_content,
        signature_html,
        quoted_reply_html=quoted_html,
    )


def compose_plain_text_override(
    *,
    editable_plain_mode: bool,
    manual_preview_override: bool,
    plain_text_body: str,
    signature_meta: Optional[OperatorSignature],
) -> Optional[str]:
    """Formatta e genera l'output per testo semplice testo sovrascrittura (`compose_plain_text_override`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        editable_plain_mode (bool): Parametro relativo a modificabile testo semplice modalità (`editable_plain_mode`).
        manual_preview_override (bool): Parametro relativo a manuale anteprima sovrascrittura (`manual_preview_override`).
        plain_text_body (str): Stringa o testo per testo semplice testo corpo (`plain_text_body`).
        signature_meta (Optional[OperatorSignature]): Parametro relativo a firma email metadati (`signature_meta`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not editable_plain_mode or manual_preview_override:
        return None
    plain_sig = (
        format_signature_plain_email(signature_meta.operator_name, signature_meta.department)
        if signature_meta is not None
        else ""
    )
    return plain_text_body.strip().rstrip() + plain_sig
