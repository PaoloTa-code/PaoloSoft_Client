"""Modulo `services/whatsapp/registry.py` dedicato a registro (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

from typing import Optional

from services.whatsapp.interfaces import DispatchResult, IMessagingProvider
from services.whatsapp.providers.telegram import TelegramProvider
from services.whatsapp.providers.whatsapp import WhatsAppProvider


class MessagingProviderRegistry:
    """Classe `MessagingProviderRegistry` che rappresenta e gestisce messaggistica istantanea provider registro (del servizio di messaggistica WhatsApp/Telegram).

    Attributes:
        _providers (dict[str, IMessagingProvider]): Parametro relativo a provider (`_providers`).
    """

    def __init__(self) -> None:
        """Inizializza una nuova istanza di `MessagingProviderRegistry` configurando lo stato interno e le dipendenze.
        """
        self._providers: dict[str, IMessagingProvider] = {}

    def register(self, provider: IMessagingProvider) -> None:
        """Esegue l'operazione di registrazione (`register`) di `MessagingProviderRegistry`.

        Args:
            provider (IMessagingProvider): Parametro relativo a provider (`provider`).
        """
        self._providers[provider.provider_id.lower()] = provider

    def get(self, provider_id: str) -> Optional[IMessagingProvider]:
        """Esegue l'operazione di recupero (`get`) di `MessagingProviderRegistry`.

        Args:
            provider_id (str): Identificativo univoco relativo a provider (`provider_id`).

        Returns:
            Optional[IMessagingProvider]: Istanza di `Optional[IMessagingProvider]` risultante dall'esecuzione.
        """
        return self._providers.get(provider_id.lower())

    def has(self, provider_id: str) -> bool:
        """Esegue l'operazione di presenza di (`has`) di `MessagingProviderRegistry`.

        Args:
            provider_id (str): Identificativo univoco relativo a provider (`provider_id`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return provider_id.lower() in self._providers

    def get_all(self) -> list[IMessagingProvider]:
        """Recupera e restituisce tutti gli elementi (`get_all`) di `MessagingProviderRegistry`.

        Returns:
            list[IMessagingProvider]: Collezione degli elementi estratti o elaborati.
        """
        return list(self._providers.values())


_global_registry: Optional[MessagingProviderRegistry] = None


def get_messaging_registry() -> MessagingProviderRegistry:
    """Recupera e restituisce messaggistica istantanea registro (`get_messaging_registry`) (del servizio di messaggistica WhatsApp/Telegram).

    Returns:
        MessagingProviderRegistry: Stringa formattata o percorso risultante dall'elaborazione.
    """
    global _global_registry
    if _global_registry is None:
        _global_registry = MessagingProviderRegistry()
        _global_registry.register(WhatsAppProvider())
        _global_registry.register(TelegramProvider())
    return _global_registry


def send_message(
    recipient: str,
    text: str,
    *,
    provider_id: str = "whatsapp",
    default_prefix: str = "39",
    prefer_desktop: bool = True,
    auto_send: bool = True,
    strip_link_protocols: bool = True,
    wait_for_completion: bool = False,
) -> DispatchResult:
    """Invia o notifica messaggio (`send_message`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        recipient (str): Destinatario singolo del messaggio o dell'email.
        text (str): Stringa di testo da analizzare, formattare o visualizzare.
        provider_id (str): Identificativo univoco relativo a provider (`provider_id`).
        default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
        prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
        auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
        strip_link_protocols (bool): Parametro relativo a rimozione link protocolli (`strip_link_protocols`).
        wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

    Returns:
        DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
    """
    provider = get_messaging_registry().get(provider_id)
    if not provider:
        return DispatchResult(
            success=False,
            method_used="",
            target_uri="",
            error=f"Unknown messaging provider: {provider_id}",
        )
    normalized, err = provider.validate_and_normalize_recipient(recipient, default_prefix=default_prefix)
    if err or not normalized:
        return DispatchResult(
            success=False,
            method_used="",
            target_uri="",
            error=err or "Invalid recipient",
        )
    clean_text = provider.sanitize_message(text, strip_link_protocols=strip_link_protocols)
    if wait_for_completion and isinstance(provider, WhatsAppProvider):
        return provider.dispatch(
            normalized,
            clean_text,
            prefer_desktop=prefer_desktop,
            auto_send=auto_send,
            wait_for_completion=True,
        )
    return provider.dispatch(
        normalized,
        clean_text,
        prefer_desktop=prefer_desktop,
        auto_send=auto_send,
    )
