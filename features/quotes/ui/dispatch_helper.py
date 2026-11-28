"""Modulo `features/quotes/ui/dispatch_helper.py` dedicato a invio supporto (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import html
import re
from typing import Any, Callable, Optional

from PyQt6.QtWidgets import QMessageBox, QWidget

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client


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
    session_factory: Callable[[], Any],
    doc_id: Optional[int],
    *,
    channel: str,
    updated_email: Optional[str] = None,
    updated_phone: Optional[str] = None,
    on_success: Optional[Callable[[], None]] = None,
    error_title: str = "Warning",
    error_prefix: str = "Could not record dispatch: ",
) -> bool:
    """Salva in modo persistente documento invio in sicurezza (`record_document_dispatch_safely`) (del modulo Preventivi e Conferme).

    Args:
        parent (QWidget): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        session_factory (Callable[[], Any]): Funzione callable o callback per sessione factory (`session_factory`).
        doc_id (Optional[int]): Identificativo univoco relativo a documento (`doc_id`).
        channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
        updated_email (Optional[str]): Parametro relativo a aggiornato email (`updated_email`).
        updated_phone (Optional[str]): Parametro relativo a aggiornato telefono (`updated_phone`).
        on_success (Optional[Callable[[], None]]): Parametro relativo a su success (`on_success`).
        error_title (str): Stringa o testo per errore titolo (`error_title`).
        error_prefix (str): Parametro relativo a errore prefisso (`error_prefix`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if session_factory is None or is_http_thin_client():
        if not doc_id:
            return True
        sdk = PaoloSoftApiClient.from_active_config()
        try:
            contact = updated_email or updated_phone
            sdk.core.patch_quote_status(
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
        finally:
            sdk.close()

    from features.quotes.persistence.repository import (
        SQLAlchemyConfigurationRepository,
        SQLAlchemyDocumentRepository,
    )
    from features.quotes.service import DocumentApplicationService

    write_session = session_factory()
    try:
        repo = SQLAlchemyDocumentRepository(write_session)
        config = SQLAlchemyConfigurationRepository(write_session)
        app_service = DocumentApplicationService(repo, config)
        app_service.record_document_dispatch(
            doc_id,
            channel=channel,
            updated_email=updated_email,
            updated_phone=updated_phone,
        )
        write_session.commit()
        if on_success is not None:
            on_success()
        return True
    except Exception as exc:
        write_session.rollback()
        QMessageBox.warning(parent, error_title, f"{error_prefix}{exc}")
        return False
    finally:
        write_session.close()
