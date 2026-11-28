"""Modulo `ui/whatsapp_dialog.py` dedicato a whatsapp finestra di dialogo (dell'interfaccia grafica PyQt6)."""
from ui.messaging_dialog import InstantMessagingSendDialog
from services.whatsapp import WhatsAppProvider


class WhatsAppSendDialog(InstantMessagingSendDialog):
    """Finestra di dialogo modale PyQt6 `WhatsAppSendDialog` per la gestione di whats applicazione invio finestra di dialogo (dell'interfaccia grafica PyQt6).
    """

    def __init__(
        self,
        raw_phone: str,
        message_text: str,
        default_prefix: str = "39",
        doc_reference: str = "",
        parent=None,
    ) -> None:
        """Inizializza una nuova istanza di `WhatsAppSendDialog` configurando lo stato interno e le dipendenze.

        Args:
            raw_phone (str): Parametro relativo a grezzo telefono (`raw_phone`).
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
            doc_reference (str): Parametro relativo a documento riferimento (`doc_reference`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(
            provider=WhatsAppProvider(),
            raw_recipient=raw_phone,
            message_text=message_text,
            default_prefix=default_prefix,
            doc_reference=doc_reference,
            parent=parent,
        )
