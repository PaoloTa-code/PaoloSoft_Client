"""Modulo `services/whatsapp/__init__.py` dedicato a inizializzazione (del servizio di messaggistica WhatsApp/Telegram)."""
import importlib.util

from services.contracts.whatsapp import WhatsAppTransport
from services.whatsapp.attachment_staging import validate_whatsapp_attachment_bytes
from services.whatsapp.desktop_transport import (
    DesktopWhatsAppTransport,
    allow_whatsapp_foreground_transfer,
    build_dropfiles_clipboard_bytes,
    copy_file_to_windows_clipboard,
    dispatch_whatsapp_file,
    dispatch_whatsapp_message,
    dispatch_whatsapp_message_verified,
    ensure_whatsapp_staging_path,
    open_uri_with_fallback,
    schedule_whatsapp_auto_send,
    schedule_whatsapp_bring_to_front,
    schedule_whatsapp_file_auto_send,
    simulate_whatsapp_enter_keystroke,
    simulate_whatsapp_pdf_paste_and_send,
    stage_whatsapp_attachment_bytes,
    validate_whatsapp_attachment_file,
)
from services.whatsapp.interfaces import (
    DispatchResult,
    IMessagingProvider,
    MessagePayload,
    MessagingSettings,
)
from services.whatsapp.phone import (
    COMMON_COUNTRY_PREFIXES,
    build_whatsapp_desktop_url,
    build_whatsapp_universal_url,
    build_whatsapp_web_url,
    clean_phone_input,
    clean_urls_for_whatsapp,
    format_phone_display,
    normalize_phone_for_whatsapp,
    parse_and_validate_whatsapp_recipients,
)
from services.whatsapp.providers.telegram import TelegramProvider
from services.whatsapp.providers.whatsapp import WhatsAppProvider
from services.whatsapp.registry import (
    MessagingProviderRegistry,
    get_messaging_registry,
    send_message,
)


def __getattr__(name: str):
    """Carica in modo lazy le funzioni DB-backed di configurazione WhatsApp e Meta API (`__getattr__`).

    Args:
        name (str): Simbolo richiesto al package `services.whatsapp`.

    Returns:
        Any: Oggetto risolto da `meta_cloud` o `storage`.

    Raises:
        AttributeError: Se l'attributo non appartiene al package.
    """
    if name in ("MetaCloudApiConfig", "MetaCloudApiTransport", "load_meta_cloud_config", "save_meta_cloud_config"):
        from services.whatsapp import meta_cloud as _mc

        return getattr(_mc, name)
    if name == "load_messaging_settings":
        from services.whatsapp import storage as _ws

        return _ws.load_messaging_settings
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
    from services.whatsapp.meta_cloud import (
        MetaCloudApiConfig,
        MetaCloudApiTransport,
        load_meta_cloud_config,
        save_meta_cloud_config,
    )
    from services.whatsapp.storage import load_messaging_settings

__all__ = [
    "COMMON_COUNTRY_PREFIXES",
    "DesktopWhatsAppTransport",
    "DispatchResult",
    "IMessagingProvider",
    "MetaCloudApiConfig",
    "MetaCloudApiTransport",
    "WhatsAppTransport",
    "MessagePayload",
    "MessagingProviderRegistry",
    "MessagingSettings",
    "TelegramProvider",
    "WhatsAppProvider",
    "allow_whatsapp_foreground_transfer",
    "build_dropfiles_clipboard_bytes",
    "build_whatsapp_desktop_url",
    "build_whatsapp_universal_url",
    "build_whatsapp_web_url",
    "clean_phone_input",
    "clean_urls_for_whatsapp",
    "copy_file_to_windows_clipboard",
    "dispatch_whatsapp_file",
    "dispatch_whatsapp_message",
    "dispatch_whatsapp_message_verified",
    "ensure_whatsapp_staging_path",
    "format_phone_display",
    "get_messaging_registry",
    "load_messaging_settings",
    "load_meta_cloud_config",
    "normalize_phone_for_whatsapp",
    "open_uri_with_fallback",
    "parse_and_validate_whatsapp_recipients",
    "save_meta_cloud_config",
    "schedule_whatsapp_auto_send",
    "schedule_whatsapp_bring_to_front",
    "schedule_whatsapp_file_auto_send",
    "send_message",
    "simulate_whatsapp_enter_keystroke",
    "simulate_whatsapp_pdf_paste_and_send",
    "stage_whatsapp_attachment_bytes",
    "validate_whatsapp_attachment_bytes",
    "validate_whatsapp_attachment_file",
]
