"""Modulo `features/quotes/rendering/__init__.py` dedicato a inizializzazione (del modulo Preventivi e Conferme)."""

from features.quotes.rendering.context_builder import DocumentContextBuilder
from features.quotes.rendering.whatsapp_html_converter import (
    decorate_whatsapp_line_with_icon,
    html_to_whatsapp_text,
)

# Il rendering server-side (Jinja2/DocxTpl) risiede esclusivamente su PaoloSoft_Server.
BaseRenderStrategy = None  # type: ignore[assignment]
HtmlDocumentRenderer = None  # type: ignore[assignment]
DocxDocumentRenderer = None  # type: ignore[assignment]
WhatsAppDocumentRenderer = None  # type: ignore[assignment]
DocumentRenderingService = None  # type: ignore[assignment]

__all__ = [
    "BaseRenderStrategy",
    "DocumentContextBuilder",
    "HtmlDocumentRenderer",
    "DocxDocumentRenderer",
    "WhatsAppDocumentRenderer",
    "DocumentRenderingService",
    "decorate_whatsapp_line_with_icon",
    "html_to_whatsapp_text",
]


