"""Modulo `services/whatsapp/__init__.py` dedicato a inizializzazione (del servizio di messaggistica WhatsApp/Telegram)."""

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
    """Carica in modo lazy le classi e helper di configurazione Meta Cloud API (`__getattr__`).

    Args:
        name (str): Simbolo richiesto al package `services.whatsapp`.

    Returns:
        Any: Oggetto risolto da `services.whatsapp.meta_cloud`.

    Raises:
        AttributeError: Se l'attributo non appartiene al package.
    """
    if name in ("MetaCloudApiConfig", "MetaCloudApiTransport", "load_meta_cloud_config", "save_meta_cloud_config"):
        from services.whatsapp import meta_cloud as _mc

        return getattr(_mc, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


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
