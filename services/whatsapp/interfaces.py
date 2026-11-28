"""Modulo `services/whatsapp/interfaces.py` dedicato a interfacce (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class DispatchResult:
    """Classe `DispatchResult` che rappresenta e gestisce invio risultato (del servizio di messaggistica WhatsApp/Telegram).

    Attributes:
        success (bool): Parametro relativo a success (`success`).
        method_used (str): Parametro relativo a metodo utilizzato (`method_used`).
        target_uri (str): Indirizzo URL/URI per destinazione / target URI (`target_uri`).
        error (Optional[str]): Parametro relativo a errore (`error`).
    """

    success: bool
    method_used: str  # e.g. "desktop", "web", "api"
    target_uri: str
    error: Optional[str] = None


@dataclass
class MessagePayload:
    """Classe `MessagePayload` che rappresenta e gestisce messaggio payload (del servizio di messaggistica WhatsApp/Telegram).

    Attributes:
        recipient (str): Destinatario singolo del messaggio o dell'email.
        body (str): Parametro relativo a corpo (`body`).
        metadata (dict[str, Any]): Parametro relativo a metadati (`metadata`).
    """

    recipient: str
    body: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MessagingSettings:
    """Classe `MessagingSettings` che rappresenta e gestisce messaggistica istantanea impostazioni (del servizio di messaggistica WhatsApp/Telegram).

    Attributes:
        default_country_prefix (str): Parametro relativo a predefinito paese prefisso (`default_country_prefix`).
        whatsapp_auto_send_enter (bool): Parametro relativo a whatsapp automatico invio tasto Invio (`whatsapp_auto_send_enter`).
    """

    default_country_prefix: str = "39"
    whatsapp_auto_send_enter: bool = True


class IMessagingProvider(ABC):
    """Adattatore e client di integrazione `IMessagingProvider` per imessaging provider (del servizio di messaggistica WhatsApp/Telegram).
    """

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """Esegue l'operazione di provider ID (`provider_id`) di `IMessagingProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Esegue l'operazione di visualizzazione nome (`display_name`) di `IMessagingProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @property
    @abstractmethod
    def icon_resource(self) -> str:
        """Esegue l'operazione di icona risorsa / camera (`icon_resource`) di `IMessagingProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @property
    @abstractmethod
    def primary_color_hex(self) -> str:
        """Esegue l'operazione di primario colore hex (`primary_color_hex`) di `IMessagingProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @property
    def recipient_label(self) -> str:
        """Esegue l'operazione di destinatario etichetta (`recipient_label`) di `IMessagingProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "Destinatario:"

    @property
    def recipient_placeholder(self) -> str:
        """Esegue l'operazione di destinatario placeholder (`recipient_placeholder`) di `IMessagingProvider`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return ""

    @property
    def supports_link_sanitization(self) -> bool:
        """Verifica la condizione relativa a link sanitization (`supports_link_sanitization`) di `IMessagingProvider`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return False

    @property
    def supports_auto_send(self) -> bool:
        """Verifica la condizione relativa a automatico invio (`supports_auto_send`) di `IMessagingProvider`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return False

    @abstractmethod
    def validate_and_normalize_recipient(
        self, raw_recipient: str, default_prefix: str = "39"
    ) -> tuple[Optional[str], Optional[str]]:
        """Verifica e valida e normalizzazione destinatario (`validate_and_normalize_recipient`) di `IMessagingProvider`.

        Args:
            raw_recipient (str): Stringa grezza del recapito destinatario da validare e normalizzare.
            default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).

        Returns:
            tuple[Optional[str], Optional[str]]: Collezione degli elementi estratti o elaborati.
        """
        ...

    @abstractmethod
    def format_recipient_display(self, normalized_recipient: str) -> str:
        """Formatta e genera l'output per destinatario visualizzazione (`format_recipient_display`) di `IMessagingProvider`.

        Args:
            normalized_recipient (str): Parametro relativo a normalizzato destinatario (`normalized_recipient`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @abstractmethod
    def sanitize_message(self, message_text: str, strip_link_protocols: bool = True) -> str:
        """Normalizza e trasforma messaggio (`sanitize_message`) di `IMessagingProvider`.

        Args:
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            strip_link_protocols (bool): Parametro relativo a rimozione link protocolli (`strip_link_protocols`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @abstractmethod
    def build_dispatch_uris(self, recipient: str, message_text: str) -> dict[str, str]:
        """Costruisce e restituisce invio URI (`build_dispatch_uris`) di `IMessagingProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.

        Returns:
            dict[str, str]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...

    @abstractmethod
    def dispatch(
        self,
        recipient: str,
        message_text: str,
        prefer_desktop: bool = True,
        auto_send: bool = True,
    ) -> DispatchResult:
        """Esegue l'operazione di invio (`dispatch`) di `IMessagingProvider`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.

        Returns:
            DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
        """
        ...
