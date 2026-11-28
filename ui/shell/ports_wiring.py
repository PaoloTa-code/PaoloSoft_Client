"""Modulo `ui/shell/ports_wiring.py` dedicato a porte applicative collegamento dipendenze (della shell principale PyQt6)."""
from __future__ import annotations

from core.print_ports import PrintPortRegistry


def register_qt_print_port_adapters() -> None:
    """Avvia, configura o prepara PyQt6 stampa porta adattatori (`register_qt_print_port_adapters`) (della shell principale PyQt6).
    """
    from features.breakfast.excel_manager import register_qt_image_handler
    from features.breakfast.pdf_export import register_qt_print_handlers
    from features.housekeeping.pdf_export import (
        register_qt_print_handlers as register_housekeeping_qt_print_handlers,
    )
    import ui.shell.qt_print as qt_print

    def _render_wide_png(html_text: str, out_path: str) -> tuple[bool, str]:
        """Formatta e genera l'output per ad alta risoluzione immagine PNG (`_render_wide_png`) (della shell principale PyQt6).

        Args:
            html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.
            out_path (str): Percorso sul filesystem per output percorso (`out_path`).

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return qt_print.render_html_to_png(html_text, out_path, width=2400)

    PrintPortRegistry.register(
        "default",
        pdf_renderer=qt_print.render_html_to_pdf,
        printer_renderer=qt_print.print_html_to_default_printer,
        image_renderer=_render_wide_png,
    )
    register_qt_print_handlers(
        pdf_renderer=qt_print.render_html_to_pdf,
        printer_renderer=qt_print.print_html_to_default_printer,
    )
    register_housekeeping_qt_print_handlers(
        pdf_renderer=qt_print.render_html_to_pdf,
        printer_renderer=qt_print.print_html_to_default_printer,
    )
    register_qt_image_handler(image_renderer=_render_wide_png)
