"""Modulo `features/quotes/domain/interfaces.py` dedicato a interfacce (del modulo Preventivi e Conferme)."""
from typing import Optional, Protocol
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind


class DocumentRepository(Protocol):
    """Protocollo strutturale `DocumentRepository` che definisce il contratto per documento repository (del modulo Preventivi e Conferme).
    """
    def save(self, document: Document) -> None:
        """Esegue l'operazione di salvataggio (`save`) di `DocumentRepository`.

        Args:
            document (Document): Entità di dominio `Document` (Preventivo o Conferma).
        """
        ...
    def get_by_id(self, document_id: int) -> Optional[Document]:
        """Recupera e restituisce per ID (`get_by_id`) di `DocumentRepository`.

        Args:
            document_id (int): Identificativo numerico univoco (PK) del documento nel database.

        Returns:
            Optional[Document]: Istanza di `Optional[Document]` risultante dall'esecuzione.
        """
        ...
    def peek_next_progressive(self, kind: DocumentKind) -> int:
        """Esegue l'operazione di lettura anticipata senza incremento successivo numero progressivo (`peek_next_progressive`) di `DocumentRepository`.

        Args:
            kind (DocumentKind): Parametro relativo a tipologia (`kind`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        ...
    def generate_next_progressive(self, kind: DocumentKind) -> int:
        """Costruisce e restituisce successivo numero progressivo (`generate_next_progressive`) di `DocumentRepository`.

        Args:
            kind (DocumentKind): Parametro relativo a tipologia (`kind`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        ...
    def update_dispatch_metadata(
        self,
        document_id: int,
        channel: str,
        recipient_contact: Optional[str] = None,
    ) -> Optional[int]:
        """Aggiorna e sincronizza invio metadati (`update_dispatch_metadata`) di `DocumentRepository`.

        Args:
            document_id (int): Identificativo numerico univoco (PK) del documento nel database.
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
            recipient_contact (Optional[str]): Parametro relativo a destinatario contatto (`recipient_contact`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        ...
    def delete_with_orphans(self, document_id: int) -> bool:
        """Rimuove o azzera con orfani (`delete_with_orphans`) di `DocumentRepository`.

        Args:
            document_id (int): Identificativo numerico univoco (PK) del documento nel database.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        ...


class ConfigurationRepository(Protocol):
    """Protocollo strutturale `ConfigurationRepository` che definisce il contratto per configurazione repository (del modulo Preventivi e Conferme).
    """
    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Recupera e restituisce impostazione (`get_setting`) di `ConfigurationRepository`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            default (Optional[str]): Valore predefinito da restituire qualora la chiave o il dato non sia presente.

        Returns:
            Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...


class DocumentRenderer(Protocol):
    """Protocollo strutturale `DocumentRenderer` che definisce il contratto per documento motore di rendering (del modulo Preventivi e Conferme).
    """
    def render_html(self, document: Document, template_path: str) -> str:
        """Formatta e genera l'output per HTML (`render_html`) di `DocumentRenderer`.

        Args:
            document (Document): Entità di dominio `Document` (Preventivo o Conferma).
            template_path (str): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...
    def render_docx(self, document: Document, template_path: str, output_path: str) -> None:
        """Formatta e genera l'output per documento Word DOCX (`render_docx`) di `DocumentRenderer`.

        Args:
            document (Document): Entità di dominio `Document` (Preventivo o Conferma).
            template_path (str): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.
            output_path (str): Percorso di destinazione in cui salvare il file generato.
        """
        ...
    def render_whatsapp(self, document: Document, template_path: Optional[str] = None) -> str:
        """Formatta e genera l'output per whatsapp (`render_whatsapp`) di `DocumentRenderer`.

        Args:
            document (Document): Entità di dominio `Document` (Preventivo o Conferma).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...
