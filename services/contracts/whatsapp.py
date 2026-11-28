"""Modulo `services/contracts/whatsapp.py` dedicato a whatsapp (dell'applicazione PaoloSoft)."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class WhatsAppTransport(Protocol):
    """Protocollo strutturale `WhatsAppTransport` che definisce il contratto per whats applicazione trasporto (dell'applicazione PaoloSoft).
    """

    def send_text(
        self,
        phone_digits: str,
        message_text: str,
        *,
        prefer_desktop: bool = True,
        auto_send: bool = True,
        wait_for_completion: bool = False,
    ) -> tuple[bool, str, str, str]:
        """Invia o notifica testo (`send_text`) di `WhatsAppTransport`.

        Args:
            phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            tuple[bool, str, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...

    def send_file(
        self,
        phone_digits: str,
        file_path: str,
        caption_text: str = "",
        *,
        prefer_desktop: bool = True,
        auto_send: bool = True,
        wait_for_completion: bool = False,
    ) -> tuple[bool, str, str, str]:
        """Invia o notifica file (`send_file`) di `WhatsAppTransport`.

        Args:
            phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
            file_path (str): Percorso locale del file sul filesystem.
            caption_text (str): Didascalia testuale da associare al file allegato.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            tuple[bool, str, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...
