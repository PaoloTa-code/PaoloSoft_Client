"""Modulo `services/whatsapp/providers/telegram.py` dedicato a Telegram (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

import re
import urllib.parse
from typing import Optional

from services.whatsapp.desktop_transport import open_uri_with_fallback
from services.whatsapp.interfaces import DispatchResult, IMessagingProvider
from services.whatsapp.phone import format_phone_display, normalize_phone_for_whatsapp


class TelegramProvider(IMessagingProvider):
    """Adattatore e client di integrazione `TelegramProvider` per Telegram provider (del servizio di messaggistica WhatsApp/Telegram).
    """

    @property
    def provider_id(self) -> str:
        """Esegue l'operazione di provider ID (`provider_id`) di `TelegramProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "telegram"

    @property
    def display_name(self) -> str:
        """Esegue l'operazione di visualizzazione nome (`display_name`) di `TelegramProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "Telegram"

    @property
    def icon_resource(self) -> str:
        """Esegue l'operazione di icona risorsa / camera (`icon_resource`) di `TelegramProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "assets/icons/telegram.svg"

    @property
    def primary_color_hex(self) -> str:
        """Esegue l'operazione di primario colore hex (`primary_color_hex`) di `TelegramProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "#0088cc"

    @property
    def recipient_label(self) -> str:
        """Esegue l'operazione di destinatario etichetta (`recipient_label`) di `TelegramProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "Username Telegram o Numero di Telefono:"

    @property
    def recipient_placeholder(self) -> str:
        """Esegue l'operazione di destinatario placeholder (`recipient_placeholder`) di `TelegramProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "@username oppure +39 333 1234567"

    def validate_and_normalize_recipient(
        self, raw_recipient: str, default_prefix: str = "39"
    ) -> tuple[Optional[str], Optional[str]]:
        """Verifica e valida e normalizzazione destinatario (`validate_and_normalize_recipient`) di `TelegramProvider`.

        Args:
            raw_recipient (str): Stringa grezza del recapito destinatario da validare e normalizzare.
            default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).

        Returns:
            tuple[Optional[str], Optional[str]]: Collezione degli elementi estratti o elaborati.
        """
        if not raw_recipient or not str(raw_recipient).strip():
            return None, "Destinatario non specificato."

        cleaned = str(raw_recipient).strip()
        if cleaned.startswith("@"):
            uname = cleaned[1:].strip()
            if not re.match(r"^[a-zA-Z0-9_]{5,32}$", uname):
                return None, "Lo username Telegram deve contenere tra 5 e 32 caratteri alfanumerici (o underscore)."
            return f"@{uname}", None

        digits, err = normalize_phone_for_whatsapp(cleaned, default_prefix=default_prefix)
        if err or not digits:
            return None, err or "Numero di telefono Telegram non valido."
        return digits, None

    def format_recipient_display(self, normalized_recipient: str) -> str:
        """Formatta e genera l'output per destinatario visualizzazione (`format_recipient_display`) di `TelegramProvider`.

        Args:
            normalized_recipient (str): Parametro relativo a normalizzato destinatario (`normalized_recipient`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not normalized_recipient:
            return ""
        if normalized_recipient.startswith("@"):
            return normalized_recipient
        return format_phone_display(normalized_recipient)

    def sanitize_message(self, message_text: str, strip_link_protocols: bool = True) -> str:
        """Normalizza e trasforma messaggio (`sanitize_message`) di `TelegramProvider`.

        Args:
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            strip_link_protocols (bool): Parametro relativo a rimozione link protocolli (`strip_link_protocols`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return message_text or ""

    def build_dispatch_uris(self, recipient: str, message_text: str) -> dict[str, str]:
        """Costruisce e restituisce invio URI (`build_dispatch_uris`) di `TelegramProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.

        Returns:
            dict[str, str]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        encoded_text = urllib.parse.quote(message_text or "", safe="")
        is_username = str(recipient).startswith("@")
        clean_user = str(recipient).lstrip("@")

        if is_username:
            desktop_url = f"tg://resolve?domain={clean_user}&text={encoded_text}"
            web_url = f"https://t.me/{clean_user}"
            if encoded_text:
                web_url = f"https://t.me/{clean_user}?text={encoded_text}"
        else:
            clean_digits = re.sub(r"\D", "", str(recipient))
            desktop_url = f"tg://resolve?phone={clean_digits}&text={encoded_text}"
            web_url = f"https://t.me/+{clean_digits}"
            if encoded_text:
                web_url = f"https://t.me/+{clean_digits}?text={encoded_text}"

        return {
            "desktop": desktop_url,
            "web": web_url,
        }

    def dispatch(
        self,
        recipient: str,
        message_text: str,
        prefer_desktop: bool = True,
        auto_send: bool = True,
    ) -> DispatchResult:
        """Esegue l'operazione di invio (`dispatch`) di `TelegramProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.

        Returns:
            DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
        """
        uris = self.build_dispatch_uris(recipient, message_text)
        method, target_uri = open_uri_with_fallback(
            uris["desktop"],
            uris["web"],
            prefer_desktop=prefer_desktop,
            allow_web_fallback=True,
        )
        return DispatchResult(success=True, method_used=method, target_uri=target_uri)
