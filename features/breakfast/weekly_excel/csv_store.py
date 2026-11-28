"""Modulo `features/breakfast/weekly_excel/csv_store.py` dedicato a CSV archivio / store (del modulo Report Colazioni)."""
from __future__ import annotations

import csv
import io
import logging
import os
from typing import List, Optional

from core.fs_atomic import atomic_write_text
from features.breakfast.domain import BreakfastDayReport
from features.breakfast.weekly_excel.sheet_layout import (
    BLANK_ROWS_BEFORE_TOTAL,
    DEFAULT_ROOM_SERVICE_PRICE,
    TOTAL_WEEKDAY_COLUMNS,
    WEEKDAYS_IT,
    build_default_weekly_grid,
    classify_day_row,
    get_weekday_column_indices,
)

logger = logging.getLogger(__name__)


def update_csv_file(
    cls,
    file_path: str,
    report: BreakfastDayReport,
    target_day: int,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: Optional[float] = None,
) -> tuple[bool, str]:
    """Aggiorna e sincronizza CSV file (`update_csv_file`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        target_day (int): Parametro relativo a destinazione / target giorno (`target_day`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if room_service_price is not None:
        eff_rs_price = max(0.0, float(room_service_price))
    else:
        try:
            from features.breakfast.config import get_breakfast_room_service_price

            eff_rs_price = max(0.0, float(get_breakfast_room_service_price()))
        except Exception:
            eff_rs_price = DEFAULT_ROOM_SERVICE_PRICE
    target_day_int = int(target_day) % 7
    col_room, col_pax, col_cost = get_weekday_column_indices(target_day_int)
    grid: List[List[str]] = []
    delimiter = ","

    has_existing_content = os.path.isfile(file_path) and os.path.getsize(file_path) > 0
    if has_existing_content:
        try:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as f:
                sample = f.read(2048)
                if ";" in sample and "," not in sample:
                    delimiter = ";"
                f.seek(0)
                reader = csv.reader(f, delimiter=delimiter)
                for row in reader:
                    grid.append(list(row))
        except Exception as exc:
            logger.warning("Could not read CSV file %s: %s", file_path, exc)
            return (
                False,
                f"Impossibile aprire il file CSV esistente '{os.path.basename(file_path)}' ({exc}). "
                "Il file non è stato modificato per proteggere i dati esistenti.",
            )

    if not grid:
        grid = build_default_weekly_grid(
            adult_price,
            child_price,
            box_price,
            num_rows=40,
            room_service_price=eff_rs_price,
        )

    while len(grid) < 40:
        grid.append(["" for _ in range(TOTAL_WEEKDAY_COLUMNS)])

    for row in grid:
        while len(row) < TOTAL_WEEKDAY_COLUMNS:
            row.append("")

    active_rooms = [r for r in report.rooms if r.has_active_breakfast]
    report_rs_rooms = [r for r in active_rooms if r.has_active_room_service]

    day_last_room_idx: dict[int, int] = {d: 3 for d in range(7)}
    day_had_total: set[int] = {target_day_int}
    for r in range(4, len(grid)):
        for d in range(7):
            c_r = d * 3
            kind = classify_day_row(grid[r][c_r], grid[r][c_r + 1], grid[r][c_r + 2])
            if d == target_day_int:
                continue
            if kind in ("total", "box"):
                if kind == "total":
                    day_had_total.add(d)
                grid[r][c_r] = ""
                grid[r][c_r + 1] = ""
                grid[r][c_r + 2] = ""
            elif kind == "room":
                day_last_room_idx[d] = max(day_last_room_idx[d], r)

    for r in range(4, len(grid)):
        grid[r][col_room] = ""
        grid[r][col_pax] = ""
        grid[r][col_cost] = ""

    needed_existing = [
        idx + 1 + BLANK_ROWS_BEFORE_TOTAL
        for d, idx in day_last_room_idx.items()
        if d != target_day_int and idx >= 4
    ]
    total_entries = len(active_rooms) + len(report_rs_rooms)
    total_row_idx = max([34, 4 + total_entries + BLANK_ROWS_BEFORE_TOTAL] + needed_existing)
    while len(grid) <= total_row_idx:
        grid.append(["" for _ in range(TOTAL_WEEKDAY_COLUMNS)])

    for idx, r_item in enumerate(active_rooms):
        r_idx = 4 + idx
        grid[r_idx][col_room] = str(r_item.room_number)
        adult_pax = r_item.adults_normal + r_item.free_count
        child_pax = r_item.children_normal
        if adult_pax > 0 and child_pax > 0 and r_item.box_count == 0:
            grid[r_idx][col_pax] = f"{adult_pax}+{child_pax}"
        else:
            grid[r_idx][col_pax] = str(r_item.total_pax_breakfast)
        cost_val = r_item.breakfast_only_cost(adult_price, child_price, box_price)
        grid[r_idx][col_cost] = str(int(cost_val) if cost_val.is_integer() else cost_val)

    for rs_idx, r_item in enumerate(report_rs_rooms):
        r_idx = 4 + len(active_rooms) + rs_idx
        grid[r_idx][col_room] = str(r_item.room_number)
        grid[r_idx][col_pax] = "R.S."
        rs_cost = r_item.effective_room_service_cost(eff_rs_price)
        grid[r_idx][col_cost] = str(int(rs_cost) if rs_cost.is_integer() else rs_cost)

    for d in range(7):
        if d == target_day_int or day_last_room_idx[d] >= 4 or d in day_had_total:
            c_cost_d = (d * 3) + 2
            c_let = chr(ord("A") + c_cost_d)
            grid[total_row_idx][c_cost_d] = f"=SUM({c_let}5:{c_let}{total_row_idx})"

    try:
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=delimiter)
        for row in grid:
            writer.writerow(row)
        with cls._file_operation_lock(file_path):
            atomic_write_text(file_path, buf.getvalue(), encoding="utf-8-sig")
    except PermissionError as exc:
        return False, str(exc)
    except Exception as exc:
        return False, f"Errore durante la scrittura del file CSV: {exc}"

    day_name = WEEKDAYS_IT[target_day_int].strip()
    return (
        True,
        f"File CSV '{os.path.basename(file_path)}' aggiornato: {len(active_rooms)} camere registrate per {day_name}.",
    )
