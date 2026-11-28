"""Modulo `services/whatsapp/providers/whatsapp.py` dedicato a whatsapp (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

import re
from typing import Optional

from services.contracts.whatsapp import WhatsAppTransport
from services.whatsapp.desktop_transport import (
    dispatch_whatsapp_file,
    dispatch_whatsapp_message,
    dispatch_whatsapp_message_verified,
)
from services.whatsapp.interfaces import DispatchResult, IMessagingProvider
from services.whatsapp.meta_cloud import MetaCloudApiTransport, load_meta_cloud_config
from services.whatsapp.phone import (
    build_whatsapp_desktop_url,
    build_whatsapp_web_url,
    clean_urls_for_whatsapp,
    format_phone_display,
    normalize_phone_for_whatsapp,
)


class WhatsAppProvider(IMessagingProvider):
    """Adattatore e client di integrazione `WhatsAppProvider` per whats applicazione provider (del servizio di messaggistica WhatsApp/Telegram).

    Attributes:
        _transport: Parametro relativo a trasporto (`_transport`).
    """

    def __init__(self, transport: Optional[WhatsAppTransport] = None) -> None:
        """Inizializza una nuova istanza di `WhatsAppProvider` configurando lo stato interno e le dipendenze.

        Args:
            transport (Optional[WhatsAppTransport]): Parametro relativo a trasporto (`transport`).
        """
        self._transport = transport

    @property
    def provider_id(self) -> str:
        """Esegue l'operazione di provider ID (`provider_id`) di `WhatsAppProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "whatsapp"

    @property
    def display_name(self) -> str:
        """Esegue l'operazione di visualizzazione nome (`display_name`) di `WhatsAppProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "WhatsApp"

    @property
    def icon_resource(self) -> str:
        """Esegue l'operazione di icona risorsa / camera (`icon_resource`) di `WhatsAppProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "assets/icons/whatsapp.svg"

    @property
    def primary_color_hex(self) -> str:
        """Esegue l'operazione di primario colore hex (`primary_color_hex`) di `WhatsAppProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "#25D366"

    @property
    def recipient_label(self) -> str:
        """Esegue l'operazione di destinatario etichetta (`recipient_label`) di `WhatsAppProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "Numero di Telefono Destinatario:"

    @property
    def recipient_placeholder(self) -> str:
        """Esegue l'operazione di destinatario placeholder (`recipient_placeholder`) di `WhatsAppProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "+39 333 1234567 (anche senza prefisso)"

    @property
    def supports_link_sanitization(self) -> bool:
        """Verifica la condizione relativa a link sanitization (`supports_link_sanitization`) di `WhatsAppProvider`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return True

    @property
    def supports_auto_send(self) -> bool:
        """Verifica la condizione relativa a automatico invio (`supports_auto_send`) di `WhatsAppProvider`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return True

    def validate_and_normalize_recipient(
        self, raw_recipient: str, default_prefix: str = "39"
    ) -> tuple[Optional[str], Optional[str]]:
        """Verifica e valida e normalizzazione destinatario (`validate_and_normalize_recipient`) di `WhatsAppProvider`.

        Args:
            raw_recipient (str): Stringa grezza del recapito destinatario da validare e normalizzare.
            default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).

        Returns:
            tuple[Optional[str], Optional[str]]: Collezione degli elementi estratti o elaborati.
        """
        return normalize_phone_for_whatsapp(raw_recipient, default_prefix=default_prefix)

    def format_recipient_display(self, normalized_recipient: str) -> str:
        """Formatta e genera l'output per destinatario visualizzazione (`format_recipient_display`) di `WhatsAppProvider`.

        Args:
            normalized_recipient (str): Parametro relativo a normalizzato destinatario (`normalized_recipient`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return format_phone_display(normalized_recipient)

    def sanitize_message(self, message_text: str, strip_link_protocols: bool = True) -> str:
        """Normalizza e trasforma messaggio (`sanitize_message`) di `WhatsAppProvider`.

        Args:
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            strip_link_protocols (bool): Parametro relativo a rimozione link protocolli (`strip_link_protocols`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if strip_link_protocols:
            return clean_urls_for_whatsapp(message_text)
        return message_text or ""

    def build_dispatch_uris(self, recipient: str, message_text: str) -> dict[str, str]:
        """Costruisce e restituisce invio URI (`build_dispatch_uris`) di `WhatsAppProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.

        Returns:
            dict[str, str]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        clean_digits = re.sub(r"\D", "", str(recipient))
        return {
            "desktop": build_whatsapp_desktop_url(clean_digits, message_text),
            "web": build_whatsapp_web_url(clean_digits, message_text),
        }

    def dispatch(
        self,
        recipient: str,
        message_text: str,
        prefer_desktop: bool = True,
        auto_send: bool = True,
        *,
        wait_for_completion: bool = False,
    ) -> DispatchResult:
        """Esegue l'operazione di invio (`dispatch`) di `WhatsAppProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
        """
        clean_digits = re.sub(r"\D", "", str(recipient))
        transport = self._transport
        if transport is None:
            meta_cfg = load_meta_cloud_config()
            if meta_cfg.is_meta_ready:
                transport = MetaCloudApiTransport(meta_cfg)
        if transport is not None:
            extra_kw: dict[str, bool] = {"wait_for_completion": True} if wait_for_completion else {}
            ok, method, url, err_msg = transport.send_text(
                clean_digits,
                message_text,
                prefer_desktop=True,
                auto_send=auto_send,
                **extra_kw,
            )
            return DispatchResult(
                success=ok,
                method_used=method,
                target_uri=url,
                error=err_msg or None,
            )
        if prefer_desktop and auto_send and wait_for_completion:
            sent_ok, method, url, err_msg = dispatch_whatsapp_message_verified(
                clean_digits,
                message_text,
                prefer_desktop=prefer_desktop,
                auto_send=auto_send,
                wait_for_completion=True,
            )
            return DispatchResult(
                success=sent_ok,
                method_used=method,
                target_uri=url,
                error=err_msg or None,
            )
        method, url = dispatch_whatsapp_message(
            clean_digits,
            message_text,
            prefer_desktop=prefer_desktop,
            auto_send=auto_send,
            wait_for_completion=wait_for_completion,
        )
        if method == "blocked_web_disabled":
            return DispatchResult(
                success=False,
                method_used=method,
                target_uri=url,
                error="WhatsApp Web disabilitato dalla policy server-side: aprire WhatsApp Desktop sul Server o configurare Meta Cloud API.",
            )
        return DispatchResult(
            success=True,
            method_used=method,
            target_uri=url,
        )

    def dispatch_file(
        self,
        recipient: str,
        file_path: str,
        caption_text: str = "",
        prefer_desktop: bool = True,
        auto_send: bool = True,
        *,
        wait_for_completion: bool = False,
    ) -> DispatchResult:
        """Invia o notifica file (`dispatch_file`) di `WhatsAppProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            file_path (str): Percorso locale del file sul filesystem.
            caption_text (str): Didascalia testuale da associare al file allegato.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
        """
        clean_digits = re.sub(r"\D", "", str(recipient))
        transport = self._transport
        if transport is None:
            meta_cfg = load_meta_cloud_config()
            if meta_cfg.is_meta_ready:
                transport = MetaCloudApiTransport(meta_cfg)
        if transport is not None:
            extra_kw: dict[str, bool] = {"wait_for_completion": True} if wait_for_completion else {}
            copied_ok, method, url, err_msg = transport.send_file(
                clean_digits,
                file_path,
                caption_text=caption_text,
                prefer_desktop=True,
                auto_send=auto_send,
                **extra_kw,
            )
        else:
            copied_ok, method, url, err_msg = dispatch_whatsapp_file(
                clean_digits,
                file_path,
                caption_text=caption_text,
                prefer_desktop=prefer_desktop,
                auto_send=auto_send,
                wait_for_completion=wait_for_completion,
            )
        return DispatchResult(
            success=copied_ok,
            method_used=method,
            target_uri=url,
            error=err_msg or None,
        )
