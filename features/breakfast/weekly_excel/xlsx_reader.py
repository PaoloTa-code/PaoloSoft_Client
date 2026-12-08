"""Modulo `features/breakfast/weekly_excel/xlsx_reader.py` dedicato a file Excel (.xlsx) lettore (del modulo Report Colazioni)."""
from __future__ import annotations

import logging
import os
from datetime import date
from typing import Any, Optional

# Il Thin Client delega ogni lettura .xlsx al microservizio `document` del Server.
openpyxl: Any = None
HAS_OPENPYXL = False

from features.breakfast.weekly_excel.sheet_layout import (
    DEFAULT_ROOM_SERVICE_PRICE,
    TOTAL_WEEKDAY_COLUMNS,
    WEEKDAYS_IT,
)

logger = logging.getLogger(__name__)


def _resolve_room_service_price(explicit: Optional[float] = None) -> float:
    """Individua e risolve camera servizio prezzo (`_resolve_room_service_price`) (del modulo Report Colazioni).

    Args:
        explicit (Optional[float]): Parametro relativo a esplicito (`explicit`).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    if explicit is not None:
        return max(0.0, float(explicit))
    try:
        from features.breakfast.config import get_breakfast_room_service_price

        return max(0.0, float(get_breakfast_room_service_price()))
    except Exception:
        return DEFAULT_ROOM_SERVICE_PRICE


def _grid_cell(rows: list[tuple[Any, ...]], r_idx: int, c_idx: int) -> Any:
    """Esegue l'operazione di griglia cella (`_grid_cell`) (del modulo Report Colazioni).

    Args:
        rows (list[tuple[Any, ...]]): Parametro relativo a righe (`rows`).
        r_idx (int): Valore numerico o indice per r idx (`r_idx`).
        c_idx (int): Valore numerico o indice per c idx (`c_idx`).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    if 1 <= r_idx <= len(rows):
        row_tup = rows[r_idx - 1]
        if 1 <= c_idx <= len(row_tup):
            return row_tup[c_idx - 1]
    return None


def _extract_grid_tariffs(
    cls,
    val_rows: list[tuple[Any, ...]],
    raw_rows: list[tuple[Any, ...]],
    rs_default: float,
) -> tuple[float, float, float, float]:
    """Analizza ed estrae griglia tariffs (`_extract_grid_tariffs`) (del modulo Report Colazioni).

    Args:
        val_rows (list[tuple[Any, ...]]): Parametro relativo a valore righe (`val_rows`).
        raw_rows (list[tuple[Any, ...]]): Parametro relativo a grezzo righe (`raw_rows`).
        rs_default (float): Parametro relativo a Room Service predefinito (`rs_default`).

    Returns:
        tuple[float, float, float, float]: Collezione degli elementi estratti o elaborati.
    """
    tariffs = {"adult": 12.0, "child": 6.0, "box": 6.0}
    for row_idx, attr in ((1, "adult"), (2, "child"), (3, "box")):
        p_val = _grid_cell(val_rows, row_idx, 2)
        if p_val is None:
            raw_p = _grid_cell(raw_rows, row_idx, 2)
            if isinstance(raw_p, (int, float)):
                p_val = raw_p
        parsed_p = cls._parse_cost_value(p_val)
        if parsed_p is not None:
            tariffs[attr] = parsed_p

    room_service_price = rs_default
    rs_hdr_lbl = str(_grid_cell(val_rows, 1, 4) or _grid_cell(raw_rows, 1, 4) or "").strip().lower()
    if rs_hdr_lbl and ("room" in rs_hdr_lbl or "r.s" in rs_hdr_lbl or rs_hdr_lbl == "rs"):
        rs_p_val = _grid_cell(val_rows, 1, 5)
        if rs_p_val is None:
            raw_rsp = _grid_cell(raw_rows, 1, 5)
            if isinstance(raw_rsp, (int, float)):
                rs_p_val = raw_rsp
        parsed_rsp = cls._parse_cost_value(rs_p_val)
        if parsed_rsp is not None:
            room_service_price = parsed_rsp

    return tariffs["adult"], tariffs["child"], tariffs["box"], room_service_price


def _scan_day_raw_rows(
    cls,
    val_rows: list[tuple[Any, ...]],
    raw_rows: list[tuple[Any, ...]],
    day_idx: int,
    max_scan: int,
) -> dict[str, Any]:
    """Elenca gli elementi relativi a giorno grezzo righe (`_scan_day_raw_rows`) (del modulo Report Colazioni).

    Args:
        val_rows (list[tuple[Any, ...]]): Parametro relativo a valore righe (`val_rows`).
        raw_rows (list[tuple[Any, ...]]): Parametro relativo a grezzo righe (`raw_rows`).
        day_idx (int): Valore numerico o indice per giorno idx (`day_idx`).
        max_scan (int): Parametro relativo a massimo scansione (`max_scan`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    col_r = (day_idx * 3) + 1
    col_p = (day_idx * 3) + 2
    col_c = (day_idx * 3) + 3

    raw_day_rows: list[dict[str, Any]] = []
    rs_note_rooms: list[str] = []
    box_row_rooms: list[str] = []
    box_row_count = 0
    detected_total_row: Optional[int] = None
    detected_box_row: Optional[int] = None
    max_row_found = 4
    has_any_entry = False

    for r in range(5, max_scan):
        rm_raw, px_raw, cs_raw = _grid_cell(raw_rows, r, col_r), _grid_cell(raw_rows, r, col_p), _grid_cell(raw_rows, r, col_c)
        rm_val, px_val, cs_val = _grid_cell(val_rows, r, col_r), _grid_cell(val_rows, r, col_p), _grid_cell(val_rows, r, col_c)

        kind_raw = cls._classify_day_row(rm_raw, px_raw, cs_raw)
        kind_val = cls._classify_day_row(rm_val, px_val, cs_val)
        if kind_raw == "empty" and kind_val == "empty":
            continue

        if kind_raw == "total" or kind_val == "total":
            if str(cs_raw or "").strip().upper().startswith(("=SUM", "=SOMMA", "=SUBTOTAL")):
                detected_total_row = max(detected_total_row or 0, r)
            px_note_src = px_val if px_val is not None else px_raw
            for n_rm in cls._extract_rs_rooms_from_note(px_note_src):
                if n_rm not in rs_note_rooms:
                    rs_note_rooms.append(n_rm)
            continue

        if kind_raw == "box" or kind_val == "box":
            detected_box_row = max(detected_box_row or 0, r)
            bx_source = px_val if px_val is not None else px_raw
            try:
                box_row_count = int(bx_source) if bx_source else box_row_count
            except (ValueError, TypeError):
                pass
            note_source = cs_val if cs_val is not None else cs_raw
            note_v = str(note_source or "").replace("Cam.", "").strip()
            if note_v and not note_v.startswith("="):
                box_row_rooms = [x.strip() for x in note_v.split(",") if x.strip()]
            continue

        if any(
            isinstance(rv, str) and rv.strip().startswith("=") and vv is None
            for rv, vv in ((rm_raw, rm_val), (px_raw, px_val), (cs_raw, cs_val))
        ):
            continue

        rs_info = cls._parse_room_service_row(rm_val, px_val)
        if rs_info is not None:
            c_num = cls._parse_cost_value(cs_val)
            if c_num is None:
                continue
            raw_day_rows.append(
                {
                    "type": "rs",
                    "row": r,
                    "room": rs_info["room"],
                    "explicit_pax": rs_info["explicit_pax"],
                    "cost": c_num,
                }
            )
            has_any_entry = True
            max_row_found = max(max_row_found, r)
            continue

        p_num = cls._parse_pax_value(px_val)
        c_num = cls._parse_cost_value(cs_val)
        if p_num is None or c_num is None:
            continue
        raw_day_rows.append(
            {
                "type": "regular",
                "row": r,
                "room": cls._format_cell_display(rm_val),
                "pax_display": cls._format_cell_display(px_val),
                "p_num": p_num,
                "cost": c_num,
            }
        )
        has_any_entry = True
        max_row_found = max(max_row_found, r)

    return {
        "raw_day_rows": raw_day_rows,
        "rs_note_rooms": rs_note_rooms,
        "box_row_rooms": box_row_rooms,
        "box_row_count": box_row_count,
        "detected_total_row": detected_total_row,
        "detected_box_row": detected_box_row,
        "max_row_found": max_row_found,
        "has_any_entry": has_any_entry,
    }


def _summarize_day_entries(
    cls,
    day_idx: int,
    scan: dict[str, Any],
    room_service_price: float,
) -> dict[str, Any]:
    """Esegue l'operazione di summarize giorno voci (`_summarize_day_entries`) (del modulo Report Colazioni).

    Args:
        day_idx (int): Valore numerico o indice per giorno idx (`day_idx`).
        scan (dict[str, Any]): Parametro relativo a scansione (`scan`).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    raw_day_rows = scan["raw_day_rows"]
    regular_room_keys = {
        cls._norm_room_key(item["room"])
        for item in raw_day_rows
        if item["type"] == "regular" and cls._norm_room_key(item["room"])
    }

    entries: list[dict[str, Any]] = []
    day_cost = 0.0
    day_pax = 0
    day_rs_cost = 0.0
    room_bb_count = 0
    room_bb_rooms: list[str] = []
    rs_rooms_list: list[str] = []
    rs_room_keys_seen: set[str] = set()
    has_any_entry = bool(scan["has_any_entry"])

    for item in raw_day_rows:
        if item["type"] == "regular":
            rm_str = item["room"]
            px_str = item["pax_display"]
            bb_in_row = cls._extract_box_count_from_pax(px_str)
            if bb_in_row > 0:
                room_bb_count += bb_in_row
                if rm_str and rm_str not in room_bb_rooms:
                    room_bb_rooms.append(rm_str)
            entries.append(
                {
                    "row": item["row"],
                    "room": rm_str,
                    "pax": px_str,
                    "cost": item["cost"],
                    "is_room_service": False,
                }
            )
            day_cost += item["cost"]
            day_pax += item["p_num"]
        else:
            rm_str = item["room"]
            rk = cls._norm_room_key(rm_str)
            if rk and rk in regular_room_keys:
                pax_add = 0
            elif item["explicit_pax"] is not None:
                pax_add = item["explicit_pax"]
            elif item["cost"] > 0:
                rs_denom = room_service_price if room_service_price > 0 else DEFAULT_ROOM_SERVICE_PRICE
                pax_add = max(1, int(round(item["cost"] / rs_denom)))
            else:
                pax_add = 0

            px_badge = f"{item['explicit_pax']} R.S." if item["explicit_pax"] else "R.S."
            entries.append(
                {
                    "row": item["row"],
                    "room": rm_str,
                    "pax": px_badge,
                    "cost": item["cost"],
                    "is_room_service": True,
                }
            )
            day_cost += item["cost"]
            day_rs_cost += item["cost"]
            day_pax += pax_add
            if rk and rk not in rs_room_keys_seen:
                rs_room_keys_seen.add(rk)
                rs_rooms_list.append(rm_str)

    for n_rm in scan["rs_note_rooms"]:
        nk = cls._norm_room_key(n_rm)
        if nk and nk not in rs_room_keys_seen:
            rs_room_keys_seen.add(nk)
            rs_rooms_list.append(n_rm)
            has_any_entry = True

    bb_count = room_bb_count if room_bb_count > 0 else scan["box_row_count"]
    bb_rooms = room_bb_rooms if room_bb_count > 0 else scan["box_row_rooms"]
    return {
        "day_info": {
            "day_idx": day_idx,
            "name": WEEKDAYS_IT[day_idx].strip(),
            "entries": entries,
            "day_total_cost": round(day_cost, 2),
            "day_total_pax": day_pax,
            "boxes_count": bb_count,
            "box_rooms": ", ".join(bb_rooms),
            "rs_count": len(rs_rooms_list),
            "rs_cost": round(day_rs_cost, 2),
            "rs_rooms": ", ".join(rs_rooms_list),
        },
        "day_cost": day_cost,
        "day_pax": day_pax,
        "day_rs_cost": day_rs_cost,
        "rs_rooms_count": len(rs_rooms_list),
        "has_any_entry": has_any_entry,
    }


def parse_weekly_grid_from_sheets(
    cls,
    ws_val: Any,
    ws_raw: Any,
    *,
    sheet_title: str = "",
    clean_path: str = "",
    default_rs_price: Optional[float] = None,
) -> dict:
    """Analizza ed estrae settimanale griglia da fogli Excel (`parse_weekly_grid_from_sheets`) (del modulo Report Colazioni).

    Args:
        ws_val (Any): Parametro relativo a foglio Excel valore (`ws_val`).
        ws_raw (Any): Parametro relativo a foglio Excel grezzo (`ws_raw`).
        sheet_title (str): Stringa o testo per foglio Excel titolo (`sheet_title`).
        clean_path (str): Percorso sul filesystem per pulizia percorso (`clean_path`).
        default_rs_price (Optional[float]): Importo o valore economico per predefinito Room Service prezzo (`default_rs_price`).

    Returns:
        dict: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    rs_default = _resolve_room_service_price(default_rs_price)
    empty_res = {
        "adult_price": 12.0,
        "child_price": 6.0,
        "box_price": 6.0,
        "room_service_price": rs_default,
        "days": [],
        "week_total_cost": 0.0,
        "week_total_pax": 0,
        "week_rs_cost": 0.0,
        "week_rs_rooms_count": 0,
        "max_row_index": 0,
        "has_data": False,
    }
    try:
        val_rows = list(ws_val.iter_rows(min_row=1, max_col=TOTAL_WEEKDAY_COLUMNS, values_only=True))
        raw_rows = list(ws_raw.iter_rows(min_row=1, max_col=TOTAL_WEEKDAY_COLUMNS, values_only=True))
    except Exception as exc:
        logger.warning("Could not iterate sheet rows %s (%s): %s", sheet_title, clean_path, exc)
        return empty_res

    try:
        adult_price, child_price, box_price, room_service_price = _extract_grid_tariffs(
            cls, val_rows, raw_rows, rs_default
        )
        detected_total_row: Optional[int] = None
        detected_box_row: Optional[int] = None
        max_scan = max(len(raw_rows), len(val_rows)) + 1

        days_data: list[dict[str, Any]] = []
        max_row_found = 4
        week_total_cost = 0.0
        week_total_pax = 0
        week_rs_cost = 0.0
        week_rs_rooms_count = 0
        has_any_entry = False

        for day_idx in range(7):
            scan = _scan_day_raw_rows(cls, val_rows, raw_rows, day_idx, max_scan)
            if scan["detected_total_row"]:
                detected_total_row = max(detected_total_row or 0, scan["detected_total_row"])
            if scan["detected_box_row"]:
                detected_box_row = max(detected_box_row or 0, scan["detected_box_row"])
            max_row_found = max(max_row_found, scan["max_row_found"])

            summary = _summarize_day_entries(cls, day_idx, scan, room_service_price)
            days_data.append(summary["day_info"])
            week_total_cost += summary["day_cost"]
            week_total_pax += summary["day_pax"]
            week_rs_cost += summary["day_rs_cost"]
            week_rs_rooms_count += summary["rs_rooms_count"]
            has_any_entry = has_any_entry or summary["has_any_entry"]

        limit_row = detected_total_row if detected_total_row is not None else max(max_row_found + 1, 35)
        return {
            "adult_price": adult_price,
            "child_price": child_price,
            "box_price": box_price,
            "room_service_price": room_service_price,
            "sheet_name": sheet_title,
            "days": days_data,
            "week_total_cost": round(week_total_cost, 2),
            "week_total_pax": week_total_pax,
            "week_rs_cost": round(week_rs_cost, 2),
            "week_rs_rooms_count": week_rs_rooms_count,
            "max_row_index": max_row_found,
            "total_row": limit_row,
            "box_row": detected_box_row,
            "has_data": has_any_entry,
        }
    except Exception as exc:
        logger.warning("Failed parsing weekly Excel grid %s: %s", clean_path, exc)
        return empty_res


def read_weekly_grid_data(
    cls,
    file_path: str,
    sheet_name: Optional[str] = None,
    sunday_date: Optional[date] = None,
) -> dict:
    """Recupera e restituisce settimanale griglia dati (`read_weekly_grid_data`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        sheet_name (Optional[str]): Stringa o testo per foglio Excel nome (`sheet_name`).
        sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.

    Returns:
        dict: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    default_rs_price = _resolve_room_service_price()
    empty_res = {
        "adult_price": 12.0,
        "child_price": 6.0,
        "box_price": 6.0,
        "room_service_price": default_rs_price,
        "days": [],
        "week_total_cost": 0.0,
        "week_total_pax": 0,
        "week_rs_cost": 0.0,
        "week_rs_rooms_count": 0,
        "max_row_index": 0,
        "has_data": False,
    }
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    if not os.path.isfile(clean_path) or not HAS_OPENPYXL or not clean_path.lower().endswith(".xlsx"):
        return empty_res

    wb_val = None
    wb_raw = None
    try:
        wb_val = openpyxl.load_workbook(clean_path, read_only=True, data_only=True)
        wb_raw = openpyxl.load_workbook(clean_path, read_only=True, data_only=False)

        explicit_sheet = bool(sheet_name) or (sunday_date is not None)
        target_title: Optional[str] = None if explicit_sheet else wb_val.active.title
        if sheet_name:
            target_key = cls._normalize_sheet_key(sheet_name)
            target_title = next((s for s in wb_val.sheetnames if cls._normalize_sheet_key(s) == target_key), None)
        elif sunday_date is not None:
            cand_key = cls._normalize_sheet_key(cls.format_weekly_sheet_name(sunday_date))
            target_title = next((s for s in wb_val.sheetnames if cls._normalize_sheet_key(s) == cand_key), None)

        if not target_title or target_title not in wb_val.sheetnames or target_title not in wb_raw.sheetnames:
            return empty_res

        return parse_weekly_grid_from_sheets(
            cls,
            wb_val[target_title],
            wb_raw[target_title],
            sheet_title=target_title,
            clean_path=clean_path,
            default_rs_price=default_rs_price,
        )
    except Exception as exc:
        logger.warning("Could not read Excel file %s for weekly grid: %s", clean_path, exc)
        return empty_res
    finally:
        for wb in (wb_val, wb_raw):
            if wb is not None:
                try:
                    wb.close()
                except Exception:
                    pass


def has_previous_week_data(
    cls,
    file_path: str,
    target_service_date: Optional[date] = None,
) -> bool:
    """Verifica la condizione relativa a precedente settimana dati (`has_previous_week_data`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        target_service_date (Optional[date]): Data o timestamp di riferimento per destinazione / target servizio data (`target_service_date`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    if (
        target_service_date is not None
        and os.path.isfile(clean_path)
        and HAS_OPENPYXL
        and clean_path.lower().endswith(".xlsx")
    ):
        desired_key = cls._normalize_sheet_key(cls.format_weekly_sheet_name(target_service_date))
        try:
            wb = openpyxl.load_workbook(clean_path, read_only=True, data_only=True)
            sheet_keys = [cls._normalize_sheet_key(s) for s in wb.sheetnames]
            wb.close()
        except Exception:
            sheet_keys = []
        if desired_key not in sheet_keys:
            return bool(cls.read_weekly_grid_data(clean_path).get("has_data"))

    target_sheet = cls.format_weekly_sheet_name(target_service_date) if target_service_date is not None else None
    data = cls.read_weekly_grid_data(clean_path, sheet_name=target_sheet)
    if not data.get("has_data"):
        return False
    return any(d.get("day_idx", 0) > 0 and d.get("entries") for d in data.get("days", []))
