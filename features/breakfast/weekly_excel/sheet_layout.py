"""Modulo `features/breakfast/weekly_excel/sheet_layout.py` dedicato a foglio Excel allestimento / layout (del modulo Report Colazioni)."""
from __future__ import annotations

import logging
import math
import re
from datetime import date, timedelta
from typing import Any, List, Optional

# Il Thin Client delega ogni generazione/modifica .xlsx al microservizio `document` del Server.
openpyxl: Any = None
Alignment: Any = None
Font: Any = None
PatternFill: Any = None
get_column_letter: Any = None
HAS_OPENPYXL = False

logger = logging.getLogger(__name__)

WEEKDAYS_IT = [
    "Lunedi",
    "Martedi",
    "Mercoledì",
    "Giovedì",
    "Venerdi ",
    "sabato ",
    "Domenica ",
]

MONTHS_IT = [
    "Gennaio",
    "Febbraio",
    "Marzo",
    "Aprile",
    "Maggio",
    "Giugno",
    "Luglio",
    "Agosto",
    "Settembre",
    "Ottobre",
    "Novembre",
    "Dicembre",
]

TOTAL_WEEKDAY_COLUMNS = 7 * 3
BLANK_ROWS_BEFORE_TOTAL = 6
DEFAULT_ROOM_SERVICE_PRICE = 20.0
CURRENCY_FORMAT = r'_-* #,##0.00\ "€"_-;\-* #,##0.00\ "€"_-;_-* "-"??\ "€"_-;_-@_-'


def _default_room_service_price() -> float:
    """Esegue l'operazione di predefinito camera servizio prezzo (`_default_room_service_price`) (del modulo Report Colazioni).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    try:
        from features.breakfast.config import get_breakfast_room_service_price

        return float(get_breakfast_room_service_price())
    except Exception:
        return DEFAULT_ROOM_SERVICE_PRICE


def get_weekday_column_indices(weekday_idx: int) -> tuple[int, int, int]:
    """Recupera e restituisce giorno della settimana colonna indici (`get_weekday_column_indices`) (del modulo Report Colazioni).

    Args:
        weekday_idx (int): Valore numerico o indice per giorno della settimana idx (`weekday_idx`).

    Returns:
        tuple[int, int, int]: Collezione degli elementi estratti o elaborati.
    """
    base = (int(weekday_idx) % 7) * 3
    return base, base + 1, base + 2


def build_default_weekly_grid(
    adult_price: float = 12.0,
    child_price: float = 6.0,
    box_price: float = 6.0,
    num_rows: int = 40,
    room_service_price: Optional[float] = None,
) -> List[List[str]]:
    """Costruisce e restituisce predefinito settimanale griglia (`build_default_weekly_grid`) (del modulo Report Colazioni).

    Args:
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        num_rows (int): Parametro relativo a numero righe (`num_rows`).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        List[List[str]]: Collezione degli elementi estratti o elaborati.
    """
    rs_price = float(room_service_price) if room_service_price is not None else _default_room_service_price()
    grid: List[List[str]] = [["" for _ in range(TOTAL_WEEKDAY_COLUMNS)] for _ in range(num_rows)]

    grid[0][0] = "adulti "
    grid[0][1] = str(int(adult_price) if adult_price.is_integer() else adult_price)
    grid[0][3] = "room service"
    grid[0][4] = str(int(rs_price) if rs_price.is_integer() else rs_price)

    grid[1][0] = "bambini"
    grid[1][1] = str(int(child_price) if child_price.is_integer() else child_price)

    grid[2][0] = "box "
    grid[2][1] = str(int(box_price) if box_price.is_integer() else box_price)

    for idx, day_name in enumerate(WEEKDAYS_IT):
        grid[3][idx * 3] = day_name

    return grid


def classify_day_row(rm_v, px_v, cs_v) -> str:
    """Esegue l'operazione di classificazione giorno riga (`classify_day_row`) (del modulo Report Colazioni).

    Args:
        rm_v: Parametro relativo a rm v (`rm_v`).
        px_v: Parametro relativo a px v (`px_v`).
        cs_v: Parametro relativo a cs v (`cs_v`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    rm_str = str(rm_v).strip() if rm_v is not None else ""
    px_str = str(px_v).strip() if px_v is not None else ""
    cs_str = str(cs_v).strip() if cs_v is not None else ""

    if not rm_str and not px_str and not cs_str:
        return "empty"

    rm_up = rm_str.upper()
    px_up = px_str.upper()
    cs_up = cs_str.upper()

    if rm_up == "BOX":
        return "box"

    if cs_up.startswith(("=SUM", "=SOMMA", "=SUBTOTAL")):
        return "total"

    total_labels = ("TOT", "TOT.", "TOTALE", "TOTAL")
    if (
        rm_up in total_labels
        or rm_up.startswith(("TOTALE ", "TOT "))
        or px_up in total_labels
        or px_up.startswith(("TOTALE ", "TOT "))
    ):
        return "total"

    if (
        not rm_str
        and (
            not px_str
            or px_up == "RS"
            or px_up.startswith("RS ")
            or bool(re.match(r"^(?:R\.?\s*S\.+|ROOM\s*SERVICE)(?:[\s:,.\-].*)?$", px_up))
        )
        and cs_str
    ):
        return "total"

    return "room"


def normalize_sheet_key(name: str) -> str:
    """Normalizza e trasforma foglio Excel chiave (`normalize_sheet_key`) (del modulo Report Colazioni).

    Args:
        name (str): Parametro relativo a nome (`name`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return re.sub(r"\s*-\s*", "-", (name or "").strip()).lower()


def safe_font_rgb(cell_obj: Any) -> Optional[str]:
    """Esegue l'operazione di sicuro carattere rgb (`safe_font_rgb`) (del modulo Report Colazioni).

    Args:
        cell_obj (Any): Parametro relativo a cella oggetto (`cell_obj`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    try:
        col = cell_obj.font.color if cell_obj.font else None
        if col is not None and getattr(col, "type", None) == "rgb":
            rgb = col.rgb
            if isinstance(rgb, str) and len(rgb) in (6, 8) and rgb not in ("00000000", "FF000000"):
                return rgb
    except Exception:
        pass
    return None


def is_rs_token(text: str) -> bool:
    """Verifica la condizione relativa a Room Service token (`is_rs_token`) (del modulo Report Colazioni).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    s = (text or "").strip()
    if not s:
        return False
    return bool(re.fullmatch(r"(?:r\.?\s*s\.+|rs|room\s*service)", s, flags=re.IGNORECASE))


def norm_room_key(val: Any) -> str:
    """Esegue l'operazione di norm camera chiave (`norm_room_key`) (del modulo Report Colazioni).

    Args:
        val (Any): Valore di input da elaborare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    s = str(val).strip() if val is not None else ""
    if not s:
        return ""
    if s.isdigit():
        return str(int(s))
    if re.fullmatch(r"\d+\.0+", s):
        return str(int(float(s)))
    return s.upper()


def format_cell_display(val: Any) -> str:
    """Formatta e genera l'output per cella visualizzazione (`format_cell_display`) (del modulo Report Colazioni).

    Args:
        val (Any): Valore di input da elaborare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if val is None or isinstance(val, bool):
        return ""
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if math.isfinite(val) and val.is_integer():
            return str(int(val))
        return str(val)
    return str(val).strip()


def extract_rs_rooms_from_note(val: Any) -> list[str]:
    """Analizza ed estrae Room Service camere da nota (`extract_rs_rooms_from_note`) (del modulo Report Colazioni).

    Args:
        val (Any): Valore di input da elaborare.

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    s = format_cell_display(val)
    if not s:
        return []
    m = re.match(r"^(?:r\.?\s*s\.+|rs|room\s*service)\s*[:\-]?\s*(.+)$", s, flags=re.IGNORECASE)
    if not m:
        return []
    tail = m.group(1).strip()
    rooms: list[str] = []
    seen: set[str] = set()
    for raw_tok in re.split(r"[,;/\s]+", tail):
        tok = raw_tok.strip().rstrip(".")
        if not tok or not re.fullmatch(r"\d+[A-Za-z]?", tok):
            continue
        disp = str(int(tok)) if tok.isdigit() else tok.upper()
        key = norm_room_key(disp)
        if key and key not in seen:
            seen.add(key)
            rooms.append(disp)
    return rooms


def parse_pax_value(px_val: Any) -> Optional[int]:
    """Analizza ed estrae ospiti (pax) valore (`parse_pax_value`) (del modulo Report Colazioni).

    Args:
        px_val (Any): Parametro relativo a px valore (`px_val`).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    if px_val is None or isinstance(px_val, bool):
        return None
    if isinstance(px_val, (int, float)):
        if not math.isfinite(px_val) or px_val < 0:
            return None
        if float(px_val).is_integer():
            return int(px_val)
        return None

    s = str(px_val).strip()
    if not s or s.startswith("="):
        return None
    low = s.lower()

    if s.isdigit():
        return int(s)
    if re.fullmatch(r"\d+(?:[.,]0+)?", s):
        return int(float(s.replace(",", ".")))
    if low in ("bb", "box"):
        return 1

    token_re = re.compile(
        r"^\s*(\d+)\s*(?:bb|box|pax|persone|pers\.?|adulti|bambini|ad|chd|a|b)?\s*$"
    )
    if "+" in low:
        total = 0
        for part in low.split("+"):
            part_clean = part.strip()
            if part_clean in ("bb", "box"):
                total += 1
                continue
            m = token_re.match(part_clean)
            if not m:
                return None
            total += int(m.group(1))
        return total

    parts = low.split()
    if len(parts) > 1 and all(
        p in ("bb", "box")
        or re.fullmatch(r"\d+(?:bb|box|pax|persone|pers\.?|adulti|bambini|ad|chd|a|b)", p)
        for p in parts
    ):
        total = 0
        for p in parts:
            if p in ("bb", "box"):
                total += 1
            else:
                m = token_re.match(p)
                if not m:
                    return None
                total += int(m.group(1))
        return total

    m_single = re.fullmatch(
        r"(\d+)\s*(?:bb|box|pax|persone|pers\.?|adulti|bambini|ad|chd|a|b)",
        low,
    )
    if m_single:
        return int(m_single.group(1))

    return None


def parse_room_service_row(rm_val: Any, px_val: Any) -> Optional[dict[str, Any]]:
    """Analizza ed estrae camera servizio riga (`parse_room_service_row`) (del modulo Report Colazioni).

    Args:
        rm_val (Any): Parametro relativo a rm valore (`rm_val`).
        px_val (Any): Parametro relativo a px valore (`px_val`).

    Returns:
        Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    rm_str = format_cell_display(rm_val)
    px_str = format_cell_display(px_val)

    if rm_str and is_rs_token(rm_str):
        if not px_str:
            return None
        px_clean = re.sub(r"^(?:cam(?:era)?\.?\s*)", "", px_str, flags=re.IGNORECASE).strip()
        m_paren = re.fullmatch(r"([A-Za-z0-9]+)\s*\((\d+)\)", px_clean)
        if m_paren:
            raw_r = m_paren.group(1)
            room_disp = str(int(raw_r)) if raw_r.isdigit() else raw_r
            return {"room": room_disp, "explicit_pax": int(m_paren.group(2)), "swapped": True}
        if re.fullmatch(r"[A-Za-z0-9]+", px_clean):
            room_disp = str(int(px_clean)) if px_clean.isdigit() else px_clean
            return {"room": room_disp, "explicit_pax": None, "swapped": True}
        return None

    if rm_str:
        m_pref = re.match(
            r"^(?:r\.?\s*s\.+|rs|room\s*service)\s*[:\-]?\s*(?:cam(?:era)?\.?\s*)?(\d+[A-Za-z]?)$",
            rm_str,
            flags=re.IGNORECASE,
        )
        if m_pref:
            raw_r = m_pref.group(1)
            room_disp = str(int(raw_r)) if raw_r.isdigit() else raw_r
            explicit_p = parse_pax_value(px_val)
            return {"room": room_disp, "explicit_pax": explicit_p, "swapped": True}

    if rm_str and px_str:
        if is_rs_token(px_str):
            return {"room": rm_str, "explicit_pax": None, "swapped": False}
        m_px = re.match(
            r"^(\d+)\s*(?:r\.?\s*s\.+|rs|room\s*service)\.?$",
            px_str,
            flags=re.IGNORECASE,
        )
        if m_px:
            return {"room": rm_str, "explicit_pax": int(m_px.group(1)), "swapped": False}

    return None


def format_weekly_sheet_name(ref_date: date) -> str:
    """Formatta e genera l'output per settimanale foglio Excel nome (`format_weekly_sheet_name`) (del modulo Report Colazioni).

    Args:
        ref_date (date): Data o timestamp di riferimento per riferimento data (`ref_date`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    monday = ref_date - timedelta(days=ref_date.weekday())
    sunday = monday + timedelta(days=6)
    m_name = MONTHS_IT[monday.month - 1]
    s_name = MONTHS_IT[sunday.month - 1]
    if monday.month == sunday.month:
        title = f"{monday.day}-{sunday.day} {m_name}"
    else:
        title = f"{monday.day} {m_name}-{sunday.day} {s_name}"
    return title[:31]


def parse_cost_value(cs_val: Any) -> Optional[float]:
    """Analizza ed estrae cost valore (`parse_cost_value`) (del modulo Report Colazioni).

    Args:
        cs_val (Any): Parametro relativo a cs valore (`cs_val`).

    Returns:
        Optional[float]: Valore numerico o monetario calcolato.
    """
    if cs_val is None or isinstance(cs_val, bool):
        return None
    if isinstance(cs_val, (int, float)):
        if not math.isfinite(cs_val) or cs_val < 0:
            return None
        return round(float(cs_val), 2)

    s = str(cs_val).strip()
    if not s or s.startswith("="):
        return None

    cleaned = re.sub(r"(?i)(€|eur)", "", s).strip()
    cleaned = cleaned.replace("\u00a0", "").replace(" ", "")
    if not cleaned:
        return None

    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}", cleaned):
        num_str = cleaned.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d{1,2}", cleaned):
        num_str = cleaned.replace(",", "")
    elif re.fullmatch(r"\d+(?:,\d+)?", cleaned):
        num_str = cleaned.replace(",", ".")
    elif re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
        num_str = cleaned
    else:
        return None

    try:
        val = float(num_str)
        return round(val, 2) if math.isfinite(val) and val >= 0 else None
    except (ValueError, TypeError):
        return None


def extract_box_count_from_pax(px_str: str) -> int:
    """Analizza ed estrae Breakfast Box conteggio da ospiti (pax) (`extract_box_count_from_pax`) (del modulo Report Colazioni).

    Args:
        px_str (str): Stringa o testo per px stringa (`px_str`).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    low = (px_str or "").strip().lower()
    if "bb" not in low:
        return 0
    if "+" in low:
        right = low.split("+")[-1]
        digits = "".join(ch for ch in right if ch.isdigit())
        return int(digits) if digits else 1
    before_bb = low.split("bb")[0]
    digits = "".join(ch for ch in before_bb if ch.isdigit())
    return int(digits) if digits else 1


def build_merged_range_index(ws) -> dict[int, list[tuple[int, int, str]]]:
    """Costruisce e restituisce unito intervallo indice (`build_merged_range_index`) (del modulo Report Colazioni).

    Args:
        ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.

    Returns:
        dict[int, list[tuple[int, int, str]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    index: dict[int, list[tuple[int, int, str]]] = {}
    for rng in list(ws.merged_cells.ranges):
        coord = str(rng)
        entry = (rng.min_col, rng.max_col, coord)
        for r in range(rng.min_row, rng.max_row + 1):
            index.setdefault(r, []).append(entry)
    return index


def clear_day_cell_block(
    ws,
    row_idx: int,
    col_start: int,
    merged_index: Optional[dict[int, list[tuple[int, int, str]]]] = None,
    *,
    empty_fill: Any = None,
    default_align: Any = None,
) -> None:
    """Rimuove o azzera giorno cella blocco (`clear_day_cell_block`) (del modulo Report Colazioni).

    Args:
        ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        row_idx (int): Valore numerico o indice per riga idx (`row_idx`).
        col_start (int): Parametro relativo a colonna avvio (`col_start`).
        merged_index (Optional[dict[int, list[tuple[int, int, str]]]]): Valore numerico o indice per unito indice (`merged_index`).
        empty_fill (Any): Parametro relativo a vuoto compilazione (`empty_fill`).
        default_align (Any): Parametro relativo a predefinito align (`default_align`).
    """
    col_end = col_start + 2
    if merged_index is not None:
        row_entries = merged_index.get(row_idx)
        if row_entries:
            remaining: list[tuple[int, int, str]] = []
            for min_c, max_c, rng_coord in row_entries:
                if not (max_c < col_start or min_c > col_end):
                    try:
                        ws.unmerge_cells(rng_coord)
                    except Exception as exc:
                        logger.debug("Unmerge failed for %s: %s", rng_coord, exc)
                else:
                    remaining.append((min_c, max_c, rng_coord))
            merged_index[row_idx] = remaining
    else:
        overlapping = [
            str(rng)
            for rng in list(ws.merged_cells.ranges)
            if rng.min_row <= row_idx <= rng.max_row
            and not (rng.max_col < col_start or rng.min_col > col_end)
        ]
        for rng_coord in overlapping:
            try:
                ws.unmerge_cells(rng_coord)
            except Exception as exc:
                logger.debug("Unmerge failed for %s: %s", rng_coord, exc)

    eff_fill = empty_fill if empty_fill is not None else PatternFill(fill_type=None)
    for offset in range(3):
        cell = ws.cell(row_idx, col_start + offset)
        cell.value = None
        cell.fill = eff_fill
        cell.alignment = default_align


def sheet_has_room_entries(ws) -> bool:
    """Esegue l'operazione di foglio Excel presenza di camera voci (`sheet_has_room_entries`) (del modulo Report Colazioni).

    Args:
        ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    max_scan = max(getattr(ws, "max_row", 60) + 10, 80)
    for r in range(5, max_scan):
        for d in range(7):
            c_r = (d * 3) + 1
            if (
                classify_day_row(
                    ws.cell(r, c_r).value,
                    ws.cell(r, c_r + 1).value,
                    ws.cell(r, c_r + 2).value,
                )
                == "room"
            ):
                return True
    return False


def sheet_has_other_days_entries(ws, exclude_day: int = 0) -> bool:
    """Esegue l'operazione di foglio Excel presenza di other giorni voci (`sheet_has_other_days_entries`) (del modulo Report Colazioni).

    Args:
        ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        exclude_day (int): Parametro relativo a exclude giorno (`exclude_day`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    max_scan = max(getattr(ws, "max_row", 60) + 10, 80)
    for r in range(5, max_scan):
        for d in range(7):
            if d == exclude_day:
                continue
            c_r = (d * 3) + 1
            if (
                classify_day_row(
                    ws.cell(r, c_r).value,
                    ws.cell(r, c_r + 1).value,
                    ws.cell(r, c_r + 2).value,
                )
                == "room"
            ):
                return True
    return False


def populate_template_sheet(
    ws: Any,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: Optional[float] = None,
) -> None:
    """Compila e popola modello (template) foglio Excel (`populate_template_sheet`) (del modulo Report Colazioni).

    Args:
        ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
    """
    rs_price = float(room_service_price) if room_service_price is not None else _default_room_service_price()
    font_header = Font(name="Calibri", size=11, bold=True)
    font_regular = Font(name="Calibri", size=11, bold=False)
    align_right = Alignment(horizontal="right")
    align_center = Alignment(horizontal="center")
    fill_total = PatternFill(start_color="E0F2FE", end_color="E0F2FE", fill_type="solid")

    ws.cell(1, 1, value="adulti ").font = font_regular
    c_ap = ws.cell(1, 2, value=adult_price)
    c_ap.font = font_regular
    c_ap.alignment = align_right
    c_ap.number_format = CURRENCY_FORMAT

    ws.cell(1, 4, value="room service").font = font_regular
    c_rsp = ws.cell(1, 5, value=rs_price)
    c_rsp.font = font_regular
    c_rsp.alignment = align_right
    c_rsp.number_format = CURRENCY_FORMAT

    ws.cell(2, 1, value="bambini").font = font_regular
    c_cp = ws.cell(2, 2, value=child_price)
    c_cp.font = font_regular
    c_cp.alignment = align_right
    c_cp.number_format = CURRENCY_FORMAT

    ws.cell(3, 1, value="box ").font = font_regular
    c_bp = ws.cell(3, 2, value=box_price)
    c_bp.font = font_regular
    c_bp.alignment = align_right
    c_bp.number_format = CURRENCY_FORMAT

    for day_idx, day_name in enumerate(WEEKDAYS_IT):
        col_base = (day_idx * 3) + 1
        c_day = ws.cell(4, col_base, value=day_name)
        c_day.font = font_header
        c_day.alignment = align_right

        ws.column_dimensions[get_column_letter(col_base)].width = 12.0
        ws.column_dimensions[get_column_letter(col_base + 1)].width = 9.0
        ws.column_dimensions[get_column_letter(col_base + 2)].width = 12.0

        c_let = get_column_letter(col_base + 2)
        c_sum = ws.cell(15, col_base + 2, value=f"=SUM({c_let}5:{c_let}14)")
        c_sum.font = font_header
        c_sum.alignment = align_center
        c_sum.number_format = CURRENCY_FORMAT
        c_sum.fill = fill_total

        ws.cell(15, col_base).fill = fill_total
        ws.cell(15, col_base + 1).fill = fill_total


def create_fresh_workbook(
    adult_price: float,
    child_price: float,
    box_price: float,
    sheet_title: str = "Foglio1",
    room_service_price: Optional[float] = None,
) -> Any:
    """Costruisce e restituisce nuovo cartella di lavoro Excel (`create_fresh_workbook`) (del modulo Report Colazioni).

    Args:
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        sheet_title (str): Stringa o testo per foglio Excel titolo (`sheet_title`).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]
    populate_template_sheet(
        ws,
        adult_price,
        child_price,
        box_price,
        room_service_price=room_service_price,
    )
    return wb


def resolve_target_worksheet(
    wb: Any,
    service_date: Optional[date],
    target_day_int: int,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: Optional[float] = None,
) -> Any:
    """Individua e risolve destinazione / target foglio di lavoro Excel (`resolve_target_worksheet`) (del modulo Report Colazioni).

    Args:
        wb (Any): Cartella di lavoro Excel (`Workbook` di `openpyxl`).
        service_date (Optional[date]): Data effettiva di fruizione del servizio (colazione o governante).
        target_day_int (int): Parametro relativo a destinazione / target giorno intero (`target_day_int`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    if service_date is None:
        return wb.active

    desired_title = format_weekly_sheet_name(service_date)
    desired_key = normalize_sheet_key(desired_title)
    for existing in wb.sheetnames:
        if normalize_sheet_key(existing) == desired_key:
            ws = wb[existing]
            wb.active = ws
            return ws

    active_ws = wb.active
    if not sheet_has_room_entries(active_ws):
        active_ws.title = desired_title
        wb.active = active_ws
        return active_ws

    if active_ws.title.strip().lower() == "foglio1" and (
        target_day_int != 0 or not sheet_has_other_days_entries(active_ws, exclude_day=0)
    ):
        active_ws.title = desired_title
        wb.active = active_ws
        return active_ws

    new_ws = wb.create_sheet(title=desired_title)
    populate_template_sheet(
        new_ws,
        adult_price,
        child_price,
        box_price,
        room_service_price=room_service_price,
    )
    wb.active = new_ws
    return new_ws
