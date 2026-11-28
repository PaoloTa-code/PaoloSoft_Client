"""Modulo `features/housekeeping/ui/housekeeping_presenter.py` dedicato a Situazione Governante presenter UI (del modulo Situazione Governante)."""
from __future__ import annotations

from typing import Any, Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QFont
from PyQt6.QtWidgets import QTableWidget, QTableWidgetItem

from features.housekeeping import (
    STATE_ARRIVO,
    STATE_FERMATA,
    STATE_PARTENZA,
    STATE_PARTENZA_ARRIVO,
    HousekeepingMaintenanceRow,
    HousekeepingReport,
    HousekeepingRoomRow,
)

COL_ROOM = 0
COL_STATUS = 1
COL_DATES = 2
COL_TYPE = 3
COL_PAX = 4
COL_NOTE = 5

FILTER_ALL = "ALL"
FILTER_PARTENZA = STATE_PARTENZA
FILTER_ARRIVO = STATE_ARRIVO
FILTER_PARTENZA_ARRIVO = STATE_PARTENZA_ARRIVO
FILTER_FERMATA = STATE_FERMATA
FILTER_MAINT = "MAINT"

_STATUS_FILTERS = (
    FILTER_PARTENZA,
    FILTER_ARRIVO,
    FILTER_PARTENZA_ARRIVO,
    FILTER_FERMATA,
)

_STATE_COLORS = {
    STATE_PARTENZA: "#ffe4e6",
    STATE_ARRIVO: "#dbeafe",
    STATE_PARTENZA_ARRIVO: "#fef3c7",
    STATE_FERMATA: "#ccfbf1",
}


def filter_and_search_rows(
    report: HousekeepingReport,
    active_filter: str,
    search_text: str,
) -> list[HousekeepingRoomRow]:
    """Normalizza e trasforma e ricerca righe (`filter_and_search_rows`) (del modulo Situazione Governante).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        active_filter (str): Parametro relativo a attivo filtro (`active_filter`).
        search_text (str): Stringa o testo per ricerca testo (`search_text`).

    Returns:
        list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
    """
    rows = report.all_sorted_rows
    if active_filter in _STATUS_FILTERS:
        rows = [r for r in rows if r.status == active_filter]
    search = search_text.strip().casefold()
    if not search:
        return list(rows)
    return [
        r
        for r in rows
        if search
        in (
            f"{r.effective_room_number} {r.status} {r.stay_dates_label} "
            f"{r.room_type_code} {r.room_type_name} {r.combined_note}"
        ).casefold()
    ]


def filter_maintenance_rows(
    report: HousekeepingReport,
    search_text: str,
) -> list[HousekeepingMaintenanceRow]:
    """Normalizza e trasforma manutenzione / fuori servizio righe (`filter_maintenance_rows`) (del modulo Situazione Governante).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        search_text (str): Stringa o testo per ricerca testo (`search_text`).

    Returns:
        list[HousekeepingMaintenanceRow]: Collezione degli elementi estratti o elaborati.
    """
    rows = report.maintenance_rows
    search = search_text.strip().casefold()
    if not search:
        return list(rows)
    return [
        m
        for m in rows
        if search in f"{m.room_number} {m.room_type_code} {m.room_type_name} {m.reason} {m.note}".casefold()
    ]


def build_summary_metrics(report: HousekeepingReport) -> dict[str, Any]:
    """Costruisce e restituisce riepilogo metrics (`build_summary_metrics`) (del modulo Situazione Governante).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    partenze = report.partenza_rows
    arrivi = report.arrivo_rows
    pa_rows = report.partenza_arrivo_rows
    fermate = report.fermata_rows
    prov = report.provisional_planning_rows
    unassigned = report.unassigned_rows

    banner_msgs: list[str] = []
    if prov:
        prov_nums = ", ".join(r.effective_room_number for r in prov)
        banner_msgs.append(
            f"<b>{len(prov)} arrivi non ancora fissati su PMS risolti con numero da Planning (RoomTetris):</b> {prov_nums}."
        )
    if unassigned:
        banner_msgs.append(
            f"<b>Attenzione:</b> {len(unassigned)} arrivi risultano in overbooking/Work Area ('?') senza camera fisica disponibile."
        )

    return {
        "kpi": {
            "partenza": f"Partenza\n{len(partenze)} cam · {sum(r.total_guests for r in partenze)} pax",
            "arrivo": f"Arrivo\n{len(arrivi)} cam · {sum(r.total_guests for r in arrivi)} pax",
            "partenza_arrivo": f"Partenza/Arrivo\n{len(pa_rows)} cam · {sum(r.total_guests for r in pa_rows)} pax",
            "fermata": f"Fermata\n{len(fermate)} cam · {sum(r.total_guests for r in fermate)} pax",
        },
        "banner_html": " ".join(banner_msgs),
        "filters": {
            FILTER_ALL: f"Tutte ({len(report.rows)})",
            FILTER_PARTENZA: f"Partenza ({len(partenze)})",
            FILTER_ARRIVO: f"Arrivo ({len(arrivi)})",
            FILTER_PARTENZA_ARRIVO: f"Partenza/Arrivo ({len(pa_rows)})",
            FILTER_FERMATA: f"Fermata ({len(fermate)})",
            FILTER_MAINT: f"🔧 Fuori servizio ({len(report.maintenance_rows)})",
        },
    }


def make_readonly_cell(text: str, bg: QColor, *, center: bool = False) -> QTableWidgetItem:
    """Costruisce e restituisce readonly cella (`make_readonly_cell`) (del modulo Situazione Governante).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.
        bg (QColor): Parametro relativo a bg (`bg`).
        center (bool): Parametro relativo a center (`center`).

    Returns:
        QTableWidgetItem: Istanza di `QTableWidgetItem` risultante dall'esecuzione.
    """
    item = QTableWidgetItem(text)
    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
    item.setBackground(QBrush(bg))
    item.setForeground(QBrush(QColor("#0f172a")))
    if center:
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def _row_background_color(row_obj: HousekeepingRoomRow) -> QColor:
    """Esegue l'operazione di riga in background colore (`_row_background_color`) (del modulo Situazione Governante).

    Args:
        row_obj (HousekeepingRoomRow): Parametro relativo a riga oggetto (`row_obj`).

    Returns:
        QColor: Istanza di `QColor` risultante dall'esecuzione.
    """
    if row_obj.effective_is_unassigned:
        return QColor("#fef2f2")
    if row_obj.status == STATE_PARTENZA_ARRIVO:
        return QColor("#fffbeb")
    return QColor("#ffffff")


def populate_rooms_table_widget(
    table: QTableWidget,
    rows: list[HousekeepingRoomRow],
    *,
    tr_fn: Callable[[str], str],
) -> None:
    """Compila e popola camere tabella widget grafico (`populate_rooms_table_widget`) (del modulo Situazione Governante).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        rows (list[HousekeepingRoomRow]): Parametro relativo a righe (`rows`).
        tr_fn (Callable[[str], str]): Funzione callable o callback per traduzione funzione (`tr_fn`).
    """
    table.setRowCount(len(rows))
    bold_font = QFont()
    bold_font.setBold(True)
    dark_fg = QBrush(QColor("#0f172a"))

    for r_idx, row_obj in enumerate(rows):
        row_bg = _row_background_color(row_obj)

        room_item = QTableWidgetItem(row_obj.effective_room_number)
        room_item.setData(Qt.ItemDataRole.UserRole, row_obj)
        room_item.setFont(bold_font)
        room_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        room_item.setBackground(QBrush(row_bg))
        room_item.setForeground(QBrush(QColor("#991b1b")) if row_obj.effective_is_unassigned else dark_fg)
        if row_obj.is_provisional_planning and not row_obj.assigned_room_override:
            room_item.setToolTip(
                tr_fn("Numero assegnato automaticamente come su Planning (non ancora fissato con 📌 su PMS).")
            )
        elif row_obj.effective_is_unassigned:
            room_item.setToolTip(tr_fn("Nessuna camera libera trovata su Planning (Work Area)."))

        status_bg = QColor(_STATE_COLORS.get(row_obj.status, row_bg.name()))
        status_item = make_readonly_cell(row_obj.status, status_bg, center=True)
        status_item.setFont(bold_font)
        if row_obj.stay_dates_label:
            status_item.setToolTip(f"{row_obj.stay_dates_label} · {row_obj.board_code}")

        dates_item = make_readonly_cell(row_obj.stay_dates_label or "-", row_bg, center=True)
        if row_obj.arrival_date and row_obj.departure_date:
            dates_item.setToolTip(
                f"Check-in: {row_obj.arrival_date.strftime('%d/%m/%Y')}\n"
                f"Check-out: {row_obj.departure_date.strftime('%d/%m/%Y')}"
            )

        type_txt = (
            f"[{row_obj.room_type_code}] {row_obj.room_type_display}"
            if row_obj.room_type_code and row_obj.room_type_code not in row_obj.room_type_display
            else row_obj.room_type_display
        )
        type_item = make_readonly_cell(type_txt, row_bg)

        pax_item = make_readonly_cell(row_obj.guests_label, row_bg, center=True)
        pax_item.setFont(bold_font)

        note_item = QTableWidgetItem(row_obj.combined_note)
        note_item.setBackground(QBrush(row_bg))
        note_item.setForeground(dark_fg)
        if row_obj.combined_note:
            note_item.setFont(bold_font)

        table.setItem(r_idx, COL_ROOM, room_item)
        table.setItem(r_idx, COL_STATUS, status_item)
        table.setItem(r_idx, COL_DATES, dates_item)
        table.setItem(r_idx, COL_TYPE, type_item)
        table.setItem(r_idx, COL_PAX, pax_item)
        table.setItem(r_idx, COL_NOTE, note_item)

    table.resizeRowsToContents()
