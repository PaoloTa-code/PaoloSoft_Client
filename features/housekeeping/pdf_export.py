"""Modulo `features/housekeeping/pdf_export.py` dedicato a PDF esportazione (del modulo Situazione Governante)."""
from __future__ import annotations

import html
from typing import Callable, Optional

from core.formatting import (
    format_italian_date,
)
from core.print_ports import PrintPortRegistry
from features.housekeeping.domain import (
    STATE_ARRIVO,
    STATE_FERMATA,
    STATE_PARTENZA,
    STATE_PARTENZA_ARRIVO,
    HousekeepingReport,
    HousekeepingRoomRow,
)


def register_qt_print_handlers(
    *,
    pdf_renderer: Optional[Callable[..., tuple[bool, str]]] = None,
    printer_renderer: Optional[Callable[..., tuple[bool, str]]] = None,
) -> None:
    """Avvia, configura o prepara PyQt6 stampa gestori (`register_qt_print_handlers`) (del modulo Situazione Governante).

    Args:
        pdf_renderer (Optional[Callable[..., tuple[bool, str]]]): Parametro relativo a PDF motore di rendering (`pdf_renderer`).
        printer_renderer (Optional[Callable[..., tuple[bool, str]]]): Parametro relativo a stampante motore di rendering (`printer_renderer`).
    """
    PrintPortRegistry.register(
        "housekeeping",
        pdf_renderer=pdf_renderer,
        printer_renderer=printer_renderer,
    )


def _esc(val: object) -> str:
    """Esegue l'operazione di esc (`_esc`) (del modulo Situazione Governante).

    Args:
        val (object): Valore di input da elaborare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return html.escape(str(val or ""), quote=True)


def _status_pill_class(status: str) -> str:
    """Esegue l'operazione di stato pill classe (`_status_pill_class`) (del modulo Situazione Governante).

    Args:
        status (str): Stato contabile, operativo o del documento.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return {
        STATE_PARTENZA: "st-partenza",
        STATE_ARRIVO: "st-arrivo",
        STATE_PARTENZA_ARRIVO: "st-pa",
        STATE_FERMATA: "st-fermata",
    }.get(status, "st-default")


def _render_room_row(r: HousekeepingRoomRow) -> str:
    """Formatta e genera l'output per camera riga (`_render_room_row`) (del modulo Situazione Governante).

    Args:
        r (HousekeepingRoomRow): Parametro relativo a r (`r`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    row_cls = (
        "row-unassigned"
        if r.effective_is_unassigned
        else ("row-pa" if r.status == STATE_PARTENZA_ARRIVO else "")
    )
    room_txt = _esc(r.effective_room_number)
    room_cell = f'<strong class="room-num">{room_txt}</strong>'
    if r.effective_is_unassigned:
        room_cell += '<div class="sub-hint warn-txt">Non assegnata</div>'

    status_cls = _status_pill_class(r.status)
    status_cell = f'<span class="status-pill {status_cls}">{_esc(r.status)}</span>'

    if r.arrival_date and r.departure_date:
        in_txt = r.arrival_date.strftime("%d/%m")
        out_txt = r.departure_date.strftime("%d/%m")
        eff_nights = r.nights if r.nights > 0 else max(0, (r.departure_date - r.arrival_date).days)
        dates_cell = f'<span class="dates-range">{_esc(in_txt)} &rarr; {_esc(out_txt)}</span>'
        if eff_nights > 0:
            n_lbl = "1 notte" if eff_nights == 1 else f"{eff_nights} notti"
            dates_cell += f'<div class="sub-hint">{_esc(n_lbl)}</div>'
    elif r.stay_dates_label:
        dates_cell = f'<span class="dates-range">{_esc(r.stay_dates_label)}</span>'
    else:
        dates_cell = '<span class="muted">-</span>'

    code_pill = f'<span class="code-tag">{_esc(r.room_type_code)}</span> ' if r.room_type_code else ""
    type_cell = f'{code_pill}{_esc(r.room_type_name or r.room_type_code or "-")}'
    if (
        r.requested_room_type_code
        and r.room_type_code
        and r.requested_room_type_code != r.room_type_code
    ):
        type_cell += f'<div class="sub-hint">Prenotata: {_esc(r.requested_room_type_code)}</div>'

    pax_cell = f'<span class="pax-num">{_esc(r.guests_label)}</span>'
    if r.guest_count_estimated and not r.is_technical_block:
        pax_cell += '<div class="sub-hint">n.d. su PMS</div>'

    note_txt = r.combined_note
    note_cell = (
        f'<span class="note-highlight">{_esc(note_txt)}</span>'
        if note_txt
        else '<span class="muted">-</span>'
    )

    return (
        f'<tr class="{row_cls}">'
        f'<td class="col-chk"><span class="chk-box">&#9744;</span></td>'
        f'<td class="col-room">{room_cell}</td>'
        f'<td class="col-state">{status_cell}</td>'
        f'<td class="col-dates">{dates_cell}</td>'
        f'<td class="col-type">{type_cell}</td>'
        f'<td class="col-pax">{pax_cell}</td>'
        f'<td class="col-note">{note_cell}</td>'
        f"</tr>"
    )


def build_housekeeping_html(
    report: HousekeepingReport,
    *,
    include_maintenance: bool = True,
) -> str:
    """Costruisce e restituisce Situazione Governante HTML (`build_housekeeping_html`) (del modulo Situazione Governante).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        include_maintenance (bool): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    hotel_display = (report.hotel_name or "Struttura Alberghiera").strip()
    date_display = format_italian_date(report.report_date)
    sorted_rows = report.all_sorted_rows

    if sorted_rows:
        trs = "".join(_render_room_row(r) for r in sorted_rows)
        rooms_table_html = (
            '<table class="hk-table">'
            "<thead><tr>"
            '<th style="width:24px;text-align:center;">Ok</th>'
            '<th style="width:56px;text-align:center;">Camera</th>'
            '<th style="width:104px;text-align:center;">Stato</th>'
            '<th style="width:104px;text-align:center;">Check-in / Check-out</th>'
            '<th style="width:176px;">Tipologia Alloggio</th>'
            '<th style="width:72px;text-align:center;">Ospiti</th>'
            "<th>Note Governante / Letti</th>"
            "</tr></thead>"
            f"<tbody>{trs}</tbody>"
            "</table>"
        )
    else:
        rooms_table_html = '<div class="empty-box">Nessuna camera movimentata o occupata per questa data.</div>'

    maintenance_html = ""
    if include_maintenance and report.maintenance_rows:
        m_rows: list[str] = []
        for m in report.maintenance_rows:
            reason_txt = " · ".join(p for p in (m.reason, m.note, m.housekeeper_note) if p)
            m_rows.append(
                f"<tr>"
                f'<td style="text-align:center;"><strong>{_esc(m.room_number)}</strong></td>'
                f"<td>{_esc(m.room_type_name or m.room_type_code or '-')}</td>"
                f"<td>{_esc(m.period_label or '-')}</td>"
                f"<td>{_esc(reason_txt or '-')}</td>"
                f"</tr>"
            )
        maintenance_html = (
            '<div class="section-block">'
            f'<div class="section-title">'
            f'Camere Fuori Servizio / Blocchi Lunghi ({len(report.maintenance_rows)})'
            "</div>"
            '<table class="hk-table hk-table-sm">'
            "<thead><tr>"
            '<th style="width:74px;text-align:center;">Camera</th>'
            '<th style="width:210px;">Tipologia</th>'
            '<th style="width:155px;">Periodo</th>'
            "<th>Motivo / Nota PMS</th>"
            "</tr></thead>"
            f"<tbody>{''.join(m_rows)}</tbody></table></div>"
        )

    gen_txt = report.generated_at.strftime("%d/%m/%Y %H:%M") if report.generated_at else ""

    return f"""<!DOCTYPE html>
<html lang="it">
<head>
<meta charset="utf-8">
<title>Situazione Governante - {_esc(hotel_display)} - {_esc(date_display)}</title>
<style>
  @page {{ size: A4 portrait; margin: 10mm; }}
  * {{
    box-sizing: border-box;
  }}
  body {{
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 9.5pt;
    color: #0f172a;
    margin: 0;
    padding: 0;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .doc-header {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    border-bottom: 2px solid #0f172a;
    padding-bottom: 6px;
    margin-bottom: 10px;
  }}
  .doc-title {{
    font-size: 15pt;
    font-weight: 800;
    letter-spacing: 0.4px;
    color: #0f172a;
  }}
  .doc-subtitle {{
    font-size: 10pt;
    color: #334155;
    margin-top: 2px;
  }}
  .doc-meta {{
    font-size: 8pt;
    color: #64748b;
    text-align: right;
  }}
  .hk-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 9pt;
  }}
  .hk-table thead {{
    display: table-header-group;
  }}
  .hk-table tbody {{
    display: table-row-group;
  }}
  .hk-table th {{
    background: #e2e8f0;
    color: #0f172a;
    font-weight: 700;
    text-align: left;
    padding: 5px 6px;
    border: 1px solid #94a3b8;
    font-size: 8.4pt;
  }}
  .hk-table td {{
    padding: 5px 6px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}
  .hk-table tr {{
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .hk-table-sm td {{
    font-size: 8.3pt;
    padding: 3.5px 6px;
  }}
  .row-pa {{
    background: #fffbeb;
  }}
  .row-unassigned {{
    background: #fef2f2;
  }}
  .col-chk {{
    text-align: center;
    font-size: 11pt;
    color: #334155;
  }}
  .col-room {{
    text-align: center;
  }}
  .col-state {{
    text-align: center;
  }}
  .col-dates {{
    text-align: center;
    white-space: nowrap;
  }}
  .dates-range {{
    font-weight: 600;
    font-size: 8.5pt;
    color: #0f172a;
    white-space: nowrap;
  }}
  .col-pax {{
    text-align: center;
    font-weight: 700;
  }}
  .room-num {{
    font-size: 10.5pt;
  }}
  .code-tag {{
    display: inline-block;
    background: #e2e8f0;
    color: #0f172a;
    font-weight: 700;
    font-size: 7.6pt;
    padding: 0 4px;
    border-radius: 2px;
  }}
  .status-pill {{
    display: inline-block;
    font-size: 8pt;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 3px;
    white-space: nowrap;
  }}
  .st-partenza {{ background: #ffe4e6; color: #9f1239; border: 1px solid #fda4af; }}
  .st-arrivo {{ background: #dbeafe; color: #1e40af; border: 1px solid #93c5fd; }}
  .st-pa {{ background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; }}
  .st-fermata {{ background: #ccfbf1; color: #115e59; border: 1px solid #5eead4; }}
  .st-default {{ background: #f1f5f9; color: #334155; }}
  .note-highlight {{
    font-weight: 600;
    color: #0f172a;
  }}
  .sub-hint {{
    font-size: 7.8pt;
    color: #475569;
  }}
  .warn-txt {{
    color: #991b1b;
    font-weight: 700;
  }}
  .muted {{
    color: #94a3b8;
  }}
  .section-block {{
    margin-top: 12px;
  }}
  .section-title {{
    font-size: 10pt;
    font-weight: 700;
    background: #f1f5f9;
    border-left: 4px solid #64748b;
    padding: 4px 8px;
    margin-bottom: 4px;
  }}
  .empty-box {{
    border: 1px dashed #cbd5e1;
    padding: 8px 10px;
    color: #64748b;
    font-style: italic;
    font-size: 9pt;
  }}
</style>
</head>
<body>
  <div class="doc-header">
    <div>
      <div class="doc-title">SITUAZIONE GOVERNANTE</div>
      <div class="doc-subtitle"><strong>{_esc(hotel_display)}</strong> — {_esc(date_display)}</div>
    </div>
    <div class="doc-meta">
      Stampato: {_esc(gen_txt)}
    </div>
  </div>

  {rooms_table_html}
  {maintenance_html}
</body>
</html>"""


def export_housekeeping_pdf(
    report: HousekeepingReport,
    output_pdf_path: str,
    *,
    include_maintenance: bool = True,
) -> tuple[bool, str]:
    """Formatta e genera l'output per Situazione Governante PDF (`export_housekeeping_pdf`) (del modulo Situazione Governante).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        output_pdf_path (str): Percorso sul filesystem per output PDF percorso (`output_pdf_path`).
        include_maintenance (bool): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    try:
        renderer = PrintPortRegistry.resolve_pdf(channel="housekeeping")
    except RuntimeError:
        return False, "Renderer PDF Qt non registrato nella shell applicativa."
    html_text = build_housekeeping_html(
        report,
        include_maintenance=include_maintenance,
    )
    return renderer(
        html_text,
        output_pdf_path,
        margins_mm=(10, 8, 10, 8),
        enforce_table_borders=True,
    )


def print_housekeeping_report(
    report: HousekeepingReport,
    printer_name: Optional[str] = None,
    *,
    include_maintenance: bool = True,
) -> tuple[bool, str]:
    """Esegue l'operazione di stampa Situazione Governante report (`print_housekeeping_report`) (del modulo Situazione Governante).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        printer_name (Optional[str]): Stringa o testo per stampante nome (`printer_name`).
        include_maintenance (bool): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    try:
        renderer = PrintPortRegistry.resolve_printer(channel="housekeeping")
    except RuntimeError:
        return False, "Servizio stampa diretta Qt non registrato nella shell applicativa."
    html_text = build_housekeeping_html(
        report,
        include_maintenance=include_maintenance,
    )
    return renderer(
        html_text,
        printer_name,
        margins_mm=(10, 8, 10, 8),
        enforce_table_borders=True,
    )
