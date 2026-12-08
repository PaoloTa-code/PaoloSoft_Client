"""Modulo `features/breakfast/weekly_excel/xlsx_normalizer.py` dedicato a file Excel (.xlsx) normalizzatore (del modulo Report Colazioni)."""
from __future__ import annotations

import logging
import os
import shutil
import sys
from datetime import date, datetime
from typing import Any, Optional

# Il Thin Client delega ogni normalizzazione .xlsx al microservizio `document` del Server.
openpyxl: Any = None
Alignment: Any = None
Font: Any = None
PatternFill: Any = None
get_column_letter: Any = None
HAS_OPENPYXL = False

from core.paths import app_dir as _default_app_dir
from features.breakfast.weekly_excel.sheet_layout import BLANK_ROWS_BEFORE_TOTAL, CURRENCY_FORMAT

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


def _select_target_worksheet_for_norm(cls, wb: Any, reference_date: Optional[date]) -> tuple[Any, bool]:
    """Individua e risolve destinazione / target foglio di lavoro Excel per norm (`_select_target_worksheet_for_norm`) (del modulo Report Colazioni).

    Args:
        wb (Any): Cartella di lavoro Excel (`Workbook` di `openpyxl`).
        reference_date (Optional[date]): Data o timestamp di riferimento per riferimento data (`reference_date`).

    Returns:
        tuple[Any, bool]: Collezione degli elementi estratti o elaborati.
    """
    changed = False
    ws = wb.active
    if reference_date is None:
        return ws, False
    desired_title = cls.format_weekly_sheet_name(reference_date)
    desired_key = cls._normalize_sheet_key(desired_title)
    for s_name in wb.sheetnames:
        if cls._normalize_sheet_key(s_name) == desired_key:
            ws = wb[s_name]
            break
    else:
        if "Foglio1" in wb.sheetnames:
            ws = wb["Foglio1"]
    if cls._normalize_sheet_key(ws.title) == desired_key or ws.title.strip().lower() == "foglio1":
        if ws.title != desired_title:
            ws.title = desired_title
            wb.active = ws
            changed = True
    return ws, changed


def _scan_and_fix_day_column(cls, ws: Any, d: int, max_scan: int) -> dict[str, Any]:
    """Elenca gli elementi relativi a e correzione giorno colonna (`_scan_and_fix_day_column`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        d (int): Parametro relativo a d (`d`).
        max_scan (int): Parametro relativo a massimo scansione (`max_scan`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    c_r, c_p, c_c = (d * 3) + 1, (d * 3) + 2, (d * 3) + 3
    align_right = Alignment(horizontal="right")
    align_manual_room = Alignment(horizontal="center", shrink_to_fit=False)

    last_room = 4
    total_rows: list[int] = []
    only_total_rows: list[int] = []
    rs_present_keys: set[str] = set()
    note_rooms: list[str] = []
    room_bb_cnt = 0
    room_bb_rms: list[str] = []
    old_box_cnt = 0
    old_box_rms: list[str] = []
    changed = False

    for r in range(5, max_scan):
        cell_r, cell_p, cell_c = ws.cell(r, c_r), ws.cell(r, c_p), ws.cell(r, c_c)
        rm_v, px_v, cs_v = cell_r.value, cell_p.value, cell_c.value
        kind = cls._classify_day_row(rm_v, px_v, cs_v)
        if kind == "empty":
            continue
        if kind == "box":
            total_rows.append(r)
            try:
                old_box_cnt = int(px_v) if px_v else old_box_cnt
            except (ValueError, TypeError):
                pass
            note_v = str(cs_v or "").replace("Cam.", "").strip()
            if note_v:
                old_box_rms = [x.strip() for x in note_v.split(",") if x.strip()]
            continue
        if kind == "total":
            total_rows.append(r)
            only_total_rows.append(r)
            extracted = cls._extract_rs_rooms_from_note(px_v)
            if extracted:
                for n_rm in extracted:
                    if n_rm not in note_rooms:
                        note_rooms.append(n_rm)
                cell_p.value = None
                changed = True
            continue

        last_room = max(last_room, r)
        bb_in_row = cls._extract_box_count_from_pax(str(px_v or "").strip())
        if bb_in_row > 0:
            room_bb_cnt += bb_in_row
            rm_s = cls._format_cell_display(rm_v)
            if rm_s and rm_s not in room_bb_rms:
                room_bb_rms.append(rm_s)

        rs_info = cls._parse_room_service_row(rm_v, px_v)
        if rs_info is not None:
            rk = cls._norm_room_key(rs_info["room"])
            if rk:
                rs_present_keys.add(rk)
            norm_px = f"{rs_info['explicit_pax']} R.S." if rs_info["explicit_pax"] else "R.S."
            room_val: Any = int(rs_info["room"]) if rs_info["room"].isdigit() else rs_info["room"]
            if rs_info["swapped"] or cell_r.value != room_val or cell_p.value != norm_px:
                custom_rgb = cls._safe_font_rgb(cell_r) or cls._safe_font_rgb(cell_c)
                rs_font = Font(name="Calibri", size=11, bold=False, color=custom_rgb or "9D174D")
                cell_r.value = room_val
                cell_r.font = rs_font
                cell_r.alignment = align_manual_room
                cell_p.value = norm_px
                cell_p.font = rs_font
                cell_p.alignment = align_right
                if not cell_c.number_format or cell_c.number_format == "General":
                    cell_c.number_format = CURRENCY_FORMAT
                changed = True

    note_append: list[str] = []
    for n_rm in note_rooms:
        nk = cls._norm_room_key(n_rm)
        if nk and nk not in rs_present_keys:
            rs_present_keys.add(nk)
            note_append.append(n_rm)

    return {
        "changed": changed,
        "last_room": last_room,
        "total_rows": total_rows,
        "only_total_rows": only_total_rows,
        "box_count": room_bb_cnt if room_bb_cnt > 0 else old_box_cnt,
        "box_rooms": room_bb_rms if room_bb_cnt > 0 else old_box_rms,
        "note_append": note_append,
    }


def _append_rs_note_rows(
    cls,
    ws: Any,
    day_note_append: dict[int, list[str]],
    day_total_rows: dict[int, list[int]],
    day_last_room: dict[int, int],
) -> None:
    """Esegue l'operazione di accodamento Room Service nota righe (`_append_rs_note_rows`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        day_note_append (dict[int, list[str]]): Parametro relativo a giorno nota accodamento (`day_note_append`).
        day_total_rows (dict[int, list[int]]): Parametro relativo a giorno totale righe (`day_total_rows`).
        day_last_room (dict[int, int]): Parametro relativo a giorno ultimo camera (`day_last_room`).
    """
    align_right = Alignment(horizontal="right")
    align_center = Alignment(horizontal="center")
    align_manual_room = Alignment(horizontal="center", shrink_to_fit=False)
    rs_font = Font(name="Calibri", size=11, bold=False, color="9D174D")
    norm_merged_idx = cls._build_merged_range_index(ws)
    norm_empty_fill = PatternFill(fill_type=None)

    for d in range(7):
        if not day_note_append[d]:
            continue
        c_r = (d * 3) + 1
        for r_clr in day_total_rows[d]:
            cls._clear_day_cell_block(
                ws,
                r_clr,
                c_r,
                merged_index=norm_merged_idx,
                empty_fill=norm_empty_fill,
                default_align=align_manual_room,
            )
        day_total_rows[d] = []
        for n_rm in day_note_append[d]:
            ins_r = day_last_room[d] + 1
            day_last_room[d] = ins_r
            c1 = ws.cell(ins_r, c_r, value=int(n_rm) if n_rm.isdigit() else n_rm)
            c1.font = rs_font
            c1.alignment = align_manual_room
            c2 = ws.cell(ins_r, c_r + 1, value="R.S.")
            c2.font = rs_font
            c2.alignment = align_right
            c3 = ws.cell(ins_r, c_r + 2, value=0.0)
            c3.font = rs_font
            c3.alignment = align_center
            c3.number_format = CURRENCY_FORMAT


def _rebuild_norm_totals_and_boxes(
    cls,
    ws: Any,
    total_row: int,
    day_last_room: dict[int, int],
    day_total_rows: dict[int, list[int]],
    day_box_counts: dict[int, int],
    day_box_rooms: dict[int, list[str]],
) -> None:
    """Esegue l'operazione di rebuild norm totali e Breakfast Box (`_rebuild_norm_totals_and_boxes`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        total_row (int): Parametro relativo a totale riga (`total_row`).
        day_last_room (dict[int, int]): Parametro relativo a giorno ultimo camera (`day_last_room`).
        day_total_rows (dict[int, list[int]]): Parametro relativo a giorno totale righe (`day_total_rows`).
        day_box_counts (dict[int, int]): Parametro relativo a giorno Breakfast Box conteggi (`day_box_counts`).
        day_box_rooms (dict[int, list[str]]): Parametro relativo a giorno Breakfast Box camere (`day_box_rooms`).
    """
    box_row = total_row + 1
    font_data = Font(name="Calibri", size=11, bold=False)
    font_header = Font(name="Calibri", size=11, bold=True)
    font_box_header = Font(name="Calibri", size=11, bold=True, color="92400E")
    align_right = Alignment(horizontal="right")
    align_center = Alignment(horizontal="center")
    align_manual_room = Alignment(horizontal="center", shrink_to_fit=False)
    fill_total = PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid")
    fill_box = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")
    realign_merged_idx = cls._build_merged_range_index(ws)
    realign_empty_fill = PatternFill(fill_type=None)

    for d in range(7):
        c_r, c_p, c_c = (d * 3) + 1, (d * 3) + 2, (d * 3) + 3
        for r_clr in day_total_rows[d]:
            cls._clear_day_cell_block(
                ws,
                r_clr,
                c_r,
                merged_index=realign_merged_idx,
                empty_fill=realign_empty_fill,
                default_align=align_manual_room,
            )
        start_blank = day_last_room[d] + 1 if day_last_room[d] >= 5 else 5
        for r_b in range(start_blank, total_row):
            b_rm = ws.cell(r_b, c_r, value=None)
            b_rm.font, b_rm.alignment = font_data, align_manual_room
            b_px = ws.cell(r_b, c_p, value=None)
            b_px.font, b_px.alignment = font_data, align_right
            b_cst = ws.cell(r_b, c_c, value=None)
            b_cst.font, b_cst.alignment, b_cst.number_format = font_data, align_center, CURRENCY_FORMAT

        cost_letter = get_column_letter(c_c)
        sum_cell = ws.cell(total_row, c_c, value=f"=SUM({cost_letter}5:{cost_letter}{total_row - 1})")
        sum_cell.number_format = CURRENCY_FORMAT
        sum_cell.font = font_header
        sum_cell.alignment = align_center
        sum_cell.fill = fill_total
        ws.cell(total_row, c_r).fill = fill_total
        ws.cell(total_row, c_p).fill = fill_total

        b_cnt = day_box_counts.get(d, 0)
        b_rms = day_box_rooms.get(d, [])
        if b_cnt > 0:
            c_bx_lbl = ws.cell(box_row, c_r, value="BOX")
            c_bx_lbl.font, c_bx_lbl.alignment, c_bx_lbl.fill = font_box_header, align_center, fill_box
            c_bx_cnt = ws.cell(box_row, c_p, value=b_cnt)
            c_bx_cnt.font, c_bx_cnt.alignment, c_bx_cnt.fill = font_box_header, align_center, fill_box
            rms_str = ", ".join(sorted(b_rms, key=lambda x: (len(x), x)))
            c_bx_note = ws.cell(box_row, c_c, value=f"Cam. {rms_str}")
            c_bx_note.font = Font(name="Calibri", size=10, bold=True, color="92400E")
            c_bx_note.alignment = Alignment(horizontal="left")
            c_bx_note.fill = fill_box


def normalize_weekly_workbook(
    cls,
    file_path: str,
    reference_date: Optional[date] = None,
    backup: bool = True,
    ignore_orphan_office_locks: bool = False,
) -> tuple[bool, str]:
    """Normalizza e trasforma settimanale cartella di lavoro Excel (`normalize_weekly_workbook`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        reference_date (Optional[date]): Data o timestamp di riferimento per riferimento data (`reference_date`).
        backup (bool): Parametro relativo a backup (`backup`).
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if not HAS_OPENPYXL:
        return False, "Libreria 'openpyxl' non disponibile."
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    if not clean_path or not os.path.isfile(clean_path):
        return False, f"File Excel '{clean_path}' non trovato."

    ok_avail, avail_msg = cls.check_excel_file_available(
        clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
    )
    if not ok_avail:
        return False, avail_msg

    try:
        lock_ctx = cls._file_operation_lock(
            clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
        )
        lock_ctx.__enter__()
    except PermissionError as exc:
        return False, str(exc)

    try:
        try:
            wb = openpyxl.load_workbook(clean_path)
        except Exception as exc:
            return False, f"Impossibile aprire '{os.path.basename(clean_path)}': {exc}"

        ws, changed = _select_target_worksheet_for_norm(cls, wb, reference_date)
        max_scan = max(getattr(ws, "max_row", 60) + 10, 80)

        day_last_room: dict[int, int] = {}
        day_total_rows: dict[int, list[int]] = {}
        day_only_total_rows: dict[int, list[int]] = {}
        day_box_counts: dict[int, int] = {}
        day_box_rooms: dict[int, list[str]] = {}
        day_note_append: dict[int, list[str]] = {}

        for d in range(7):
            info = _scan_and_fix_day_column(cls, ws, d, max_scan)
            changed = changed or info["changed"]
            day_last_room[d] = info["last_room"]
            day_total_rows[d] = info["total_rows"]
            day_only_total_rows[d] = info["only_total_rows"]
            day_box_counts[d] = info["box_count"]
            day_box_rooms[d] = info["box_rooms"]
            day_note_append[d] = info["note_append"]

        has_note_appends = any(day_note_append.values())
        if has_note_appends:
            changed = True
            _append_rs_note_rows(cls, ws, day_note_append, day_total_rows, day_last_room)

        old_total_max = max((max(rows) for rows in day_only_total_rows.values() if rows), default=15)
        needed_total = max([15] + [lr + 1 + BLANK_ROWS_BEFORE_TOTAL for lr in day_last_room.values() if lr >= 5])
        if changed and (needed_total != old_total_max or has_note_appends):
            _rebuild_norm_totals_and_boxes(
                cls, ws, needed_total, day_last_room, day_total_rows, day_box_counts, day_box_rooms
            )

        if not changed:
            return (
                True,
                f"Nessuna normalizzazione necessaria per '{os.path.basename(clean_path)}' (foglio '{ws.title}').",
            )

        if backup:
            try:
                bak_dir = os.path.join(_facade_app_dir(), "archive", "colazioni", "backups")
                os.makedirs(bak_dir, exist_ok=True)
                stem, ext = os.path.splitext(os.path.basename(clean_path))
                bak_path = os.path.join(
                    bak_dir, f"{stem}_pre_normalize_{datetime.now().strftime('%Y%m%d_%H%M%S')}{ext}"
                )
                shutil.copy2(clean_path, bak_path)
            except Exception as exc:
                logger.warning("Could not create pre-normalization backup: %s", exc)

        ok_save, save_msg = cls._atomic_save_workbook(
            wb, clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
        )
        if ok_save:
            return True, f"Workbook '{os.path.basename(clean_path)}' normalizzato (foglio '{ws.title}')."
        return False, save_msg
    finally:
        lock_ctx.__exit__(None, None, None)
