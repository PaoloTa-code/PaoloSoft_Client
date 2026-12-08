"""Modulo `features/breakfast/weekly_excel/xlsx_store.py` dedicato a file Excel (.xlsx) archivio / store (del modulo Report Colazioni)."""
from __future__ import annotations

import logging
import os
import shutil
import sys
from datetime import date
from typing import Any, Optional

# Il Thin Client delega ogni scrittura .xlsx al microservizio `document` del Server.
openpyxl: Any = None
Alignment: Any = None
Font: Any = None
PatternFill: Any = None
get_column_letter: Any = None
HAS_OPENPYXL = False

from core.paths import app_dir as _default_app_dir, resource_path
from features.breakfast.domain import BreakfastDayReport
from features.breakfast.weekly_excel.locks import ensure_excel_parent_dir
from features.breakfast.weekly_excel.sheet_layout import (
    BLANK_ROWS_BEFORE_TOTAL,
    CURRENCY_FORMAT,
    DEFAULT_ROOM_SERVICE_PRICE,
    WEEKDAYS_IT,
)
from features.breakfast.weekly_excel.xlsx_normalizer import normalize_weekly_workbook  # noqa: F401
from features.breakfast.weekly_excel.xlsx_reader import (  # noqa: F401
    has_previous_week_data,
    parse_weekly_grid_from_sheets,
    read_weekly_grid_data,
)

logger = logging.getLogger(__name__)


def _facade_app_dir():
    """Esegue l'operazione di facciata applicazione directory (`_facade_app_dir`) (del modulo Report Colazioni).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    mod = sys.modules.get("features.breakfast.excel_manager")
    if mod is not None and hasattr(mod, "app_dir"):
        return mod.app_dir()
    return _default_app_dir()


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


def _open_or_create_target_workbook(
    cls,
    file_path: str,
    report: BreakfastDayReport,
    adult_price: float,
    child_price: float,
    box_price: float,
    eff_rs_price: float,
) -> tuple[Any, Optional[str]]:
    """Avvia, configura o prepara oppure creazione destinazione / target cartella di lavoro Excel (`_open_or_create_target_workbook`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        eff_rs_price (float): Importo o valore economico per eff Room Service prezzo (`eff_rs_price`).

    Returns:
        tuple[Any, Optional[str]]: Collezione degli elementi estratti o elaborati.
    """
    wb = None
    if os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
        try:
            wb = openpyxl.load_workbook(file_path)
        except PermissionError:
            return None, (
                f"Impossibile accedere al file Excel '{os.path.basename(file_path)}': "
                "il file risulta aperto in Microsoft Excel. Chiudi il file in Excel e premi Riprova."
            )
        except Exception as exc:
            logger.warning("Could not open existing Excel file %s: %s", file_path, exc)
            return None, (
                f"Impossibile aprire il file Excel esistente '{os.path.basename(file_path)}' ({exc}). "
                "Il file non è stato modificato per proteggere i dati esistenti."
            )

    if wb is None:
        tpl_path = resource_path("resources/template_colazioni.xlsx")
        if os.path.isfile(tpl_path):
            try:
                wb = openpyxl.load_workbook(tpl_path)
                tpl_ws = wb["Foglio1"] if "Foglio1" in wb.sheetnames else wb.active
                tpl_scan = max(getattr(tpl_ws, "max_row", 40) + 1, 40)
                tpl_merged_idx = cls._build_merged_range_index(tpl_ws)
                tpl_empty_fill = PatternFill(fill_type=None)
                tpl_default_align = Alignment(horizontal="center", shrink_to_fit=False)
                for r in range(5, tpl_scan):
                    for d in range(7):
                        cls._clear_day_cell_block(
                            tpl_ws,
                            r,
                            (d * 3) + 1,
                            merged_index=tpl_merged_idx,
                            empty_fill=tpl_empty_fill,
                            default_align=tpl_default_align,
                        )
            except Exception as exc:
                logger.warning("Could not load breakfast template %s: %s", tpl_path, exc)
                wb = None

        if wb is None:
            sheet_title = (
                cls.format_weekly_sheet_name(report.service_date)
                if getattr(report, "service_date", None) is not None
                else "Foglio1"
            )
            wb = cls._create_fresh_workbook(
                adult_price,
                child_price,
                box_price,
                sheet_title=sheet_title,
                room_service_price=eff_rs_price,
            )
    return wb, None


def _collect_target_day_manual_rows(
    cls,
    ws: Any,
    target_day_int: int,
    max_scan: int,
    active_rooms: list[Any],
    active_room_keys: set[str],
    room_only_keys: set[str],
    report_rs_room_keys: set[str],
    explicit_extra_rows: Optional[list[dict[str, Any]]],
    day_total_box_rows: dict[int, list[int]],
    day_total_rs_note: dict[int, str],
    banner_rows: set[int],
) -> tuple[list[dict[str, Any]], int, list[str]]:
    """Analizza ed estrae destinazione / target giorno manuale righe (`_collect_target_day_manual_rows`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        target_day_int (int): Parametro relativo a destinazione / target giorno intero (`target_day_int`).
        max_scan (int): Parametro relativo a massimo scansione (`max_scan`).
        active_rooms (list[Any]): Parametro relativo a attivo camere (`active_rooms`).
        active_room_keys (set[str]): Parametro relativo a attivo camera chiavi (`active_room_keys`).
        room_only_keys (set[str]): Parametro relativo a camera esclusivamente chiavi (`room_only_keys`).
        report_rs_room_keys (set[str]): Parametro relativo a report Room Service camera chiavi (`report_rs_room_keys`).
        explicit_extra_rows (Optional[list[dict[str, Any]]]): Parametro relativo a esplicito aggiuntivo righe (`explicit_extra_rows`).
        day_total_box_rows (dict[int, list[int]]): Parametro relativo a giorno totale Breakfast Box righe (`day_total_box_rows`).
        day_total_rs_note (dict[int, str]): Stringa o testo per giorno totale Room Service nota (`day_total_rs_note`).
        banner_rows (set[int]): Parametro relativo a banner righe (`banner_rows`).

    Returns:
        tuple[list[dict[str, Any]], int, list[str]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    c_r, c_p, c_c = (target_day_int * 3) + 1, (target_day_int * 3) + 2, (target_day_int * 3) + 3
    raw_target_rooms: list[dict[str, Any]] = []
    seen_room = False
    seen_empty_after_room = False
    day_has_pms_marker = False
    day_had_formula_total = False

    for r in range(5, max_scan):
        cell_r, cell_p, cell_c = ws.cell(r, c_r), ws.cell(r, c_p), ws.cell(r, c_c)
        rm_v, px_v, cs_v = cell_r.value, cell_p.value, cell_c.value
        kind = cls._classify_day_row(rm_v, px_v, cs_v)
        if kind == "empty":
            if seen_room:
                seen_empty_after_room = True
            continue
        if kind in ("total", "box"):
            day_total_box_rows[target_day_int].append(r)
            banner_rows.add(r)
            if kind == "total":
                if str(cs_v or "").strip().upper().startswith(("=SUM", "=SOMMA", "=SUBTOTAL")):
                    day_had_formula_total = True
                if px_v is not None and cls._extract_rs_rooms_from_note(px_v):
                    day_total_rs_note[target_day_int] = str(px_v).strip()
            continue

        is_pms_marked = bool(getattr(cell_r.alignment, "shrink_to_fit", False))
        if is_pms_marked:
            day_has_pms_marker = True
        raw_target_rooms.append(
            {
                "room": rm_v,
                "pax": px_v,
                "cost": cs_v,
                "cost_format": cell_c.number_format,
                "font_color": cls._safe_font_rgb(cell_r) or cls._safe_font_rgb(cell_c),
                "is_pms_marked": is_pms_marked,
                "is_rs": cls._parse_room_service_row(rm_v, px_v) is not None,
                "after_gap": seen_empty_after_room,
            }
        )
        seen_room = True

    preserved_manual_rows: list[dict[str, Any]] = []
    if explicit_extra_rows is not None:
        for ext in explicit_extra_rows:
            preserved_manual_rows.append(
                {
                    "room": ext.get("room"),
                    "pax": ext.get("pax"),
                    "cost": ext.get("cost"),
                    "cost_format": ext.get("cost_format") or CURRENCY_FORMAT,
                    "font_color": ext.get("font_color"),
                    "is_pms_marked": False,
                    "is_rs": bool(ext.get("is_rs", False)),
                    "after_gap": False,
                }
            )
    else:
        for item in raw_target_rooms:
            rm_key = cls._norm_room_key(item["room"])
            is_ro_override = bool(rm_key and rm_key in room_only_keys and rm_key not in active_room_keys)
            if item["is_rs"]:
                rs_parsed = cls._parse_room_service_row(item["room"], item["pax"])
                rs_rk = cls._norm_room_key(rs_parsed["room"]) if rs_parsed else cls._norm_room_key(item["room"])
                if (not item["is_pms_marked"]) and (not rs_rk or rs_rk not in report_rs_room_keys):
                    preserved_manual_rows.append(item)
                continue
            if day_has_pms_marker:
                is_manual = (not item["is_pms_marked"]) or is_ro_override
            else:
                is_manual = (
                    (not day_had_formula_total)
                    or item["after_gap"]
                    or is_ro_override
                    or not str(item["room"] or "").strip().isdigit()
                )
            if is_manual and (not rm_key or rm_key not in active_room_keys):
                preserved_manual_rows.append(item)

    box_cnt = sum(r.box_count for r in active_rooms)
    box_rooms = [str(r.room_number) for r in active_rooms if r.box_count > 0]
    for m_item in preserved_manual_rows:
        m_bb = cls._extract_box_count_from_pax(str(m_item["pax"] or "").strip())
        if m_bb > 0:
            box_cnt += m_bb
            m_rm_str = cls._format_cell_display(m_item["room"])
            if m_rm_str and m_rm_str not in box_rooms:
                box_rooms.append(m_rm_str)
    return preserved_manual_rows, box_cnt, box_rooms


def _write_target_day_rows(
    cls,
    ws: Any,
    target_day_int: int,
    active_rooms: list[Any],
    report_rs_rooms: list[Any],
    preserved_manual_rows: list[dict[str, Any]],
    total_row: int,
    adult_price: float,
    child_price: float,
    box_price: float,
    eff_rs_price: float,
) -> None:
    """Salva in modo persistente destinazione / target giorno righe (`_write_target_day_rows`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        target_day_int (int): Parametro relativo a destinazione / target giorno intero (`target_day_int`).
        active_rooms (list[Any]): Parametro relativo a attivo camere (`active_rooms`).
        report_rs_rooms (list[Any]): Parametro relativo a report Room Service camere (`report_rs_rooms`).
        preserved_manual_rows (list[dict[str, Any]]): Parametro relativo a preserved manuale righe (`preserved_manual_rows`).
        total_row (int): Parametro relativo a totale riga (`total_row`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        eff_rs_price (float): Importo o valore economico per eff Room Service prezzo (`eff_rs_price`).
    """
    font_data = Font(name="Calibri", size=11, bold=False)
    font_box_data = Font(name="Calibri", size=11, bold=True, color="B45309")
    font_rs_data = Font(name="Calibri", size=11, bold=False, color="9D174D")
    align_right = Alignment(horizontal="right")
    align_center = Alignment(horizontal="center")
    align_pms_room = Alignment(horizontal="center", shrink_to_fit=True)
    align_manual_room = Alignment(horizontal="center", shrink_to_fit=False)

    col_room, col_pax, col_cost = (target_day_int * 3) + 1, (target_day_int * 3) + 2, (target_day_int * 3) + 3

    for idx, r_item in enumerate(active_rooms):
        r_idx = 5 + idx
        raw_room = (r_item.room_number or "").strip()
        c_rm = ws.cell(r_idx, col_room, value=int(raw_room) if raw_room.isdigit() else raw_room)
        c_rm.font, c_rm.alignment = font_data, align_pms_room

        adult_pax = r_item.adults_normal + r_item.free_count
        child_pax = r_item.children_normal
        if r_item.box_count > 0:
            if adult_pax == 0 and child_pax == 0:
                pax_val: Any = f"{r_item.box_count} bb" if r_item.box_count > 1 else "bb"
            elif adult_pax > 0 and child_pax > 0:
                pax_val = f"{adult_pax}+{child_pax}+{r_item.box_count} bb"
            else:
                pax_val = f"{adult_pax + child_pax}+{r_item.box_count} bb"
            c_px = ws.cell(r_idx, col_pax, value=pax_val)
            c_px.font = font_box_data
        else:
            pax_val = f"{adult_pax}+{child_pax}" if (adult_pax > 0 and child_pax > 0) else r_item.total_pax_breakfast
            c_px = ws.cell(r_idx, col_pax, value=pax_val)
            c_px.font = font_data
        c_px.alignment = align_right

        c_cst = ws.cell(r_idx, col_cost, value=r_item.breakfast_only_cost(adult_price, child_price, box_price))
        c_cst.font, c_cst.alignment, c_cst.number_format = font_data, align_center, CURRENCY_FORMAT

    for rs_idx, r_item in enumerate(report_rs_rooms):
        r_idx = 5 + len(active_rooms) + rs_idx
        raw_room = (r_item.room_number or "").strip()
        c_rm = ws.cell(r_idx, col_room, value=int(raw_room) if raw_room.isdigit() else raw_room)
        c_rm.font, c_rm.alignment = font_rs_data, align_pms_room
        c_px = ws.cell(r_idx, col_pax, value="R.S.")
        c_px.font, c_px.alignment = font_rs_data, align_right
        c_cst = ws.cell(r_idx, col_cost, value=r_item.effective_room_service_cost(eff_rs_price))
        c_cst.font, c_cst.alignment, c_cst.number_format = font_rs_data, align_center, CURRENCY_FORMAT

    for m_idx, m_item in enumerate(preserved_manual_rows):
        r_idx = 5 + len(active_rooms) + len(report_rs_rooms) + m_idx
        custom_color = m_item.get("font_color")
        m_font = Font(name="Calibri", size=11, bold=False, color=custom_color) if custom_color else font_data
        c_rm = ws.cell(r_idx, col_room, value=m_item["room"])
        c_rm.font, c_rm.alignment = m_font, align_manual_room

        m_bb = cls._extract_box_count_from_pax(str(m_item["pax"] or "").strip())
        c_px = ws.cell(r_idx, col_pax, value=m_item["pax"])
        if m_bb > 0:
            c_px.font = font_box_data
        elif m_item.get("is_rs"):
            c_px.font = Font(name="Calibri", size=11, bold=False, color=custom_color or "9D174D")
        else:
            c_px.font = m_font
        c_px.alignment = align_right

        c_cst = ws.cell(r_idx, col_cost, value=m_item["cost"])
        c_cst.font, c_cst.alignment = m_font, align_center
        c_cst.number_format = m_item.get("cost_format") or CURRENCY_FORMAT

    first_blank_row = 5 + len(active_rooms) + len(report_rs_rooms) + len(preserved_manual_rows)
    for r_blank in range(first_blank_row, total_row):
        b_rm = ws.cell(r_blank, col_room, value=None)
        b_rm.font, b_rm.alignment = font_data, align_manual_room
        b_px = ws.cell(r_blank, col_pax, value=None)
        b_px.font, b_px.alignment = font_data, align_right
        b_cst = ws.cell(r_blank, col_cost, value=None)
        b_cst.font, b_cst.alignment, b_cst.number_format = font_data, align_center, CURRENCY_FORMAT


def _write_total_and_box_banners(
    ws: Any,
    total_row: int,
    box_row: int,
    day_box_counts: dict[int, int],
    day_box_rooms: dict[int, list[str]],
    day_total_rs_note: dict[int, str],
) -> None:
    """Salva in modo persistente totale e Breakfast Box banners (`_write_total_and_box_banners`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        total_row (int): Parametro relativo a totale riga (`total_row`).
        box_row (int): Parametro relativo a Breakfast Box riga (`box_row`).
        day_box_counts (dict[int, int]): Parametro relativo a giorno Breakfast Box conteggi (`day_box_counts`).
        day_box_rooms (dict[int, list[str]]): Parametro relativo a giorno Breakfast Box camere (`day_box_rooms`).
        day_total_rs_note (dict[int, str]): Stringa o testo per giorno totale Room Service nota (`day_total_rs_note`).
    """
    font_header = Font(name="Calibri", size=11, bold=True)
    font_box_header = Font(name="Calibri", size=11, bold=True, color="92400E")
    align_right = Alignment(horizontal="right")
    align_center = Alignment(horizontal="center")
    fill_total = PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid")
    fill_box = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

    for d in range(7):
        c_d_r, c_d_p, c_d_c = (d * 3) + 1, (d * 3) + 2, (d * 3) + 3
        cost_letter = get_column_letter(c_d_c)

        sum_cell = ws.cell(total_row, c_d_c, value=f"=SUM({cost_letter}5:{cost_letter}{total_row - 1})")
        sum_cell.number_format = CURRENCY_FORMAT
        sum_cell.font, sum_cell.alignment, sum_cell.fill = font_header, align_center, fill_total
        ws.cell(total_row, c_d_r).fill = fill_total
        c_tot_pax = ws.cell(total_row, c_d_p)
        c_tot_pax.fill = fill_total
        if d in day_total_rs_note:
            c_tot_pax.value = day_total_rs_note[d]
            c_tot_pax.alignment = align_right

        b_cnt = day_box_counts.get(d, 0)
        b_rms = day_box_rooms.get(d, [])
        if b_cnt > 0:
            c_bx_lbl = ws.cell(box_row, c_d_r, value="BOX")
            c_bx_lbl.font, c_bx_lbl.alignment, c_bx_lbl.fill = font_box_header, align_center, fill_box
            c_bx_cnt = ws.cell(box_row, c_d_p, value=b_cnt)
            c_bx_cnt.font, c_bx_cnt.alignment, c_bx_cnt.fill = font_box_header, align_center, fill_box
            rms_str = ", ".join(sorted(b_rms, key=lambda x: (len(x), x)))
            c_bx_note = ws.cell(box_row, c_d_c, value=f"Cam. {rms_str}")
            c_bx_note.font = Font(name="Calibri", size=10, bold=True, color="92400E")
            c_bx_note.alignment = Alignment(horizontal="left")
            c_bx_note.fill = fill_box
        else:
            for col in (c_d_r, c_d_p, c_d_c):
                ws.cell(box_row, col).value = None
                ws.cell(box_row, col).fill = PatternFill(fill_type=None)


def update_xlsx_file(
    cls,
    file_path: str,
    report: BreakfastDayReport,
    target_day: int,
    adult_price: float,
    child_price: float,
    box_price: float,
    ignore_orphan_office_locks: bool = False,
    explicit_extra_rows: Optional[list[dict[str, Any]]] = None,
    room_service_price: Optional[float] = None,
) -> tuple[bool, str]:
    """Aggiorna e sincronizza file Excel (.xlsx) file (`update_xlsx_file`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        target_day (int): Parametro relativo a destinazione / target giorno (`target_day`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
        explicit_extra_rows (Optional[list[dict[str, Any]]]): Parametro relativo a esplicito aggiuntivo righe (`explicit_extra_rows`).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if not HAS_OPENPYXL:
        return False, "Libreria 'openpyxl' non disponibile per la gestione dei file Excel (.xlsx)."

    eff_rs_price = _resolve_room_service_price(room_service_price)
    ok_dir, dir_err = ensure_excel_parent_dir(file_path)
    if not ok_dir:
        return False, dir_err

    try:
        lock_ctx = cls._file_operation_lock(file_path, ignore_orphan_office_locks=ignore_orphan_office_locks)
        lock_ctx.__enter__()
    except PermissionError as exc:
        return False, str(exc)

    try:
        wb, open_err = _open_or_create_target_workbook(
            cls, file_path, report, adult_price, child_price, box_price, eff_rs_price
        )
        if open_err is not None:
            return False, open_err

        target_day_int = int(target_day) % 7
        ws = cls._resolve_target_worksheet(
            wb=wb,
            service_date=getattr(report, "service_date", None),
            target_day_int=target_day_int,
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            room_service_price=eff_rs_price,
        )

        existing_d1 = str(ws.cell(1, 4).value or "").strip().lower()
        if not existing_d1 or "room" in existing_d1 or "r.s" in existing_d1 or existing_d1 == "rs":
            hdr_font = Font(name="Calibri", size=11, bold=False)
            ws.cell(1, 4, value="room service").font = hdr_font
            c_rs_val = ws.cell(1, 5, value=eff_rs_price)
            c_rs_val.font, c_rs_val.alignment, c_rs_val.number_format = (
                hdr_font,
                Alignment(horizontal="right"),
                CURRENCY_FORMAT,
            )

        active_rooms = [r for r in report.rooms if r.has_active_breakfast]
        report_rs_rooms = [r for r in active_rooms if r.has_active_room_service]
        report_rs_room_keys = {cls._norm_room_key(r.room_number) for r in report_rs_rooms if cls._norm_room_key(r.room_number)}
        active_room_keys = {cls._norm_room_key(r.room_number) for r in active_rooms if cls._norm_room_key(r.room_number)}
        room_only_keys = {
            cls._norm_room_key(r.room_number)
            for r in report.rooms
            if not r.has_active_breakfast and cls._norm_room_key(r.room_number)
        }

        old_max_row = getattr(ws, "max_row", 4) or 4
        max_scan = max(old_max_row + 1, 5)
        day_total_box_rows: dict[int, list[int]] = {d: [] for d in range(7)}
        day_last_room_row: dict[int, int] = {d: 4 for d in range(7)}
        day_box_counts: dict[int, int] = {d: 0 for d in range(7)}
        day_box_rooms: dict[int, list[str]] = {d: [] for d in range(7)}
        day_total_rs_note: dict[int, str] = {}
        banner_rows: set[int] = set()

        preserved_manual_rows, t_box_cnt, t_box_rms = _collect_target_day_manual_rows(
            cls,
            ws,
            target_day_int,
            max_scan,
            active_rooms,
            active_room_keys,
            room_only_keys,
            report_rs_room_keys,
            explicit_extra_rows,
            day_total_box_rows,
            day_total_rs_note,
            banner_rows,
        )
        day_box_counts[target_day_int] = t_box_cnt
        day_box_rooms[target_day_int] = t_box_rms

        for d in range(7):
            if d == target_day_int:
                continue
            c_r, c_p, c_c = (d * 3) + 1, (d * 3) + 2, (d * 3) + 3
            room_bb_cnt, room_bb_rms, old_box_cnt, old_box_rms = 0, [], 0, []
            for r in range(5, max_scan):
                rm_v, px_v, cs_v = ws.cell(r, c_r).value, ws.cell(r, c_p).value, ws.cell(r, c_c).value
                kind = cls._classify_day_row(rm_v, px_v, cs_v)
                if kind == "empty":
                    continue
                if kind == "box":
                    day_total_box_rows[d].append(r)
                    banner_rows.add(r)
                    try:
                        old_box_cnt = int(px_v) if px_v else old_box_cnt
                    except (ValueError, TypeError):
                        pass
                    note_v = str(cs_v or "").replace("Cam.", "").strip()
                    if note_v:
                        old_box_rms = [x.strip() for x in note_v.split(",") if x.strip()]
                    continue
                if kind == "total":
                    day_total_box_rows[d].append(r)
                    if str(cs_v or "").strip().upper().startswith(("=SUM", "=SOMMA", "=SUBTOTAL")):
                        banner_rows.add(r)
                    if px_v is not None and cls._extract_rs_rooms_from_note(px_v):
                        day_total_rs_note[d] = str(px_v).strip()
                    continue
                day_last_room_row[d] = max(day_last_room_row[d], r)
                bb_in_row = cls._extract_box_count_from_pax(str(px_v or "").strip())
                if bb_in_row > 0:
                    room_bb_cnt += bb_in_row
                    rm_key = str(rm_v).strip() if rm_v is not None else ""
                    if rm_key and rm_key not in room_bb_rms:
                        room_bb_rms.append(rm_key)
            day_box_counts[d] = room_bb_cnt if room_bb_cnt > 0 else old_box_cnt
            day_box_rooms[d] = room_bb_rms if room_bb_cnt > 0 else old_box_rms

        needed_existing = [
            last_r + 1 + BLANK_ROWS_BEFORE_TOTAL
            for d_idx, last_r in day_last_room_row.items()
            if d_idx != target_day_int and last_r >= 5
        ]
        needed_target = 5 + len(active_rooms) + len(report_rs_rooms) + len(preserved_manual_rows) + BLANK_ROWS_BEFORE_TOTAL
        total_row = max([15, needed_target] + needed_existing)
        box_row = total_row + 1

        end_clear = max(max(banner_rows, default=4) + 1, box_row + 1, old_max_row + 1)
        ws_merged_idx = cls._build_merged_range_index(ws)
        clr_empty_fill = PatternFill(fill_type=None)
        clr_default_align = Alignment(horizontal="center", shrink_to_fit=False)
        for d in range(7):
            c_r, c_p, c_c = (d * 3) + 1, (d * 3) + 2, (d * 3) + 3
            rows_to_clear = range(5, end_clear) if d == target_day_int else day_total_box_rows[d]
            for r in rows_to_clear:
                cls._clear_day_cell_block(
                    ws, r, c_r, merged_index=ws_merged_idx, empty_fill=clr_empty_fill, default_align=clr_default_align
                )
            if d != target_day_int:
                for r in banner_rows:
                    if r not in (total_row, box_row) and cls._classify_day_row(
                        ws.cell(r, c_r).value, ws.cell(r, c_p).value, ws.cell(r, c_c).value
                    ) == "empty":
                        cls._clear_day_cell_block(
                            ws, r, c_r, merged_index=ws_merged_idx, empty_fill=clr_empty_fill, default_align=clr_default_align
                        )

        _write_target_day_rows(
            cls,
            ws,
            target_day_int,
            active_rooms,
            report_rs_rooms,
            preserved_manual_rows,
            total_row,
            adult_price,
            child_price,
            box_price,
            eff_rs_price,
        )
        _write_total_and_box_banners(ws, total_row, box_row, day_box_counts, day_box_rooms, day_total_rs_note)

        ok_save, save_msg = cls._atomic_save_workbook(
            wb, file_path, ignore_orphan_office_locks=ignore_orphan_office_locks
        )
        if not ok_save:
            return False, save_msg

        day_name = WEEKDAYS_IT[target_day_int].strip()
        manual_note = f" ({len(preserved_manual_rows)} righe manuali preservate)" if preserved_manual_rows else ""
        return (
            True,
            f"File Excel '{os.path.basename(file_path)}' (foglio '{ws.title}') aggiornato con successo: "
            f"{len(active_rooms)} camere registrate per {day_name}{manual_note}.",
        )
    finally:
        lock_ctx.__exit__(None, None, None)


def archive_weekly_file(
    file_path: str,
    sunday_date: Optional[date] = None,
    archive_dir: Optional[str] = None,
) -> tuple[bool, str]:
    """Esegue l'operazione di archivio settimanale file (`archive_weekly_file`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
        archive_dir (Optional[str]): Percorso della directory per archivio directory (`archive_dir`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    if not clean_path or not os.path.isfile(clean_path):
        return False, "File Excel sorgente non trovato per l'archiviazione."

    s_date = sunday_date or date.today()
    dest_dir = archive_dir or os.path.join(_facade_app_dir(), "archive", "colazioni")
    os.makedirs(dest_dir, exist_ok=True)
    dest_path = os.path.join(dest_dir, f"Colazioni_Settimana_{s_date.strftime('%Y%m%d')}.xlsx")

    try:
        shutil.copy2(clean_path, dest_path)
        logger.info("Weekly Excel file archived to: %s", dest_path)
        return True, dest_path
    except Exception as exc:
        logger.exception("Error archiving weekly Excel file: %s", exc)
        return False, f"Errore durante l'archiviazione del file Excel: {exc}"


def reset_weekly_file(
    cls,
    file_path: str,
    adult_price: float = 12.0,
    child_price: float = 6.0,
    box_price: float = 6.0,
    ignore_orphan_office_locks: bool = False,
    room_service_price: Optional[float] = None,
) -> tuple[bool, str]:
    """Rimuove o azzera settimanale file (`reset_weekly_file`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    eff_rs_price = _resolve_room_service_price(room_service_price)
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    if not clean_path or not os.path.isfile(clean_path):
        wb = cls._create_fresh_workbook(adult_price, child_price, box_price, room_service_price=eff_rs_price)
        ok_save, save_msg = cls._atomic_save_workbook(
            wb, clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
        )
        return (True, "Nuovo file settimanale creato con successo.") if ok_save else (False, save_msg)

    if not HAS_OPENPYXL or not clean_path.lower().endswith(".xlsx"):
        return False, "openpyxl richiesto per il reset del file Excel (.xlsx)."

    try:
        lock_ctx = cls._file_operation_lock(clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks)
        lock_ctx.__enter__()
    except PermissionError as exc:
        return False, str(exc)

    try:
        try:
            wb = openpyxl.load_workbook(clean_path)
        except PermissionError:
            return (
                False,
                f"Impossibile accedere al file '{os.path.basename(clean_path)}': risulta aperto in Excel. Chiudilo e premi Riprova.",
            )
        except Exception as exc:
            return False, f"Errore apertura file Excel: {exc}"

        ws = wb.active
        max_r = max(getattr(ws, "max_row", 60) + 10, 80)
        reset_merged_idx = cls._build_merged_range_index(ws)
        reset_empty_fill = PatternFill(fill_type=None)
        reset_default_align = Alignment(horizontal="center", shrink_to_fit=False)
        for d in range(7):
            c_r = (d * 3) + 1
            for r in range(5, max_r):
                cls._clear_day_cell_block(
                    ws, r, c_r, merged_index=reset_merged_idx, empty_fill=reset_empty_fill, default_align=reset_default_align
                )

        ws.cell(1, 2, value=adult_price)
        ws.cell(2, 2, value=child_price)
        ws.cell(3, 2, value=box_price)
        existing_d1 = str(ws.cell(1, 4).value or "").strip().lower()
        if not existing_d1 or "room" in existing_d1 or "r.s" in existing_d1 or existing_d1 == "rs":
            ws.cell(1, 4, value="room service")
            ws.cell(1, 5, value=eff_rs_price).number_format = CURRENCY_FORMAT

        font_header = Font(name="Calibri", size=11, bold=True)
        align_center = Alignment(horizontal="center")
        fill_total = PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid")
        for day_idx in range(7):
            col_base, col_cost = (day_idx * 3) + 1, (day_idx * 3) + 3
            c_let = get_column_letter(col_cost)
            c_sum = ws.cell(15, col_cost, value=f"=SUM({c_let}5:{c_let}14)")
            c_sum.font, c_sum.alignment, c_sum.number_format, c_sum.fill = (
                font_header,
                align_center,
                CURRENCY_FORMAT,
                fill_total,
            )
            ws.cell(15, col_base).fill = fill_total
            ws.cell(15, col_base + 1).fill = fill_total

        ok_save, save_msg = cls._atomic_save_workbook(
            wb, clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
        )
        if ok_save:
            return (
                True,
                "File Excel azzerato con successo per la nuova settimana (formule e intestazioni preservate).",
            )
        return False, save_msg
    finally:
        lock_ctx.__exit__(None, None, None)
