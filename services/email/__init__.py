"""Modulo `services/email/__init__.py` dedicato a inizializzazione (del servizio Email SMTP/IMAP e firme operatore)."""

from services.email.models import (
    EmailConfig,
    EmailDraft,
    EmailSendRequest,
    IncomingEmailMessage,
    OperatorSignature,
)
from services.email.signatures import (
    MARKDOWN_SIGNATURE_SEPARATOR,
    QUOTED_END_MARKER,
    QUOTED_START_MARKER,
    SIGNATURE_END_MARKER,
    SIGNATURE_START_MARKER,
    compose_html_with_signature,
    compose_markdown_with_signature,
    format_signature_markdown,
    format_signature_plain_email,
    generate_signature_html,
    strip_markdown_signature,
    strip_signature_from_html,
)


def register_email_persistence_adapters() -> None:
    """No-op nel Thin Client HTTP: la persistenza email risiede esclusivamente sul Server (`register_email_persistence_adapters`)."""
    return None


from services.email.transport import (
    EMAIL_REGEX,
    EmailService,
    build_email_subject,
    build_reply_subject,
    decode_imap_utf7,
    decode_mime_header_value,
    encode_imap_utf7,
    extract_snippet_lines,
    format_email_date,
    format_quoted_reply_html,
    format_quoted_reply_plain,
    html_to_plain_text,
    parse_raw_email_bytes,
    plain_text_to_basic_html,
    sanitize_incoming_html,
    validate_email_address,
)
from services.email.composer import (
    compose_email_html_body,
    compose_plain_text_override,
    format_inbox_list_item_text,
    format_reply_snippet_html,
    parse_and_validate_recipients,
)

__all__ = [
    "EMAIL_REGEX",
    "EmailConfig",
    "EmailDraft",
    "EmailSendRequest",
    "EmailService",
    "IncomingEmailMessage",
    "MARKDOWN_SIGNATURE_SEPARATOR",
    "OperatorSignature",
    "QUOTED_END_MARKER",
    "QUOTED_START_MARKER",
    "SIGNATURE_END_MARKER",
    "SIGNATURE_START_MARKER",
    "build_email_subject",
    "build_reply_subject",
    "compose_email_html_body",
    "compose_html_with_signature",
    "compose_markdown_with_signature",
    "compose_plain_text_override",
    "decode_imap_utf7",
    "decode_mime_header_value",
    "encode_imap_utf7",
    "extract_snippet_lines",
    "format_email_date",
    "format_inbox_list_item_text",
    "format_quoted_reply_html",
    "format_quoted_reply_plain",
    "format_reply_snippet_html",
    "format_signature_markdown",
    "format_signature_plain_email",
    "generate_signature_html",
    "html_to_plain_text",
    "parse_and_validate_recipients",
    "parse_raw_email_bytes",
    "plain_text_to_basic_html",
    "sanitize_incoming_html",
    "register_email_persistence_adapters",
    "strip_markdown_signature",
    "strip_signature_from_html",
    "validate_email_address",
]
