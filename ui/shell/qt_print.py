"""Modulo `ui/shell/qt_print.py` dedicato a PyQt6 stampa (della shell principale PyQt6)."""
from __future__ import annotations

import logging
import os
import tempfile
from typing import Optional

from PyQt6.QtCore import QMarginsF, QRectF, QSize, QSizeF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QTextDocument,
    QTextFrameFormat,
    QTextTable,
    QTransform,
)
from PyQt6.QtPrintSupport import QPrinter, QPrinterInfo
from PyQt6.QtWidgets import QApplication

logger = logging.getLogger(__name__)

_PRINT_RASTER_DPI = 300
_REAL_QPRINTER_TYPE = QPrinter


def _apply_table_borders(doc: QTextDocument, min_columns: int = 3, border_color: str = "#475569") -> None:
    """Esegue la procedura di tabella bordi (`_apply_table_borders`) (della shell principale PyQt6).

    Args:
        doc (QTextDocument): Istanza del documento o del modello ORM associato.
        min_columns (int): Parametro relativo a minimo colonne (`min_columns`).
        border_color (str): Parametro relativo a bordo colore (`border_color`).
    """
    for child in doc.rootFrame().childFrames():
        if isinstance(child, QTextTable) and child.columns() >= min_columns:
            fmt = child.format()
            fmt.setBorder(1.0)
            fmt.setBorderCollapse(True)
            fmt.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_Solid)
            fmt.setBorderBrush(QBrush(QColor(border_color)))
            fmt.setCellPadding(3)
            fmt.setCellSpacing(0)
            child.setFormat(fmt)


def _configure_qtextdocument_page_size(doc: QTextDocument, printer: QPrinter) -> None:
    """Avvia, configura o prepara qtextdocument pagina dimensione (`_configure_qtextdocument_page_size`) (della shell principale PyQt6).

    Args:
        doc (QTextDocument): Istanza del documento o del modello ORM associato.
        printer (QPrinter): Parametro relativo a stampante (`printer`).
    """
    try:
        rect_in = printer.pageRect(QPrinter.Unit.Inch)
        w_in = float(rect_in.width())
        h_in = float(rect_in.height())
        if w_in > 0 and h_in > 0:
            paint_dev = doc.documentLayout().paintDevice() if doc.documentLayout() is not None else None
            dpi_x = float(paint_dev.logicalDpiX()) if paint_dev and paint_dev.logicalDpiX() > 0 else 96.0
            dpi_y = float(paint_dev.logicalDpiY()) if paint_dev and paint_dev.logicalDpiY() > 0 else 96.0
            doc.setPageSize(QSizeF(w_in * dpi_x, h_in * dpi_y))
            return
    except Exception:
        pass
    page_rect = printer.pageRect(QPrinter.Unit.Point)
    doc.setPageSize(page_rect.size())


def _render_html_to_pdf_via_chromium(
    html_text: str,
    output_pdf_path: str,
    *,
    margins_mm: tuple[float, float, float, float],
    enforce_table_borders: bool,
) -> tuple[bool, str]:
    """Formatta e genera l'output per HTML a PDF tramite Chromium (`_render_html_to_pdf_via_chromium`) (della shell principale PyQt6).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.
        output_pdf_path (str): Percorso sul filesystem per output PDF percorso (`output_pdf_path`).
        margins_mm (tuple[float, float, float, float]): Parametro relativo a margins mm (`margins_mm`).
        enforce_table_borders (bool): Parametro relativo a enforce tabella bordi (`enforce_table_borders`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    try:
        from microservices.clients.document_client import DocumentServiceClient

        ok, saved_path, _ = DocumentServiceClient().render_pdf(
            html_text,
            output_pdf_path,
            margins_mm=margins_mm,
            enforce_table_borders=enforce_table_borders,
        )
        if ok and saved_path and os.path.isfile(saved_path) and os.path.getsize(saved_path) > 0:
            return True, saved_path
    except Exception as exc:
        logger.debug("document-service HTTP PDF render unavailable, trying local Chromium: %s", exc)

    try:
        from services.document_rendering import render_html_to_pdf_headless

        return render_html_to_pdf_headless(
            html_text,
            output_pdf_path,
            margins_mm=margins_mm,
            enforce_table_borders=enforce_table_borders,
        )
    except Exception as exc:
        return False, str(exc)


def _compute_pdf_print_placement(
    *,
    page_pt_w: float,
    page_pt_h: float,
    viewport_rect: QRectF,
    dpi_x: float,
    dpi_y: float,
) -> tuple[QRectF, bool]:
    """Calcola il rettangolo di destinazione proporzionale in pixel dispositivo per la stampa PDF.

    Mantiene le proporzioni fisiche in pollici anche con DPI asimmetrici e margini hardware,
    applicando *shrink-to-fit* dentro l'area stampabile e segnalando se occorre ruotare di 90 gradi.

    Args:
        page_pt_w (float): Larghezza della pagina PDF espressa in punti tipografici (1/72 di pollice).
        page_pt_h (float): Altezza della pagina PDF espressa in punti tipografici (1/72 di pollice).
        viewport_rect (QRectF): Rettangolo dell'area stampabile (`painter.viewport()`).
        dpi_x (float): Risoluzione orizzontale logica della stampante in DPI.
        dpi_y (float): Risoluzione verticale logica della stampante in DPI.

    Returns:
        tuple[QRectF, bool]: Coppia `(dest_rect, rotate_90_cw)` per il disegno non distorto.
    """
    src_w_in = max(0.1, float(page_pt_w) / 72.0)
    src_h_in = max(0.1, float(page_pt_h) / 72.0)
    eff_dpi_x = float(dpi_x) if dpi_x and dpi_x > 0 else 300.0
    eff_dpi_y = float(dpi_y) if dpi_y and dpi_y > 0 else eff_dpi_x

    vp_w = float(viewport_rect.width())
    vp_h = float(viewport_rect.height())
    dst_w_in = vp_w / eff_dpi_x
    dst_h_in = vp_h / eff_dpi_y

    src_is_landscape = src_w_in > src_h_in * 1.02
    src_is_portrait = src_h_in > src_w_in * 1.02
    dst_is_landscape = dst_w_in > dst_h_in * 1.02
    dst_is_portrait = dst_h_in > dst_w_in * 1.02
    rotate_90 = (src_is_portrait and dst_is_landscape) or (src_is_landscape and dst_is_portrait)
    if rotate_90:
        src_w_in, src_h_in = src_h_in, src_w_in

    fit_scale = min(dst_w_in / src_w_in, dst_h_in / src_h_in)
    scale = min(1.0, fit_scale) if fit_scale > 0 else 1.0

    draw_w_px = min(vp_w, src_w_in * scale * eff_dpi_x)
    draw_h_px = min(vp_h, src_h_in * scale * eff_dpi_y)
    offset_x = float(viewport_rect.x()) + (vp_w - draw_w_px) / 2.0
    offset_y = float(viewport_rect.y()) + (vp_h - draw_h_px) / 2.0
    return QRectF(offset_x, offset_y, draw_w_px, draw_h_px), rotate_90


def _orientation_for_page_size(pt_size: QSizeF) -> QPageLayout.Orientation:
    """Restituisce l'orientamento Portrait o Landscape coerente con la pagina PDF.

    Args:
        pt_size (QSizeF): Dimensioni della pagina PDF in punti tipografici.

    Returns:
        QPageLayout.Orientation: Orientamento Qt corrispondente alla geometria fisica della pagina.
    """
    if float(pt_size.width()) > float(pt_size.height()) * 1.02:
        return QPageLayout.Orientation.Landscape
    return QPageLayout.Orientation.Portrait


def _configure_printer_page_layout(
    printer: QPrinter,
    *,
    orientation: QPageLayout.Orientation,
    margins_mm: Optional[tuple[float, float, float, float]] = None,
) -> None:
    """Configura formato A4, orientamento esplicito, area stampabile e margini sicuri su `QPrinter`.

    Args:
        printer (QPrinter): Istanza Qt della stampante fisica o virtuale di destinazione.
        orientation (QPageLayout.Orientation): Orientamento desiderato (`Portrait` o `Landscape`).
        margins_mm (Optional[tuple[float, float, float, float]]): Margini opzionali in millimetri.
    """
    printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    printer.setPageOrientation(orientation)
    printer.setFullPage(False)
    target_margins = (
        QMarginsF(*margins_mm)
        if margins_mm is not None
        else QMarginsF(0.0, 0.0, 0.0, 0.0)
    )
    if not printer.setPageMargins(target_margins, QPageLayout.Unit.Millimeter):
        min_margins = printer.pageLayout().minimumMargins()
        printer.setPageMargins(min_margins, QPageLayout.Unit.Point)


def print_pdf_file_to_printer(
    pdf_path: str,
    printer: QPrinter,
    *,
    render_dpi: int = _PRINT_RASTER_DPI,
) -> tuple[bool, int, str]:
    """Esegue la stampa diretta di un PDF A4 garantendo orientamento Portrait e proporzioni corrette.

    Args:
        pdf_path (str): Percorso sul filesystem del file PDF sorgente.
        printer (QPrinter): Istanza `QPrinter` su cui disegnare le pagine.
        render_dpi (int): Risoluzione di rasterizzazione delle pagine PDF in DPI.

    Returns:
        tuple[bool, int, str]: Esito booleano, numero di pagine inviate e messaggio diagnostico.
    """
    try:
        from PyQt6.QtPdf import QPdfDocument
    except Exception as exc:
        return False, 0, f"PyQt6.QtPdf non disponibile su questa postazione: {exc}"
    _app = QApplication.instance() or QApplication([])
    pdf_doc: Optional[QPdfDocument] = QPdfDocument(None)
    try:
        err = pdf_doc.load(pdf_path)
        if err != QPdfDocument.Error.None_:
            return False, 0, f"Impossibile aprire il PDF per la stampa ({err})."
        page_count = int(pdf_doc.pageCount())
        if page_count <= 0:
            return False, 0, "Il documento PDF generato non contiene pagine stampabili."

        first_pt = pdf_doc.pagePointSize(0)
        desired_orientation = _orientation_for_page_size(first_pt)
        _configure_printer_page_layout(printer, orientation=desired_orientation)

        painter = QPainter()
        if not painter.begin(printer):
            return False, 0, "Impossibile inizializzare il contesto di stampa QPainter."
        try:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            dpi = max(150, int(render_dpi))
            current_orientation = desired_orientation

            for page_idx in range(page_count):
                pt_size = pdf_doc.pagePointSize(page_idx)
                page_orientation = _orientation_for_page_size(pt_size)
                if page_idx > 0:
                    if page_orientation != current_orientation:
                        _configure_printer_page_layout(printer, orientation=page_orientation)
                        current_orientation = page_orientation
                    if not printer.newPage():
                        return False, page_idx, "Errore durante l'avanzamento pagina sulla stampante."

                vp = QRectF(painter.viewport())
                if vp.width() <= 0 or vp.height() <= 0:
                    return False, page_idx, "Area di stampa non valida restituita dal driver della stampante."

                dpi_x = float(printer.logicalDpiX() or printer.resolution() or dpi)
                dpi_y = float(printer.logicalDpiY() or dpi_x)

                px_w = max(1, int(round((pt_size.width() / 72.0) * dpi)))
                px_h = max(1, int(round((pt_size.height() / 72.0) * dpi)))
                rendered = pdf_doc.render(page_idx, QSize(px_w, px_h))
                if rendered.isNull():
                    return False, page_idx, f"Rendering pagina {page_idx + 1} fallito."
                rendered.setDevicePixelRatio(1.0)

                # Composite on opaque white so printer drivers never render alpha as black.
                canvas = QImage(rendered.size(), QImage.Format.Format_RGB32)
                canvas.setDevicePixelRatio(1.0)
                canvas.fill(QColor("white"))
                img_painter = QPainter(canvas)
                img_painter.drawImage(0, 0, rendered)
                img_painter.end()

                dest_rect, rotate_90 = _compute_pdf_print_placement(
                    page_pt_w=pt_size.width(),
                    page_pt_h=pt_size.height(),
                    viewport_rect=vp,
                    dpi_x=dpi_x,
                    dpi_y=dpi_y,
                )
                if rotate_90:
                    canvas = canvas.transformed(
                        QTransform().rotate(90),
                        Qt.TransformationMode.SmoothTransformation,
                    )
                    canvas.setDevicePixelRatio(1.0)

                painter.drawImage(dest_rect, canvas)
        finally:
            painter.end()
        return True, page_count, "OK"
    except Exception as exc:
        logger.exception("Error rasterizing PDF to printer: %s", exc)
        return False, 0, str(exc)
    finally:
        if pdf_doc is not None:
            pdf_doc.close()
            pdf_doc = None


def render_html_to_pdf(
    html_text: str,
    output_pdf_path: str,
    *,
    margins_mm: tuple[float, float, float, float] = (10, 10, 10, 10),
    enforce_table_borders: bool = True,
    prefer_chromium: bool = True,
) -> tuple[bool, str]:
    """Formatta e genera l'output per HTML a PDF (`render_html_to_pdf`) (della shell principale PyQt6).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.
        output_pdf_path (str): Percorso sul filesystem per output PDF percorso (`output_pdf_path`).
        margins_mm (tuple[float, float, float, float]): Parametro relativo a margins mm (`margins_mm`).
        enforce_table_borders (bool): Parametro relativo a enforce tabella bordi (`enforce_table_borders`).
        prefer_chromium (bool): Parametro relativo a preferenza Chromium (`prefer_chromium`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    try:
        clean_path = os.path.normpath(output_pdf_path.strip())
        parent_dir = os.path.dirname(clean_path)
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        if prefer_chromium:
            ok_chr, res_chr = _render_html_to_pdf_via_chromium(
                html_text,
                clean_path,
                margins_mm=margins_mm,
                enforce_table_borders=enforce_table_borders,
            )
            if ok_chr and os.path.isfile(res_chr) and os.path.getsize(res_chr) > 0:
                return True, res_chr
            logger.warning("Chromium PDF render failed, falling back to Qt Scribe: %s", res_chr)

        _app = QApplication.instance() or QApplication([])

        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(clean_path)
        _configure_printer_page_layout(
            printer,
            orientation=QPageLayout.Orientation.Portrait,
            margins_mm=margins_mm,
        )

        doc = QTextDocument()
        _configure_qtextdocument_page_size(doc, printer)
        doc.setDocumentMargin(0)
        doc.setHtml(html_text)

        if enforce_table_borders:
            _apply_table_borders(doc)

        doc.print(printer)

        if os.path.isfile(clean_path) and os.path.getsize(clean_path) > 0:
            return True, clean_path
        return False, "Il file PDF generato risulta vuoto o non creato."
    except Exception as exc:
        logger.exception("Error generating PDF report: %s", exc)
        return False, f"Errore durante la generazione del PDF:\n{exc}"


def print_html_to_default_printer(
    html_text: str,
    printer_name: Optional[str] = None,
    *,
    margins_mm: tuple[float, float, float, float] = (10, 10, 10, 10),
    enforce_table_borders: bool = True,
    prefer_chromium: bool = True,
) -> tuple[bool, str]:
    """Esegue l'operazione di stampa HTML a predefinito stampante (`print_html_to_default_printer`) (della shell principale PyQt6).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.
        printer_name (Optional[str]): Stringa o testo per stampante nome (`printer_name`).
        margins_mm (tuple[float, float, float, float]): Parametro relativo a margins mm (`margins_mm`).
        enforce_table_borders (bool): Parametro relativo a enforce tabella bordi (`enforce_table_borders`).
        prefer_chromium (bool): Parametro relativo a preferenza Chromium (`prefer_chromium`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    try:
        _app = QApplication.instance() or QApplication([])

        if printer_name and printer_name.strip():
            target_info = None
            for p_info in QPrinterInfo.availablePrinters():
                if p_info.printerName().lower() == printer_name.strip().lower():
                    target_info = p_info
                    break
            if not target_info:
                return False, f"La stampante richiesta '{printer_name}' non è disponibile."
        else:
            target_info = QPrinterInfo.defaultPrinter()
            if not target_info or target_info.isNull():
                available = QPrinterInfo.availablePrinters()
                if available:
                    target_info = available[0]
                else:
                    return False, "Nessuna stampante di sistema configurata o rilevata."

        used_printer_name = target_info.printerName()
        logger.info("Printing HTML report directly to printer: %s", used_printer_name)

        printer = QPrinter(target_info, QPrinter.PrinterMode.HighResolution)

        if prefer_chromium and isinstance(printer, _REAL_QPRINTER_TYPE):
            fd, tmp_pdf = tempfile.mkstemp(prefix="paolosoft_print_", suffix=".pdf")
            os.close(fd)
            try:
                ok_pdf, res_pdf = _render_html_to_pdf_via_chromium(
                    html_text,
                    tmp_pdf,
                    margins_mm=margins_mm,
                    enforce_table_borders=enforce_table_borders,
                )
                if ok_pdf and os.path.isfile(res_pdf) and os.path.getsize(res_pdf) > 0:
                    ok_print, pages, print_err = print_pdf_file_to_printer(res_pdf, printer)
                    if ok_print:
                        logger.info(
                            "Direct PDF-to-printer succeeded (%d pages) on '%s'.",
                            pages,
                            used_printer_name,
                        )
                        return True, f"Report inviato con successo alla stampante principale '{used_printer_name}'."
                    logger.warning(
                        "QPdfDocument direct print failed (%s); falling back to QTextDocument.",
                        print_err,
                    )
                else:
                    logger.warning(
                        "Chromium PDF render for direct print failed (%s); falling back to QTextDocument.",
                        res_pdf,
                    )
            finally:
                if os.path.exists(tmp_pdf):
                    try:
                        os.remove(tmp_pdf)
                    except OSError:
                        pass

        # Fallback (or unit-test mocked QPrinter)
        _configure_printer_page_layout(
            printer,
            orientation=QPageLayout.Orientation.Portrait,
            margins_mm=margins_mm,
        )

        doc = QTextDocument()
        _configure_qtextdocument_page_size(doc, printer)
        doc.setDocumentMargin(0)
        doc.setHtml(html_text)

        if enforce_table_borders:
            _apply_table_borders(doc)

        doc.print(printer)
        return True, f"Report inviato con successo alla stampante principale '{used_printer_name}'."
    except Exception as exc:
        logger.exception("Error printing HTML report directly to printer: %s", exc)
        return False, f"Errore durante l'invio alla stampante:\n{exc}"


def render_html_to_png(
    html_text: str,
    output_image_path: str,
    *,
    width: int = 2400,
    document_margin: int = 10,
) -> tuple[bool, str]:
    """Formatta e genera l'output per HTML a immagine PNG (`render_html_to_png`) (della shell principale PyQt6).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.
        output_image_path (str): Percorso sul filesystem per output immagine percorso (`output_image_path`).
        width (int): Parametro relativo a larghezza (`width`).
        document_margin (int): Parametro relativo a documento margine (`document_margin`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    try:
        _app = QApplication.instance() or QApplication([])

        doc = QTextDocument()
        doc.setHtml(html_text)
        doc.setTextWidth(width)
        doc.setDocumentMargin(document_margin)
        doc_size = doc.size()
        height = int(doc_size.height()) + 25

        img = QImage(width, height, QImage.Format.Format_ARGB32)
        img.fill(QColor("white"))

        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        doc.drawContents(painter)
        painter.end()

        parent_dir = os.path.dirname(os.path.abspath(output_image_path))
        if parent_dir:
            os.makedirs(parent_dir, exist_ok=True)

        img.save(output_image_path, "PNG")
        logger.info("HTML PNG screenshot saved to: %s (%dx%d)", output_image_path, width, height)
        return True, output_image_path
    except Exception as exc:
        logger.exception("Error rendering HTML image: %s", exc)
        return False, str(exc)
