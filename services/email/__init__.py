"""Modulo `services/email/__init__.py` dedicato a inizializzazione (del servizio Email SMTP/IMAP e firme operatore)."""
import importlib.util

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
    """Avvia, configura o prepara email persistenza adattatori (`register_email_persistence_adapters`) (del servizio Email SMTP/IMAP e firme operatore).
    """
    from core.db.engine import register_seed_callback
    from services.email.orm import register_email_orm_models
    from services.email.storage import seed_default_email_signatures

    register_email_orm_models()
    register_seed_callback(seed_default_email_signatures)


def __getattr__(name: str):
    """Risolve in modo lazy le funzioni storage DB solo quando richieste su Server o locale (`__getattr__`).

    Args:
        name (str): Nome dell'attributo richiesto al package `services.email`.

    Returns:
        Any: Oggetto risolto dal sottomodulo `services.email.storage`.

    Raises:
        AttributeError: Se l'attributo non appartiene al package.
    """
    storage_exports = {
        "count_signatures",
        "delete_signature",
        "get_default_signature",
        "get_signature",
        "list_signatures",
        "load_email_config",
        "load_email_settings_values",
        "save_email_config",
        "save_signature",
        "seed_default_email_signatures",
        "set_default_signature",
    }
    if name in storage_exports:
        from services.email import storage as _storage

        return getattr(_storage, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza la disponibilità di moduli DB lato Server (`_has_module_spec`).

    Args:
        module_name (str): Nome del modulo da verificare.

    Returns:
        bool: `True` se disponibile nell'ambiente corrente.
    """
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


if _has_module_spec("core.db.engine") and _has_module_spec("sqlalchemy"):
    register_email_persistence_adapters()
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
    "count_signatures",
    "decode_imap_utf7",
    "decode_mime_header_value",
    "delete_signature",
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
    "get_default_signature",
    "get_signature",
    "html_to_plain_text",
    "list_signatures",
    "load_email_config",
    "load_email_settings_values",
    "parse_and_validate_recipients",
    "parse_raw_email_bytes",
    "plain_text_to_basic_html",
    "sanitize_incoming_html",
    "save_email_config",
    "save_signature",
    "seed_default_email_signatures",
    "set_default_signature",
    "register_email_persistence_adapters",
    "strip_markdown_signature",
    "strip_signature_from_html",
    "validate_email_address",
]
