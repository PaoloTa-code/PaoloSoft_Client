"""Modulo `features/breakfast/pdf_export.py` dedicato a PDF esportazione (del modulo Report Colazioni)."""
from __future__ import annotations

import html
import logging
from datetime import date, datetime, timedelta
from typing import Optional, Sequence

from core.formatting import MONTH_NAMES_IT, WEEKDAY_NAMES_IT, WEEKDAY_SHORT_IT_TITLE
from core.print_ports import PdfRendererFn, PrintPortRegistry, PrinterRendererFn
from core.property_profile import get_property_profile
from features.breakfast.domain import (
    BreakfastDayReport,
    BreakfastForecastDay,
    BreakfastReportDiff,
    BreakfastRoomItem,
    compute_breakfast_pax_breakdown,
    normalize_breakfast_room_key,
)

logger = logging.getLogger(__name__)


def register_qt_print_handlers(
    pdf_renderer: Optional[PdfRendererFn] = None,
    printer_renderer: Optional[PrinterRendererFn] = None,
) -> None:
    """Avvia, configura o prepara PyQt6 stampa gestori (`register_qt_print_handlers`) (del modulo Report Colazioni).

    Args:
        pdf_renderer (Optional[PdfRendererFn]): Parametro relativo a PDF motore di rendering (`pdf_renderer`).
        printer_renderer (Optional[PrinterRendererFn]): Parametro relativo a stampante motore di rendering (`printer_renderer`).
    """
    PrintPortRegistry.register(
        "breakfast",
        pdf_renderer=pdf_renderer,
        printer_renderer=printer_renderer,
    )


def _resolve_pdf_renderer(explicit: Optional[PdfRendererFn]) -> PdfRendererFn:
    """Individua e risolve PDF motore di rendering (`_resolve_pdf_renderer`) (del modulo Report Colazioni).

    Args:
        explicit (Optional[PdfRendererFn]): Parametro relativo a esplicito (`explicit`).

    Returns:
        PdfRendererFn: Istanza di `PdfRendererFn` risultante dall'esecuzione.
    """
    return PrintPortRegistry.resolve_pdf(explicit, channel="breakfast")


def _resolve_printer_renderer(explicit: Optional[PrinterRendererFn]) -> PrinterRendererFn:
    """Individua e risolve stampante motore di rendering (`_resolve_printer_renderer`) (del modulo Report Colazioni).

    Args:
        explicit (Optional[PrinterRendererFn]): Parametro relativo a esplicito (`explicit`).

    Returns:
        PrinterRendererFn: Valore numerico o monetario calcolato.
    """
    return PrintPortRegistry.resolve_printer(explicit, channel="breakfast")


_COL_WIDTHS = (
    ("Alloggio", "9%", "center"),
    ("Prenotante", "16%", "left"),
    ("Ospite", "19%", "left"),
    ("Trattamento", "13%", "left"),
    ("Pax", "7%", "center"),
    ("Colazione", "11%", "center"),
    ("Pranzo", "8%", "center"),
    ("Cena", "6%", "center"),
    ("Checkout", "11%", "center"),
)


def _css_string_escape(text: str) -> str:
    """Esegue l'operazione di css stringa escaping (`_css_string_escape`) (del modulo Report Colazioni).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\r", " ")
        .replace("\n", " ")
    )


def _render_room_row_html(
    rm: BreakfastRoomItem,
    idx: int,
    *,
    diff_status: Optional[str] = None,
    diff_note: str = "",
) -> str:
    """Formatta e genera l'output per camera riga HTML (`_render_room_row_html`) (del modulo Report Colazioni).

    Args:
        rm (BreakfastRoomItem): Parametro relativo a rm (`rm`).
        idx (int): Parametro relativo a idx (`idx`).
        diff_status (Optional[str]): Parametro relativo a differenze stato (`diff_status`).
        diff_note (str): Stringa o testo per differenze nota (`diff_note`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    r_num = html.escape(str(rm.room_number or ""))
    booker = html.escape(str(rm.booker_name or "")).replace("\n", "<br/>")
    guests = html.escape(str(rm.guest_names or "")).replace("\n", "<br/>")
    board = html.escape(str(rm.board_name or "Camera e Colazione"))
    pax = html.escape(rm.pax_display_str())
    normal_pax = rm.adults_normal + rm.children_normal + rm.free_count
    col_parts: list[str] = []
    if normal_pax > 0:
        col_parts.append(html.escape(f"SI ({normal_pax})"))
    if rm.box_count > 0:
        col_parts.append(html.escape(f"BOX ({rm.box_count})"))
    if rm.has_active_room_service:
        col_parts.append('<span class="badge-rs">R.S.</span>')
    colazione = " ".join(col_parts)
    checkout = rm.check_out_date.strftime("%d/%m/%Y") if rm.check_out_date else ""

    if diff_status == "added":
        row_cls = "row-added"
        bg_color = "#dcfce7"
        r_num = f'{r_num}<br/><span class="badge-new">NUOVA</span>'
    elif diff_status == "modified":
        row_cls = "row-modified"
        bg_color = "#fef3c7"
        r_num = f'{r_num}<br/><span class="badge-mod">MOD.</span>'
        if diff_note:
            colazione = f'{colazione}<br/><span class="diff-hint">{html.escape(diff_note)}</span>'
    else:
        row_cls = "row-alt" if (idx % 2 == 1) else "row-even"
        bg_color = "#eef2f6" if (idx % 2 == 1) else "#ffffff"

    board_color = "#64748b" if not rm.has_breakfast_included else "#0f172a"

    return f"""
            <tr class="{row_cls}" bgcolor="{bg_color}">
                <td width="9%" align="center" class="col-room">{r_num}</td>
                <td width="16%" align="left" class="col-booker">{booker}</td>
                <td width="19%" align="left" class="col-guests">{guests}</td>
                <td width="13%" align="left" class="col-board" style="color: {board_color};">{board}</td>
                <td width="7%" align="center" class="col-pax">{pax}</td>
                <td width="11%" align="center" class="col-breakfast">{colazione}</td>
                <td width="8%" align="center" class="col-meal"></td>
                <td width="6%" align="center" class="col-meal"></td>
                <td width="11%" align="center" class="col-checkout">{checkout}</td>
            </tr>"""


def _render_diff_banner_html(diff: Optional[BreakfastReportDiff]) -> str:
    """Formatta e genera l'output per differenze banner HTML (`_render_diff_banner_html`) (del modulo Report Colazioni).

    Args:
        diff (Optional[BreakfastReportDiff]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if diff is None or not diff.has_changes:
        return ""
    lines: list[str] = []
    if diff.added_rooms:
        add_txt = html.escape(diff.format_added_rooms_inline())
        lines.append(f'<div><strong style="color: #166534;">+ Aggiunte ({len(diff.added_rooms)}):</strong> {add_txt}</div>')
    if diff.modified_rooms:
        mod_txt = html.escape(diff.format_modified_rooms_inline())
        lines.append(f'<div><strong style="color: #92400e;">~ Modificate ({len(diff.modified_rooms)}):</strong> {mod_txt}</div>')
    if diff.removed_rooms:
        rem_txt = html.escape(diff.format_removed_rooms_inline())
        lines.append(f'<div><strong style="color: #991b1b;">- Rimosse / Escluse ({len(diff.removed_rooms)}):</strong> {rem_txt}</div>')
    base_lbl = html.escape(diff.format_baseline_time())
    totals_line = (
        f"Totale: {diff.previous_rooms_count} cam. ({diff.previous_total_pax} pax) "
        f"&rarr; <strong>{diff.current_rooms_count} cam. ({diff.current_total_pax} pax)</strong> "
        f"[{diff.delta_rooms:+d} cam. / {diff.delta_pax:+d} pax]"
    )
    return f"""
<table class="diff-banner" width="100%" cellpadding="5" cellspacing="0" border="1" bordercolor="#16a34a" bgcolor="#f0fdf4">
    <tr>
        <td align="left" class="diff-cell">
            <span class="diff-title">Aggiornamento rispetto all'invio del {base_lbl}</span>
            &nbsp;&mdash;&nbsp; {totals_line}
            {"".join(lines)}
        </td>
    </tr>
</table>"""


def _render_excluded_note_html(report: BreakfastDayReport) -> str:
    """Formatta e genera l'output per esclusi nota HTML (`_render_excluded_note_html`) (del modulo Report Colazioni).

    Args:
        report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    excl = report.format_excluded_rooms_note().strip()
    if not excl:
        return ""
    escaped = html.escape(excl).replace("\n", "<br/>")
    return f"""
<div class="excluded-note">
    {escaped}
</div>"""


def _render_table_section_html(rows_html: list[str]) -> str:
    """Formatta e genera l'output per tabella sezione documento HTML (`_render_table_section_html`) (del modulo Report Colazioni).

    Args:
        rows_html (list[str]): Stringa o testo per righe HTML (`rows_html`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    colgroup = "\n".join(
        f'        <col style="width: {width};" />'
        for _label, width, _align in _COL_WIDTHS
    )
    th_cells = "\n".join(
        f'            <th width="{width}" align="{align}" '
        f'style="width: {width}; text-align: {align}; background-color: #1e293b; color: #ffffff;">{label}</th>'
        for label, width, align in _COL_WIDTHS
    )
    return f"""
<table class="data-table" border="1" cellpadding="4" cellspacing="0" bordercolor="#475569" width="100%">
    <colgroup>
{colgroup}
    </colgroup>
    <thead>
        <tr bgcolor="#1e293b">
{th_cells}
        </tr>
    </thead>
    <tbody>
        {"".join(rows_html)}
    </tbody>
</table>"""


def _compute_summary_box_totals(rooms: Sequence[BreakfastRoomItem]) -> tuple[int, int, int, int, int, int]:
    """Calcola riepilogo Breakfast Box totali (`_compute_summary_box_totals`) (del modulo Report Colazioni).

    Args:
        rooms (Sequence[BreakfastRoomItem]): Parametro relativo a camere (`rooms`).

    Returns:
        tuple[int, int, int, int, int, int]: Collezione degli elementi estratti o elaborati.
    """
    col, col_a, col_b, no_col, no_a, no_b, _box = compute_breakfast_pax_breakdown(rooms)
    return col, col_a, col_b, no_col, no_a, no_b


def _render_summary_box_html(
    target_date: date,
    rooms: Sequence[BreakfastRoomItem],
    *,
    show_room_service: bool = False,
) -> str:
    """Formatta e genera l'output per riepilogo Breakfast Box HTML (`_render_summary_box_html`) (del modulo Report Colazioni).

    Args:
        target_date (date): Data o timestamp di riferimento per destinazione / target data (`target_date`).
        rooms (Sequence[BreakfastRoomItem]): Parametro relativo a camere (`rooms`).
        show_room_service (bool): Parametro relativo a visualizzazione camera servizio (`show_room_service`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    (
        total_pax_col,
        total_pax_col_a,
        total_pax_col_b,
        total_pax_no,
        total_pax_no_a,
        total_pax_no_b,
    ) = _compute_summary_box_totals(rooms)
    rs_rooms_count = sum(1 for r in rooms if r.has_active_room_service) if show_room_service else 0
    rs_summary_html = (
        f' &nbsp;&nbsp;&nbsp;&nbsp; Room Service: &nbsp; <strong style="color: #9d174d;">{rs_rooms_count}</strong>'
        if rs_rooms_count > 0
        else ""
    )
    w_name = WEEKDAY_NAMES_IT[target_date.weekday()]
    d_str = target_date.strftime("%d/%m/%Y")
    return f"""
<table class="summary-box" width="100%" cellpadding="5" cellspacing="0" border="1" bordercolor="#64748b" bgcolor="#f1f5f9">
    <tr>
        <td align="left" class="summary-cell">
            <span class="box-title">Riepilogo totale &mdash; {w_name} {d_str}</span><br/>
            No colazione: &nbsp; <strong>{total_pax_no}</strong> &nbsp; {total_pax_no_a}A + {total_pax_no_b}B &nbsp;&nbsp;&nbsp;&nbsp;
            Colazioni: &nbsp; <strong>{total_pax_col}</strong> &nbsp; {total_pax_col_a}A + {total_pax_col_b}B &nbsp;&nbsp;&nbsp;&nbsp;
            Pranzi: &nbsp; 0 &nbsp; 0A + 0B &nbsp;&nbsp;&nbsp;&nbsp;
            Cene: &nbsp; 0 &nbsp; 0A + 0B<br/>
            <div class="summary-sep"></div>
            <span class="box-title">Trattamenti</span><br/>
            Camera e Colazione: &nbsp; <strong>{total_pax_col}</strong> &nbsp; {total_pax_col_a}A + {total_pax_col_b}B &nbsp;&nbsp;&nbsp;&nbsp;
            Room Only: &nbsp; <strong>{total_pax_no}</strong> &nbsp; {total_pax_no_a}A + {total_pax_no_b}B{rs_summary_html}
        </td>
    </tr>
</table>"""


def _render_forecast_box_html(
    forecast_days: Sequence[BreakfastForecastDay],
    *,
    title: str = "Forecast colazioni — Prossimi 7 giorni (escluso Room Only)",
) -> str:
    """Genera la striscia HTML compatta con il forecast colazioni dei giorni successivi (`_render_forecast_box_html`).

    Args:
        forecast_days (Sequence[BreakfastForecastDay]): Giorni previsionali da renderizzare.
        title (str): Titolo dell'intestazione del riquadro forecast.

    Returns:
        str: Tabella HTML pronta per l'inserimento nel PDF oppure stringa vuota se non ci sono dati.
    """
    if not forecast_days:
        return ""
    col_count = len(forecast_days)
    col_w = f"{100.0 / col_count:.2f}%"
    day_headers: list[str] = []
    day_cells: list[str] = []
    for fc in forecast_days:
        w_short = WEEKDAY_SHORT_IT_TITLE[fc.service_date.weekday()]
        d_short = fc.service_date.strftime("%d/%m")
        day_headers.append(
            f'<th width="{col_w}" align="center" class="fc-th">{w_short} {d_short}</th>'
        )
        cam_lbl = f"{fc.rooms_count} cam."
        box_note = f' · {fc.box_pax}B' if fc.box_pax > 0 else ""
        day_cells.append(
            f'<td width="{col_w}" align="center" class="fc-td">'
            f'<div class="fc-total">{fc.total_pax}</div>'
            f'<div class="fc-split">{fc.adults_pax}A+{fc.children_pax}B{html.escape(box_note)}</div>'
            f'<div class="fc-rooms">{html.escape(cam_lbl)}</div>'
            f'</td>'
        )
    return f"""
<table class="forecast-box" width="100%" cellpadding="3" cellspacing="0" border="1" bordercolor="#64748b" bgcolor="#f8fafc">
    <tr>
        <td colspan="{col_count}" align="left" class="fc-title-cell">
            <span class="box-title">{html.escape(title)}</span>
        </td>
    </tr>
    <tr>
        {"".join(day_headers)}
    </tr>
    <tr>
        {"".join(day_cells)}
    </tr>
</table>"""


class BreakfastPdfGenerator:
    """Classe `BreakfastPdfGenerator` che rappresenta e gestisce colazioni PDF generatore (del modulo Report Colazioni).
    """

    @classmethod
    def render_html_report(
        cls,
        report: BreakfastDayReport,
        hotel_name: Optional[str] = None,
        generated_at: Optional[datetime] = None,
        diff: Optional[BreakfastReportDiff] = None,
    ) -> str:
        """Formatta e genera l'output per HTML report (`render_html_report`) di `BreakfastPdfGenerator`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            generated_at (Optional[datetime]): Data o timestamp di riferimento per generato at (`generated_at`).
            diff (Optional[BreakfastReportDiff]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        hotel_name = hotel_name or get_property_profile().short_hotel_name
        gen_dt = generated_at or datetime.now()
        gen_str = f"{gen_dt.day} {MONTH_NAMES_IT[gen_dt.month]} {gen_dt.year} alle ore {gen_dt.strftime('%H:%M')}"

        svc_date = report.service_date
        weekday_name = WEEKDAY_NAMES_IT[svc_date.weekday()]
        date_header = f"Lista di {weekday_name} {svc_date.strftime('%d/%m/%Y')}"

        summary_box_primary = _render_summary_box_html(svc_date, report.rooms, show_room_service=True)
        summary_box_next_day = _render_summary_box_html(
            svc_date + timedelta(days=1),
            report.get_next_day_rooms(),
            show_room_service=False,
        )
        forecast_box_html = _render_forecast_box_html(getattr(report, "forecast_days", []) or [])
        diff_banner_html = _render_diff_banner_html(diff)
        excluded_note_html = _render_excluded_note_html(report)

        added_keys = diff.added_room_keys if (diff is not None and diff.has_changes) else set()
        mod_map = (
            {c.room_key: c.changes_summary for c in diff.modified_rooms if c.room_key}
            if (diff is not None and diff.has_changes)
            else {}
        )

        rows_html: list[str] = []
        for idx, rm in enumerate(report.rooms):
            r_key = normalize_breakfast_room_key(rm.room_number)
            if r_key in added_keys:
                rows_html.append(_render_room_row_html(rm, idx, diff_status="added"))
            elif r_key in mod_map:
                rows_html.append(
                    _render_room_row_html(rm, idx, diff_status="modified", diff_note=mod_map[r_key])
                )
            else:
                rows_html.append(_render_room_row_html(rm, idx))
        table_html = _render_table_section_html(rows_html)
        footer_left_css = _css_string_escape(f"Cruscotto - Pasti — {date_header}")

        html_content = f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8"/>
<title>Cruscotto - Pasti &mdash; {html.escape(date_header)}</title>
<style>
    @page {{
        size: A4 portrait;
        margin: 10mm 10mm 15mm 10mm;
        @bottom-left {{
            content: "{footer_left_css}";
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 7.5pt;
            color: #475569;
            vertical-align: top;
            padding-top: 3mm;
        }}
        @bottom-right {{
            content: "Pagina " counter(page) " di " counter(pages);
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 7.5pt;
            font-weight: 700;
            color: #334155;
            vertical-align: top;
            padding-top: 3mm;
        }}
    }}
    * {{
        box-sizing: border-box;
    }}
    body {{
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 8.5pt;
        color: #0f172a;
        margin: 0;
        padding: 0;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
    }}
    .doc-header {{
        width: 100%;
        border-collapse: collapse;
        margin-bottom: 5px;
    }}
    .sub-meta {{
        font-size: 8.5pt;
        color: #334155;
        margin-bottom: 6px;
        line-height: 1.3;
    }}
    .sub-meta strong {{
        font-size: 9.5pt;
        color: #0f172a;
    }}
    table.summary-box {{
        width: 100%;
        border-collapse: collapse;
        margin-bottom: 6px;
        background-color: #f1f5f9;
        border: 1px solid #64748b;
        font-size: 8pt;
        color: #0f172a;
        break-inside: avoid;
        page-break-inside: avoid;
    }}
    table.summary-box td.summary-cell {{
        border: 1px solid #64748b;
        padding: 5px 8px;
        line-height: 1.35;
    }}
    .summary-sep {{
        height: 4px;
    }}
    .box-title {{
        font-weight: 700;
        font-size: 8pt;
        color: #1e293b;
        text-transform: uppercase;
        letter-spacing: 0.3px;
    }}
    table.forecast-box {{
        width: 100%;
        border-collapse: collapse;
        table-layout: fixed;
        margin-bottom: 6px;
        background-color: #f8fafc;
        border: 1px solid #64748b;
        break-inside: avoid;
        page-break-inside: avoid;
    }}
    table.forecast-box td.fc-title-cell {{
        background-color: #e2e8f0;
        border: 1px solid #64748b;
        padding: 3px 8px;
    }}
    table.forecast-box th.fc-th {{
        background-color: #f1f5f9;
        color: #1e293b;
        border: 1px solid #94a3b8;
        padding: 2.5px 2px;
        font-size: 7pt;
        font-weight: 700;
    }}
    table.forecast-box td.fc-td {{
        background-color: #ffffff;
        border: 1px solid #94a3b8;
        padding: 3px 2px;
        vertical-align: middle;
    }}
    .fc-total {{
        font-size: 9pt;
        font-weight: 700;
        color: #0369a1;
        line-height: 1.15;
    }}
    .fc-split {{
        font-size: 6.7pt;
        color: #334155;
        line-height: 1.15;
    }}
    .fc-rooms {{
        font-size: 6.2pt;
        color: #64748b;
        line-height: 1.1;
    }}
    table.data-table {{
        width: 100%;
        border-collapse: collapse;
        table-layout: fixed;
        font-size: 8pt;
        margin-top: 4px;
        border: 1px solid #334155;
    }}
    table.data-table thead {{
        display: table-header-group;
    }}
    table.data-table tbody {{
        display: table-row-group;
    }}
    table.data-table tr {{
        break-inside: avoid;
        page-break-inside: avoid;
    }}
    table.data-table th {{
        background-color: #1e293b;
        color: #ffffff;
        border: 1px solid #334155;
        padding: 4.5px 4px;
        font-weight: 700;
        font-size: 8pt;
        line-height: 1.15;
    }}
    table.data-table td {{
        border: 1px solid #64748b;
        padding: 3.5px 4px;
        font-size: 8pt;
        line-height: 1.25;
        vertical-align: middle;
        overflow-wrap: break-word;
        word-wrap: break-word;
    }}
    table.data-table tr.row-alt td {{
        background-color: #eef2f6;
    }}
    table.data-table tr.row-even td {{
        background-color: #ffffff;
    }}
    table.data-table tr.row-added td {{
        background-color: #dcfce7;
    }}
    table.data-table tr.row-modified td {{
        background-color: #fef3c7;
    }}
    .badge-new {{
        display: inline-block;
        margin-top: 2px;
        padding: 1px 4px;
        border-radius: 3px;
        background-color: #15803d;
        color: #ffffff;
        font-size: 6.5pt;
        font-weight: 700;
        letter-spacing: 0.3px;
    }}
    .badge-mod {{
        display: inline-block;
        margin-top: 2px;
        padding: 1px 4px;
        border-radius: 3px;
        background-color: #b45309;
        color: #ffffff;
        font-size: 6.5pt;
        font-weight: 700;
        letter-spacing: 0.3px;
    }}
    .badge-rs {{
        display: inline-block;
        padding: 0.5px 4px;
        border-radius: 3px;
        background-color: #fce7f3;
        border: 0.6pt solid #db2777;
        color: #9d174d;
        font-size: 7pt;
        font-weight: 700;
        letter-spacing: 0.2px;
    }}
    .diff-hint {{
        font-size: 6.8pt;
        font-weight: 400;
        color: #92400e;
    }}
    table.diff-banner {{
        width: 100%;
        border-collapse: collapse;
        margin-bottom: 6px;
        background-color: #f0fdf4;
        border: 1.5px solid #16a34a;
        font-size: 7.8pt;
        color: #0f172a;
        break-inside: avoid;
        page-break-inside: avoid;
    }}
    table.diff-banner td.diff-cell {{
        border: 1px solid #16a34a;
        padding: 5px 8px;
        line-height: 1.35;
    }}
    .diff-title {{
        font-weight: 700;
        color: #166534;
        text-transform: uppercase;
        font-size: 7.8pt;
    }}
    .excluded-note {{
        margin-bottom: 6px;
        padding: 4px 8px;
        background-color: #f8fafc;
        border: 1px solid #cbd5e1;
        font-size: 7.5pt;
        color: #475569;
        line-height: 1.3;
        break-inside: avoid;
        page-break-inside: avoid;
    }}
    td.col-room {{
        font-size: 8.5pt;
        font-weight: 700;
        color: #0f172a;
        text-align: center;
    }}
    td.col-booker, td.col-guests {{
        color: #0f172a;
        text-align: left;
    }}
    td.col-board {{
        text-align: left;
    }}
    td.col-pax {{
        text-align: center;
        font-weight: 700;
        color: #0f172a;
    }}
    td.col-breakfast {{
        text-align: center;
        font-weight: 700;
        color: #0369a1;
    }}
    td.col-meal {{
        text-align: center;
    }}
    td.col-checkout {{
        text-align: center;
        color: #1e293b;
        white-space: nowrap;
    }}
    .footer-section {{
        margin-top: 8px;
        text-align: center;
        font-size: 7.5pt;
        color: #475569;
        border-top: 0.5pt solid #94a3b8;
        padding-top: 4px;
        break-inside: avoid;
        page-break-inside: avoid;
    }}
</style>
</head>
<body>

<table class="doc-header" width="100%" cellpadding="0" cellspacing="0" border="0">
    <tr>
        <td width="68%" align="left" valign="bottom">
            <div style="font-size: 9.5pt; color: #475569; margin-bottom: 2px;">{html.escape(hotel_name)}</div>
            <div style="font-size: 17pt; font-weight: bold; color: #0f172a;">Cruscotto - Pasti</div>
        </td>
        <td width="32%" align="right" valign="bottom">
            <div style="font-size: 12.5pt; font-weight: bold; color: #0284c7;">TeamSystem</div>
            <div style="font-size: 8pt; color: #0369a1;">Hospitality</div>
        </td>
    </tr>
</table>

<div class="sub-meta">
    <strong>{date_header}</strong><br/>
    Situazione Pasti &nbsp;|&nbsp; Tipo: In casa, Partenza
</div>

{summary_box_primary}

{summary_box_next_day}

{forecast_box_html}

{diff_banner_html}

{excluded_note_html}

{table_html}

<div class="footer-section">
    Generato il {gen_str}<br/>
    <strong>{html.escape(hotel_name)}</strong>
</div>

</body>
</html>
"""
        return html_content

    @classmethod
    def generate_pdf(
        cls,
        report: BreakfastDayReport,
        output_pdf_path: str,
        hotel_name: Optional[str] = None,
        generated_at: Optional[datetime] = None,
        pdf_renderer: Optional[PdfRendererFn] = None,
        diff: Optional[BreakfastReportDiff] = None,
    ) -> tuple[bool, str]:
        """Costruisce e restituisce PDF (`generate_pdf`) di `BreakfastPdfGenerator`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            output_pdf_path (str): Percorso sul filesystem per output PDF percorso (`output_pdf_path`).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            generated_at (Optional[datetime]): Data o timestamp di riferimento per generato at (`generated_at`).
            pdf_renderer (Optional[PdfRendererFn]): Parametro relativo a PDF motore di rendering (`pdf_renderer`).
            diff (Optional[BreakfastReportDiff]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        hotel_name = hotel_name or get_property_profile().short_hotel_name
        try:
            html_text = cls.render_html_report(
                report=report,
                hotel_name=hotel_name,
                generated_at=generated_at,
                diff=diff,
            )
            renderer = _resolve_pdf_renderer(pdf_renderer)
            return renderer(html_text, output_pdf_path)
        except Exception as exc:
            logger.exception("Error generating Breakfast PDF report: %s", exc)
            return False, f"Errore durante la generazione del PDF:\n{exc}"

    @classmethod
    def print_to_default_printer(
        cls,
        report: BreakfastDayReport,
        hotel_name: Optional[str] = None,
        generated_at: Optional[datetime] = None,
        printer_name: Optional[str] = None,
        printer_renderer: Optional[PrinterRendererFn] = None,
        diff: Optional[BreakfastReportDiff] = None,
    ) -> tuple[bool, str]:
        """Esegue l'operazione di stampa a predefinito stampante (`print_to_default_printer`) di `BreakfastPdfGenerator`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            generated_at (Optional[datetime]): Data o timestamp di riferimento per generato at (`generated_at`).
            printer_name (Optional[str]): Stringa o testo per stampante nome (`printer_name`).
            printer_renderer (Optional[PrinterRendererFn]): Parametro relativo a stampante motore di rendering (`printer_renderer`).
            diff (Optional[BreakfastReportDiff]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        hotel_name = hotel_name or get_property_profile().short_hotel_name
        try:
            html_text = cls.render_html_report(
                report=report,
                hotel_name=hotel_name,
                generated_at=generated_at,
                diff=diff,
            )
            renderer = _resolve_printer_renderer(printer_renderer)
            return renderer(html_text, printer_name)
        except Exception as exc:
            logger.exception("Error printing Breakfast report directly to printer: %s", exc)
            return False, f"Errore durante l'invio alla stampante:\n{exc}"

    @classmethod
    def render_forecast_html_report(
        cls,
        forecast_days: Sequence[BreakfastForecastDay],
        *,
        hotel_name: Optional[str] = None,
        generated_at: Optional[datetime] = None,
        generated_from_date: Optional[date] = None,
    ) -> str:
        """Genera l'HTML autonomo per il PDF del Forecast Colazioni 7 giorni (`render_forecast_html_report`).

        Args:
            forecast_days (Sequence[BreakfastForecastDay]): Giorni previsionali da visualizzare.
            hotel_name (Optional[str]): Denominazione struttura alberghiera.
            generated_at (Optional[datetime]): Data/ora generazione PDF.
            generated_from_date (Optional[date]): Data base di riferimento estrazione.

        Returns:
            str: Documento HTML pronto per WeasyPrint.
        """
        hotel_name = hotel_name or get_property_profile().short_hotel_name
        gen_dt = generated_at or datetime.now()
        gen_str = f"{gen_dt.day} {MONTH_NAMES_IT[gen_dt.month]} {gen_dt.year} alle ore {gen_dt.strftime('%H:%M')}"
        ref_date = generated_from_date or gen_dt.date()
        if forecast_days:
            range_lbl = f"Dal {forecast_days[0].service_date:%d/%m/%Y} al {forecast_days[-1].service_date:%d/%m/%Y}"
        else:
            range_lbl = f"Dal {(ref_date + timedelta(days=1)):%d/%m/%Y}"

        forecast_box_html = _render_forecast_box_html(
            forecast_days,
            title=f"Forecast Colazioni — Prossimi {len(forecast_days) or 7} giorni (escluso Room Only)",
        )
        rows: list[str] = []
        tot_pax = 0
        tot_adults = 0
        tot_children = 0
        tot_box = 0
        for idx, fc in enumerate(forecast_days):
            tot_pax += int(fc.total_pax)
            tot_adults += int(fc.adults_pax)
            tot_children += int(fc.children_pax)
            tot_box += int(fc.box_pax)
            w_name = WEEKDAY_NAMES_IT[fc.service_date.weekday()].capitalize()
            bg = "#eef2f6" if idx % 2 == 1 else "#ffffff"
            rows.append(
                f"""<tr bgcolor="{bg}">
                    <td align="left">{html.escape(w_name)} {fc.service_date:%d/%m/%Y}</td>
                    <td align="center">{fc.rooms_count}</td>
                    <td align="center"><strong>{fc.total_pax}</strong></td>
                    <td align="center">{fc.adults_pax}</td>
                    <td align="center">{fc.children_pax}</td>
                    <td align="center">{fc.box_pax}</td>
                </tr>"""
            )
        rows.append(
            f"""<tr bgcolor="#e2e8f0">
                <td align="left"><strong>Totale periodo</strong></td>
                <td align="center">&mdash;</td>
                <td align="center"><strong>{tot_pax}</strong></td>
                <td align="center"><strong>{tot_adults}</strong></td>
                <td align="center"><strong>{tot_children}</strong></td>
                <td align="center"><strong>{tot_box}</strong></td>
            </tr>"""
        )
        footer_css = _css_string_escape(f"Forecast Colazioni — {range_lbl}")
        return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8"/>
<title>Forecast Colazioni &mdash; {html.escape(range_lbl)}</title>
<style>
    @page {{
        size: A4 portrait;
        margin: 12mm 12mm 16mm 12mm;
        @bottom-left {{
            content: "{footer_css}";
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 7.5pt;
            color: #475569;
        }}
        @bottom-right {{
            content: "Pagina " counter(page) " di " counter(pages);
            font-family: "Segoe UI", Arial, sans-serif;
            font-size: 7.5pt;
            font-weight: 700;
            color: #334155;
        }}
    }}
    body {{
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 9pt;
        color: #0f172a;
        margin: 0;
        padding: 0;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
    }}
    .box-title {{
        font-weight: 700;
        font-size: 8pt;
        color: #1e293b;
        text-transform: uppercase;
        letter-spacing: 0.3px;
    }}
    table.forecast-box {{
        width: 100%;
        border-collapse: collapse;
        table-layout: fixed;
        margin-bottom: 10px;
        border: 1px solid #64748b;
    }}
    table.forecast-box td.fc-title-cell {{
        background-color: #e2e8f0;
        border: 1px solid #64748b;
        padding: 4px 8px;
    }}
    table.forecast-box th.fc-th {{
        background-color: #f1f5f9;
        color: #1e293b;
        border: 1px solid #94a3b8;
        padding: 3px 2px;
        font-size: 7.5pt;
        font-weight: 700;
    }}
    table.forecast-box td.fc-td {{
        background-color: #ffffff;
        border: 1px solid #94a3b8;
        padding: 4px 2px;
    }}
    .fc-total {{ font-size: 10pt; font-weight: 700; color: #0369a1; }}
    .fc-split {{ font-size: 7.2pt; color: #334155; }}
    .fc-rooms {{ font-size: 6.5pt; color: #64748b; }}
    table.fc-detail {{
        width: 100%;
        border-collapse: collapse;
        margin-top: 6px;
        font-size: 8.5pt;
    }}
    table.fc-detail th {{
        background-color: #1e293b;
        color: #ffffff;
        border: 1px solid #334155;
        padding: 5px 6px;
    }}
    table.fc-detail td {{
        border: 1px solid #64748b;
        padding: 4.5px 6px;
    }}
    .footer-section {{
        margin-top: 12px;
        text-align: center;
        font-size: 7.5pt;
        color: #475569;
        border-top: 0.5pt solid #94a3b8;
        padding-top: 4px;
    }}
</style>
</head>
<body>
<table width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-bottom: 8px;">
    <tr>
        <td width="68%" align="left" valign="bottom">
            <div style="font-size: 9.5pt; color: #475569;">{html.escape(hotel_name)}</div>
            <div style="font-size: 16pt; font-weight: bold; color: #0f172a;">Forecast Colazioni</div>
        </td>
        <td width="32%" align="right" valign="bottom">
            <div style="font-size: 12pt; font-weight: bold; color: #0284c7;">TeamSystem</div>
            <div style="font-size: 8pt; color: #0369a1;">Hospitality</div>
        </td>
    </tr>
</table>
<div style="font-size: 8.5pt; color: #334155; margin-bottom: 8px;">
    <strong>{html.escape(range_lbl)}</strong> &nbsp;|&nbsp; Solo camere con colazione inclusa (escluso Room Only)
</div>
{forecast_box_html}
<table class="fc-detail" border="1" cellpadding="4" cellspacing="0" bordercolor="#475569">
    <thead>
        <tr>
            <th align="left">Giorno Servizio</th>
            <th align="center">Camere C&amp;C</th>
            <th align="center">Totale Pax</th>
            <th align="center">Adulti</th>
            <th align="center">Bambini</th>
            <th align="center">di cui Box</th>
        </tr>
    </thead>
    <tbody>
        {"".join(rows)}
    </tbody>
</table>
<div class="footer-section">
    Generato il {gen_str}<br/>
    <strong>{html.escape(hotel_name)}</strong>
</div>
</body>
</html>"""

    @classmethod
    def generate_forecast_pdf(
        cls,
        forecast_days: Sequence[BreakfastForecastDay],
        output_pdf_path: str,
        *,
        hotel_name: Optional[str] = None,
        generated_at: Optional[datetime] = None,
        generated_from_date: Optional[date] = None,
        pdf_renderer: Optional[PdfRendererFn] = None,
    ) -> tuple[bool, str]:
        """Genera il file PDF autonomo per il Forecast Colazioni 7 giorni (`generate_forecast_pdf`).

        Args:
            forecast_days (Sequence[BreakfastForecastDay]): Giorni previsionali da renderizzare.
            output_pdf_path (str): Percorso PDF di output.
            hotel_name (Optional[str]): Denominazione struttura alberghiera.
            generated_at (Optional[datetime]): Timestamp generazione.
            generated_from_date (Optional[date]): Data di riferimento estrazione.
            pdf_renderer (Optional[PdfRendererFn]): Renderer HTML->PDF opzionale.

        Returns:
            tuple[bool, str]: Esito booleano e percorso PDF salvato o messaggio di errore.
        """
        hotel_name = hotel_name or get_property_profile().short_hotel_name
        try:
            html_text = cls.render_forecast_html_report(
                forecast_days=forecast_days,
                hotel_name=hotel_name,
                generated_at=generated_at,
                generated_from_date=generated_from_date,
            )
            renderer = _resolve_pdf_renderer(pdf_renderer)
            return renderer(html_text, output_pdf_path)
        except Exception as exc:
            logger.exception("Error generating Breakfast Forecast PDF report: %s", exc)
            return False, f"Errore durante la generazione del PDF Forecast:\n{exc}"
