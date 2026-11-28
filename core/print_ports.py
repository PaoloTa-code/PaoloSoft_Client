"""Modulo `core/print_ports.py` dedicato a stampa porte applicative (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations
from core.exceptions import PrintPortNotRegisteredError

import threading
from typing import Callable, Optional

PdfRendererFn = Callable[[str, str], tuple[bool, str]]
PrinterRendererFn = Callable[[str, Optional[str]], tuple[bool, str]]
ImageRendererFn = Callable[[str, str], tuple[bool, str]]


class PrintPortRegistry:
    """Classe `PrintPortRegistry` che rappresenta e gestisce stampa porta registro (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        _pdf_renderers (dict[str, PdfRendererFn]): Parametro relativo a PDF renderers (`_pdf_renderers`).
        _printer_renderers (dict[str, PrinterRendererFn]): Parametro relativo a stampante renderers (`_printer_renderers`).
        _image_renderers (dict[str, ImageRendererFn]): Parametro relativo a immagine renderers (`_image_renderers`).
    """

    _lock = threading.RLock()
    _pdf_renderers: dict[str, PdfRendererFn] = {}
    _printer_renderers: dict[str, PrinterRendererFn] = {}
    _image_renderers: dict[str, ImageRendererFn] = {}

    @classmethod
    def register(
        cls,
        channel: str = "default",
        *,
        pdf_renderer: Optional[PdfRendererFn] = None,
        printer_renderer: Optional[PrinterRendererFn] = None,
        image_renderer: Optional[ImageRendererFn] = None,
    ) -> None:
        """Esegue l'operazione di registrazione (`register`) di `PrintPortRegistry`.

        Args:
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
            pdf_renderer (Optional[PdfRendererFn]): Parametro relativo a PDF motore di rendering (`pdf_renderer`).
            printer_renderer (Optional[PrinterRendererFn]): Parametro relativo a stampante motore di rendering (`printer_renderer`).
            image_renderer (Optional[ImageRendererFn]): Parametro relativo a immagine motore di rendering (`image_renderer`).
        """
        key = (channel or "default").strip().lower()
        with cls._lock:
            if pdf_renderer is not None:
                cls._pdf_renderers[key] = pdf_renderer
            if printer_renderer is not None:
                cls._printer_renderers[key] = printer_renderer
            if image_renderer is not None:
                cls._image_renderers[key] = image_renderer

    @classmethod
    def resolve_pdf(
        cls,
        explicit: Optional[PdfRendererFn] = None,
        channel: str = "default",
    ) -> PdfRendererFn:
        """Individua e risolve PDF (`resolve_pdf`) di `PrintPortRegistry`.

        Args:
            explicit (Optional[PdfRendererFn]): Parametro relativo a esplicito (`explicit`).
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).

        Returns:
            PdfRendererFn: Istanza di `PdfRendererFn` risultante dall'esecuzione.

        Raises:
            PrintPortNotRegisteredError: Se si verifica una condizione di errore gestita da `PrintPortNotRegisteredError`.
        """
        if explicit is not None:
            return explicit
        key = (channel or "default").strip().lower()
        with cls._lock:
            fn = cls._pdf_renderers.get(key) or cls._pdf_renderers.get("default")
        if fn is None:
            raise PrintPortNotRegisteredError("No PDF renderer registered. Register via PrintPortRegistry.register().")
        return fn

    @classmethod
    def resolve_printer(
        cls,
        explicit: Optional[PrinterRendererFn] = None,
        channel: str = "default",
    ) -> PrinterRendererFn:
        """Individua e risolve stampante (`resolve_printer`) di `PrintPortRegistry`.

        Args:
            explicit (Optional[PrinterRendererFn]): Parametro relativo a esplicito (`explicit`).
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).

        Returns:
            PrinterRendererFn: Valore numerico o monetario calcolato.

        Raises:
            PrintPortNotRegisteredError: Se si verifica una condizione di errore gestita da `PrintPortNotRegisteredError`.
        """
        if explicit is not None:
            return explicit
        key = (channel or "default").strip().lower()
        with cls._lock:
            fn = cls._printer_renderers.get(key) or cls._printer_renderers.get("default")
        if fn is None:
            raise PrintPortNotRegisteredError("No printer renderer registered. Register via PrintPortRegistry.register().")
        return fn

    @classmethod
    def resolve_image(
        cls,
        explicit: Optional[ImageRendererFn] = None,
        channel: str = "default",
    ) -> Optional[ImageRendererFn]:
        """Individua e risolve immagine (`resolve_image`) di `PrintPortRegistry`.

        Args:
            explicit (Optional[ImageRendererFn]): Parametro relativo a esplicito (`explicit`).
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).

        Returns:
            Optional[ImageRendererFn]: Istanza di `Optional[ImageRendererFn]` risultante dall'esecuzione.
        """
        if explicit is not None:
            return explicit
        key = (channel or "default").strip().lower()
        with cls._lock:
            return cls._image_renderers.get(key) or cls._image_renderers.get("default")
