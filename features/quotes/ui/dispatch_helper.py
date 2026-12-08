"""Modulo `features/quotes/ui/dispatch_helper.py` dedicato a invio supporto (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import html
import re
from typing import Any, Callable, Optional

from PyQt6.QtWidgets import QMessageBox, QWidget

from api_sdk.client import get_shared_api_client


def html_to_plain_clipboard_text(html_text: str) -> str:
    """Esegue l'operazione di HTML a testo semplice Appunti di sistema testo (`html_to_plain_clipboard_text`) (del modulo Preventivi e Conferme).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not html_text:
        return ""
    pt = html_text
    pt = re.sub(r"(?i)<h[1-6][^>]*>", "\n\n", pt)
    pt = re.sub(r"(?i)</h[1-6]>", "\n", pt)
    pt = re.sub(r"(?i)<p[^>]*>", "\n", pt)
    pt = re.sub(r"(?i)</p>", "\n", pt)
    pt = re.sub(r"(?i)<br\s*/?>", "\n", pt)
    pt = re.sub(r"(?i)<li[^>]*>", "\n• ", pt)
    pt = re.sub(r"(?i)</li>", "", pt)
    pt = re.sub(r"(?i)<div[^>]*>", "\n", pt)
    pt = re.sub(r"(?i)</div>", "", pt)
    pt = re.sub(r"<[^>]+>", "", pt)
    pt = html.unescape(pt)
    pt = re.sub(r"[ \t]+", " ", pt)
    pt = re.sub(r"\n[ \t]+", "\n", pt)
    pt = re.sub(r"\n{3,}", "\n\n", pt)
    return pt.strip()


def record_document_dispatch_safely(
    parent: QWidget,
    session_factory: Optional[Callable[[], Any]],
    doc_id: Optional[int],
    *,
    channel: str,
    updated_email: Optional[str] = None,
    updated_phone: Optional[str] = None,
    on_success: Optional[Callable[[], None]] = None,
    error_title: str = "Warning",
    error_prefix: str = "Could not record dispatch: ",
) -> bool:
    """Registra sul Server l'avvenuto invio del documento gestendo eventuali errori UI (`record_document_dispatch_safely`).

    Args:
        parent (QWidget): Widget genitore PyQt6 per eventuali avvisi.
        session_factory (Optional[Callable[[], Any]]): Parametro ignorato nel Thin Client HTTP.
        doc_id (Optional[int]): Identificativo univoco del documento inviato.
        channel (str): Canale di invio utilizzato (es. `'email'`, `'whatsapp'`).
        updated_email (Optional[str]): Eventuale indirizzo email aggiornato dell'ospite.
        updated_phone (Optional[str]): Eventuale recapito telefonico aggiornato dell'ospite.
        on_success (Optional[Callable[[], None]]): Callback eseguito in caso di successo.
        error_title (str): Titolo del dialogo di avviso in caso di errore.
        error_prefix (str): Prefisso testuale per il messaggio di errore.

    Returns:
        bool: `True` se la registrazione è andata a buon fine, `False` altrimenti.
    """
    _ = session_factory
    if not doc_id:
        return True
    try:
        contact = updated_email or updated_phone
        get_shared_api_client().core.patch_quote_status(
            int(doc_id),
            dispatch_channel=channel,
            recipient_contact=contact,
        )
        if on_success is not None:
            on_success()
        return True
    except Exception as exc:
        QMessageBox.warning(parent, error_title, f"{error_prefix}{exc}")
        return False
