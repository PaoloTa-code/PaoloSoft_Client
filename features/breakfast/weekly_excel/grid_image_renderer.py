"""Modulo `features/breakfast/weekly_excel/grid_image_renderer.py` dedicato a griglia immagine motore di rendering (del modulo Report Colazioni)."""
from __future__ import annotations

import html as html_lib
import logging
import os
import sys
from datetime import date, datetime, timedelta
from typing import Optional

from core.print_ports import ImageRendererFn, PrintPortRegistry
from core.property_profile import get_property_profile
from features.breakfast.config import get_breakfast_room_service_price
from features.breakfast.weekly_excel.sheet_layout import DEFAULT_ROOM_SERVICE_PRICE

logger = logging.getLogger(__name__)
BREAKFAST_IMAGE_CHANNEL = "breakfast_weekly"


def _facade_module():
    """Esegue l'operazione di facciata modulo (`_facade_module`) (del modulo Report Colazioni).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    return sys.modules.get("features.breakfast.excel_manager")


def register_qt_image_handler(image_renderer: Optional[ImageRendererFn] = None) -> None:
    """Avvia, configura o prepara PyQt6 immagine gestore (`register_qt_image_handler`) (del modulo Report Colazioni).

    Args:
        image_renderer (Optional[ImageRendererFn]): Parametro relativo a immagine motore di rendering (`image_renderer`).
    """
    if image_renderer is not None:
        PrintPortRegistry.register(BREAKFAST_IMAGE_CHANNEL, image_renderer=image_renderer)
        mod = _facade_module()
        if mod is not None:
            mod._DEFAULT_IMAGE_RENDERER = image_renderer


def resolve_image_renderer(explicit: Optional[ImageRendererFn] = None) -> ImageRendererFn:
    """Individua e risolve immagine motore di rendering (`resolve_image_renderer`) (del modulo Report Colazioni).

    Args:
        explicit (Optional[ImageRendererFn]): Parametro relativo a esplicito (`explicit`).

    Returns:
        ImageRendererFn: Istanza di `ImageRendererFn` risultante dall'esecuzione.
    """
    if explicit is not None:
        return explicit
    mod = _facade_module()
    facade_renderer = getattr(mod, "_DEFAULT_IMAGE_RENDERER", None) if mod is not None else None
    if facade_renderer is not None:
        return facade_renderer
    return PrintPortRegistry.resolve_image(explicit=None, channel=BREAKFAST_IMAGE_CHANNEL)


def render_weekly_grid_image(
    cls,
    file_path: str,
    output_image_path: str,
    hotel_name: Optional[str] = None,
    sunday_date: Optional[date] = None,
    image_renderer: Optional[ImageRendererFn] = None,
) -> tuple[bool, str, dict]:
    """Formatta e genera l'output per settimanale griglia immagine (`render_weekly_grid_image`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        output_image_path (str): Percorso sul filesystem per output immagine percorso (`output_image_path`).
        hotel_name (Optional[str]): Denominazione della struttura alberghiera.
        sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
        image_renderer (Optional[ImageRendererFn]): Parametro relativo a immagine motore di rendering (`image_renderer`).

    Returns:
        tuple[bool, str, dict]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    hotel_name = hotel_name or get_property_profile().short_hotel_name
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    stats = cls.read_weekly_grid_data(clean_path, sunday_date=sunday_date)

    s_date = sunday_date or date.today()
    m_date = s_date - timedelta(days=6)
    date_range_str = f"dal {m_date.strftime('%d/%m/%Y')} al {s_date.strftime('%d/%m/%Y')}"

    tot_pax = stats.get("week_total_pax", 0)
    tot_cost = stats.get("week_total_cost", 0.0)
    week_rs_cost = stats.get("week_rs_cost", 0.0)
    week_rs_count = stats.get("week_rs_rooms_count", 0)
    ap = stats.get("adult_price", 12.0)
    cp = stats.get("child_price", 6.0)
    bp = stats.get("box_price", 6.0)
    rsp = stats.get("room_service_price")
    if rsp is None:
        try:
            rsp = get_breakfast_room_service_price()
        except Exception:
            rsp = DEFAULT_ROOM_SERVICE_PRICE
    days = stats.get("days", [])

    max_entry_count = max([len(d.get("entries", [])) for d in days] + [10])
    num_rows_to_show = max_entry_count

    day_headers_html = []
    sub_headers_html = []
    for d in days:
        day_name_esc = html_lib.escape(str(d["name"]), quote=True)
        day_headers_html.append(f'<th colspan="3" class="day-header">{day_name_esc}</th>')
        sub_headers_html.append(
            '<th class="sub-header" style="width: 4.8%;">Cam.</th>'
            '<th class="sub-header" style="width: 3.8%;">Pax</th>'
            '<th class="sub-header" style="width: 5.7%;">Tot €</th>'
        )

    data_rows_html = []
    for r_idx in range(num_rows_to_show):
        row_cells = []
        bg = "#ffffff" if r_idx % 2 == 0 else "#f8fafc"
        for d in days:
            entries = d.get("entries", [])
            if r_idx < len(entries):
                item = entries[r_idx]
                rm_esc = html_lib.escape(str(item["room"]), quote=True)
                px_raw = str(item["pax"])
                px_esc = html_lib.escape(px_raw, quote=True)
                cs = item["cost"]
                is_rs = bool(item.get("is_room_service"))
                if is_rs:
                    cs_str = f"{cs:.2f} €" if cs > 0 else "Incl."
                    px_html = (
                        f'<span style="color: #9d174d; font-weight: bold; background-color: #fce7f3; '
                        f'padding: 1px 4px; border-radius: 3px;">{px_esc}</span>'
                    )
                elif "bb" in px_raw.lower():
                    cs_str = f"{cs:.2f} €" if cs > 0 else ""
                    px_html = (
                        f'<span style="color: #b45309; font-weight: bold; background-color: #fef3c7; '
                        f'padding: 1px 3px; border-radius: 3px;">{px_esc}</span>'
                    )
                else:
                    cs_str = f"{cs:.2f} €" if cs > 0 else ""
                    px_html = px_esc
                row_cells.append(
                    f'<td class="cell-room">{rm_esc}</td><td class="cell-pax">{px_html}</td>'
                    f'<td class="cell-cost">{cs_str}</td>'
                )
            else:
                row_cells.append('<td class="cell-empty"></td><td class="cell-empty"></td><td class="cell-empty"></td>')

        data_rows_html.append(f'<tr bgcolor="{bg}">{"".join(row_cells)}</tr>')

    totals_cells = []
    for d in days:
        d_pax = d.get("day_total_pax", 0)
        d_cost = d.get("day_total_cost", 0.0)
        pax_txt = str(d_pax) if d_pax > 0 else "-"
        cost_txt = f"{d_cost:.2f} €" if d_cost > 0 else "-"
        totals_cells.append(
            f'<td class="cell-tot-label">TOT</td>'
            f'<td class="cell-tot-pax">{pax_txt}</td>'
            f'<td class="cell-tot-cost">{cost_txt}</td>'
        )

    any_boxes_in_week = any(d.get("boxes_count", 0) > 0 for d in days)
    box_row_html = ""
    if any_boxes_in_week:
        box_cells = []
        for d in days:
            b_cnt = d.get("boxes_count", 0)
            b_rms_esc = html_lib.escape(str(d.get("box_rooms", "")), quote=True)
            if b_cnt > 0:
                box_cells.append(
                    f'<td class="cell-box-label">BOX</td>'
                    f'<td class="cell-box-cnt">{b_cnt}</td>'
                    f'<td class="cell-box-rms" title="Camere: {b_rms_esc}">Cam. {b_rms_esc}</td>'
                )
            else:
                box_cells.append(
                    '<td class="cell-empty"></td><td class="cell-empty"></td><td class="cell-empty"></td>'
                )
        box_row_html = f'<tr class="box-row">{"".join(box_cells)}</tr>'

    any_rs_in_week = any(d.get("rs_count", 0) > 0 or d.get("rs_cost", 0.0) > 0 for d in days)
    rs_row_html = ""
    if any_rs_in_week:
        rs_cells = []
        for d in days:
            r_cnt = d.get("rs_count", 0)
            r_cost = d.get("rs_cost", 0.0)
            r_rms_esc = html_lib.escape(str(d.get("rs_rooms", "")), quote=True)
            if r_cnt > 0 or r_cost > 0:
                cost_part = f"€ {r_cost:.2f} · " if r_cost > 0 else ""
                rms_part = f"Cam. {r_rms_esc}" if r_rms_esc else ""
                rs_cells.append(
                    f'<td class="cell-rs-label">R.S.</td>'
                    f'<td class="cell-rs-cnt">{r_cnt}</td>'
                    f'<td class="cell-rs-rms" title="Room Service: {r_rms_esc}">{cost_part}{rms_part}</td>'
                )
            else:
                rs_cells.append(
                    '<td class="cell-empty"></td><td class="cell-empty"></td><td class="cell-empty"></td>'
                )
        rs_row_html = f'<tr class="rs-row">{"".join(rs_cells)}</tr>'

    rs_kpi_html = ""
    if week_rs_count > 0 or week_rs_cost > 0:
        rs_kpi_html = (
            f' &nbsp;&nbsp;|&nbsp;&nbsp; '
            f'<b>Room Service:</b> <strong style="color: #9d174d;">€ {week_rs_cost:.2f}</strong> ({week_rs_count} cam.)'
        )

    safe_hotel_name = html_lib.escape(str(hotel_name or ""), quote=True)
    safe_date_range = html_lib.escape(str(date_range_str or ""), quote=True)

    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
    body {{
        font-family: 'Segoe UI', Calibri, Arial, sans-serif;
        background-color: #ffffff;
        margin: 0;
        padding: 16px;
        color: #0f172a;
    }}
    .header-box {{
        margin-bottom: 12px;
        border-bottom: 2px solid #0284c7;
        padding-bottom: 8px;
    }}
    .title {{
        font-size: 20pt;
        font-weight: bold;
        color: #0369a1;
        margin-bottom: 3px;
        letter-spacing: -0.2px;
    }}
    .subtitle {{
        font-size: 11pt;
        color: #475569;
        font-weight: 500;
    }}
    .kpi-bar {{
        background-color: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 6px;
        padding: 8px 14px;
        margin-bottom: 12px;
        font-size: 10pt;
        color: #1e293b;
    }}
    table.excel-grid {{
        border-collapse: collapse;
        width: 100%;
        border: 1.5px solid #94a3b8;
        font-size: 9.5pt;
    }}
    th.day-header {{
        background-color: #e2e8f0;
        color: #0f172a;
        font-weight: bold;
        font-size: 10.5pt;
        text-align: center;
        border: 1px solid #94a3b8;
        padding: 6px 4px;
    }}
    th.sub-header {{
        background-color: #f1f5f9;
        color: #475569;
        font-weight: 600;
        font-size: 8.5pt;
        text-align: center;
        border: 1px solid #cbd5e1;
        padding: 4px 2px;
    }}
    td.cell-room {{
        text-align: center;
        font-weight: bold;
        color: #0f172a;
        border: 1px solid #cbd5e1;
        padding: 3px 2px;
    }}
    td.cell-pax {{
        text-align: right;
        color: #334155;
        font-weight: 500;
        border: 1px solid #cbd5e1;
        padding: 3px 4px;
    }}
    td.cell-cost {{
        text-align: right;
        color: #0369a1;
        font-weight: 600;
        border: 1px solid #cbd5e1;
        padding: 3px 4px;
    }}
    td.cell-empty {{
        border: 1px solid #e2e8f0;
        padding: 3px 2px;
    }}
    tr.total-row td {{
        background-color: #e0f2fe;
        border-top: 1.5px solid #0284c7;
        border-bottom: 1.5px solid #0284c7;
        border-left: 1px solid #94a3b8;
        border-right: 1px solid #94a3b8;
        padding: 6px 4px;
        font-size: 9.5pt;
    }}
    td.cell-tot-label {{
        text-align: center;
        font-weight: bold;
        color: #0369a1;
    }}
    td.cell-tot-pax {{
        text-align: right;
        font-weight: bold;
        color: #0f172a;
    }}
    td.cell-tot-cost {{
        text-align: right;
        font-weight: bold;
        color: #0369a1;
    }}
    tr.box-row td {{
        background-color: #fef3c7;
        border-top: 1px dashed #f59e0b;
        border-bottom: 2px solid #d97706;
        border-left: 1px solid #94a3b8;
        border-right: 1px solid #94a3b8;
        padding: 5px 3px;
        font-size: 9pt;
    }}
    td.cell-box-label {{
        text-align: center;
        font-weight: bold;
        background-color: #fde68a !important;
        color: #78350f !important;
    }}
    td.cell-box-cnt {{
        text-align: right;
        font-weight: bold;
        color: #b45309 !important;
    }}
    td.cell-box-rms {{
        text-align: left;
        font-size: 8pt;
        font-weight: 600;
        color: #78350f !important;
        padding-left: 4px;
    }}
    tr.rs-row td {{
        background-color: #fdf2f8;
        border-top: 1px dashed #db2777;
        border-bottom: 2px solid #9d174d;
        border-left: 1px solid #94a3b8;
        border-right: 1px solid #94a3b8;
        padding: 5px 3px;
        font-size: 9pt;
        vertical-align: top;
    }}
    td.cell-rs-label {{
        text-align: center;
        font-weight: bold;
        background-color: #fbcfe8 !important;
        color: #831843 !important;
    }}
    td.cell-rs-cnt {{
        text-align: right;
        font-weight: bold;
        color: #9d174d !important;
    }}
    td.cell-rs-rms {{
        text-align: left;
        font-size: 8pt;
        font-weight: 600;
        color: #831843 !important;
        padding-left: 4px;
        white-space: normal;
        word-break: break-word;
    }}
    .footer-bar {{
        margin-top: 12px;
        font-size: 8pt;
        color: #64748b;
        text-align: right;
    }}
</style>
</head>
<body>
    <div class="header-box">
        <div class="title">RIEPILOGO SETTIMANALE COLAZIONI</div>
        <div class="subtitle">Settimana {safe_date_range} — {safe_hotel_name}</div>
    </div>
    <div class="kpi-bar">
        <b>Tariffe Riferimento:</b> Adulti: € {ap:.2f} &nbsp;|&nbsp; Bambini: € {cp:.2f} &nbsp;|&nbsp; Box: € {bp:.2f} &nbsp;|&nbsp; Room Service: € {float(rsp):.2f} &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
        <b>Totale Presenze Settimana:</b> <strong style="font-size: 11pt; color: #0f172a;">{tot_pax}</strong> pax &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;
        <b>Incasso Totale Colazioni:</b> <strong style="font-size: 12pt; color: #059669;">€ {tot_cost:.2f}</strong>{rs_kpi_html}
    </div>
    <table class="excel-grid" border="1" cellpadding="3" cellspacing="0">
        <thead>
            <tr>
                {"".join(day_headers_html)}
            </tr>
            <tr>
                {"".join(sub_headers_html)}
            </tr>
        </thead>
        <tbody>
            {"".join(data_rows_html)}
            <tr class="total-row">
                {"".join(totals_cells)}
            </tr>
            {box_row_html}
            {rs_row_html}
        </tbody>
    </table>
    <div class="footer-bar">
        Generato automaticamente il {datetime.now().strftime('%d/%m/%Y alle ore %H:%M')} — Archivio Gestione Colazioni {safe_hotel_name}
    </div>
</body>
</html>"""

    try:
        mod = _facade_module()
        resolver = getattr(mod, "_resolve_image_renderer", resolve_image_renderer) if mod is not None else resolve_image_renderer
        renderer = resolver(image_renderer)
        ok_img, img_res = renderer(html, output_image_path)
        return ok_img, img_res, stats
    except Exception as exc:
        logger.exception("Error rendering weekly grid image: %s", exc)
        return False, str(exc), stats
