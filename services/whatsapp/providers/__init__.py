"""Modulo `services/whatsapp/providers/__init__.py` dedicato a inizializzazione (del servizio di messaggistica WhatsApp/Telegram)."""
from services.whatsapp.providers.telegram import TelegramProvider
from services.whatsapp.providers.whatsapp import WhatsAppProvider

__all__ = ["TelegramProvider", "WhatsAppProvider"]
