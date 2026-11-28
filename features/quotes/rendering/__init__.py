"""Modulo `features/quotes/rendering/__init__.py` dedicato a inizializzazione (del modulo Preventivi e Conferme)."""
import importlib.util

from features.quotes.rendering.context_builder import DocumentContextBuilder
from features.quotes.rendering.whatsapp_html_converter import (
    decorate_whatsapp_line_with_icon,
    html_to_whatsapp_text,
)

def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza la disponibilità di librerie/moduli di rendering server (`_has_module_spec`).

    Args:
        module_name (str): Nome completo del modulo da verificare.

    Returns:
        bool: `True` se disponibile nel runtime corrente.
    """
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


if (
    _has_module_spec("jinja2")
    and _has_module_spec("docxtpl")
    and _has_module_spec("features.quotes.rendering.strategies")
    and _has_module_spec("features.quotes.rendering.service")
):
    from features.quotes.rendering.strategies import (
        BaseRenderStrategy,
        HtmlDocumentRenderer,
        DocxDocumentRenderer,
        WhatsAppDocumentRenderer,
    )
    from features.quotes.rendering.service import DocumentRenderingService
else:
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


