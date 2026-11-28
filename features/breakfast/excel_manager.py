"""Modulo `features/breakfast/excel_manager.py` dedicato a Excel gestore (del modulo Report Colazioni)."""
from __future__ import annotations

import logging
import os
from datetime import date
from typing import Any, Optional

from core.paths import app_dir  # noqa: F401 - re-exported for test monkeypatching
from features.breakfast.config import (
    get_breakfast_weekly_summary_recipients,  # noqa: F401 - re-exported for test monkeypatching
)
from features.breakfast.domain import BreakfastDayReport
from features.breakfast.weekly_excel.sheet_layout import (
    BLANK_ROWS_BEFORE_TOTAL,
    CURRENCY_FORMAT,
    DEFAULT_ROOM_SERVICE_PRICE,
    HAS_OPENPYXL,
    MONTHS_IT,
    TOTAL_WEEKDAY_COLUMNS,
    WEEKDAYS_IT,
)
from features.breakfast.weekly_excel import (
    ImageRendererFn,
    apply_daily_report_to_weekly_file as _apply_daily_report_to_weekly_file,
    archive_weekly_file as _archive_weekly_file,
    LOCK_STALE_SECONDS,
    atomic_save_workbook as _atomic_save_workbook,
    build_default_weekly_grid,
    build_merged_range_index as _build_merged_range_index,
    check_excel_file_available as _check_excel_file_available,
    check_excel_file_status as _check_excel_file_status,
    classify_day_row as _classify_day_row,
    clear_day_cell_block as _clear_day_cell_block,
    create_fresh_workbook as _create_fresh_workbook_impl,
    diagnose_windows_write_error as _diagnose_windows_write_error,
    execute_weekly_turnover as _execute_weekly_turnover,
    extract_box_count_from_pax as _extract_box_count_from_pax,
    extract_office_lock_owner as _extract_office_lock_owner,
    extract_rs_rooms_from_note as _extract_rs_rooms_from_note,
    file_operation_lock as _file_operation_lock,
    format_cell_display as _format_cell_display,
    format_weekly_sheet_name as _format_weekly_sheet_name,
    get_weekday_column_indices,
    has_previous_week_data as _has_previous_week_data,
    is_rs_token as _is_rs_token,
    needs_weekly_turnover as _needs_weekly_turnover,
    norm_room_key as _norm_room_key,
    normalize_sheet_key as _normalize_sheet_key,
    normalize_weekly_workbook as _normalize_weekly_workbook,
    parse_cost_value as _parse_cost_value,
    parse_pax_value as _parse_pax_value,
    parse_room_service_row as _parse_room_service_row,
    populate_template_sheet as _populate_template_sheet,
    probe_os_write_access as _probe_os_write_access,
    read_weekly_grid_data as _read_weekly_grid_data,
    register_qt_image_handler,
    remove_orphan_office_lock as _remove_orphan_office_lock,
    render_weekly_grid_image as _render_weekly_grid_image,
    reset_weekly_file as _reset_weekly_file,
    resolve_image_renderer as _resolve_image_renderer,
    resolve_target_worksheet as _resolve_target_worksheet,
    safe_font_rgb as _safe_font_rgb,
    send_weekly_closing_email as _send_weekly_closing_email,
    sheet_has_other_days_entries as _sheet_has_other_days_entries,
    sheet_has_room_entries as _sheet_has_room_entries,
    update_csv_file as _update_csv_file,
    update_xlsx_file as _update_xlsx_file,
)

logger = logging.getLogger(__name__)
_DEFAULT_IMAGE_RENDERER: Optional[ImageRendererFn] = None


class BreakfastWeeklyExcelManager:
    """Coordinatore operativo `BreakfastWeeklyExcelManager` responsabile di colazioni settimanale Excel gestore (del modulo Report Colazioni).
    """

    @classmethod
    def update_weekly_file(
        cls,
        file_path: str,
        report: BreakfastDayReport,
        target_weekday: Optional[int] = None,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        ignore_orphan_office_locks: bool = False,
        explicit_extra_rows: Optional[list[dict[str, Any]]] = None,
        room_service_price: Optional[float] = None,
    ) -> tuple[bool, str]:
        """Aggiorna e sincronizza settimanale file (`update_weekly_file`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            target_weekday (Optional[int]): Parametro relativo a destinazione / target giorno della settimana (`target_weekday`).
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
            explicit_extra_rows (Optional[list[dict[str, Any]]]): Parametro relativo a esplicito aggiuntivo righe (`explicit_extra_rows`).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        if not (file_path or "").strip():
            return False, "Nessun percorso file Excel (.xlsx) specificato nelle impostazioni."

        clean_path = os.path.normpath(file_path.strip())
        target_day = (
            int(target_weekday) if target_weekday is not None else report.service_date.weekday()
        )
        if clean_path.lower().endswith(".xlsx") or not clean_path.lower().endswith(".csv"):
            return cls._update_xlsx_file(
                file_path=clean_path,
                report=report,
                target_day=target_day,
                adult_price=adult_price,
                child_price=child_price,
                box_price=box_price,
                ignore_orphan_office_locks=ignore_orphan_office_locks,
                explicit_extra_rows=explicit_extra_rows,
                room_service_price=room_service_price,
            )
        return cls._update_csv_file(
            file_path=clean_path,
            report=report,
            target_day=target_day,
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            room_service_price=room_service_price,
        )

    @staticmethod
    def _classify_day_row(rm_v, px_v, cs_v) -> str:
        """Esegue l'operazione di classificazione giorno riga (`_classify_day_row`) di `BreakfastWeeklyExcelManager`.

        Args:
            rm_v: Parametro relativo a rm v (`rm_v`).
            px_v: Parametro relativo a px v (`px_v`).
            cs_v: Parametro relativo a cs v (`cs_v`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _classify_day_row(rm_v, px_v, cs_v)

    @staticmethod
    def _normalize_sheet_key(name: str) -> str:
        """Normalizza e trasforma foglio Excel chiave (`_normalize_sheet_key`) di `BreakfastWeeklyExcelManager`.

        Args:
            name (str): Parametro relativo a nome (`name`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _normalize_sheet_key(name)

    @staticmethod
    def _safe_font_rgb(cell_obj: Any) -> Optional[str]:
        """Esegue l'operazione di sicuro carattere rgb (`_safe_font_rgb`) di `BreakfastWeeklyExcelManager`.

        Args:
            cell_obj (Any): Parametro relativo a cella oggetto (`cell_obj`).

        Returns:
            Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _safe_font_rgb(cell_obj)

    @staticmethod
    def _is_rs_token(text: str) -> bool:
        """Verifica la condizione relativa a Room Service token (`_is_rs_token`) di `BreakfastWeeklyExcelManager`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return _is_rs_token(text)

    @classmethod
    def _extract_rs_rooms_from_note(cls, val: Any) -> list[str]:
        """Analizza ed estrae Room Service camere da nota (`_extract_rs_rooms_from_note`) di `BreakfastWeeklyExcelManager`.

        Args:
            val (Any): Valore di input da elaborare.

        Returns:
            list[str]: Collezione degli elementi estratti o elaborati.
        """
        return _extract_rs_rooms_from_note(val)

    @classmethod
    def _parse_room_service_row(cls, rm_val: Any, px_val: Any) -> Optional[dict[str, Any]]:
        """Analizza ed estrae camera servizio riga (`_parse_room_service_row`) di `BreakfastWeeklyExcelManager`.

        Args:
            rm_val (Any): Parametro relativo a rm valore (`rm_val`).
            px_val (Any): Parametro relativo a px valore (`px_val`).

        Returns:
            Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return _parse_room_service_row(rm_val, px_val)

    @staticmethod
    def format_weekly_sheet_name(ref_date: date) -> str:
        """Formatta e genera l'output per settimanale foglio Excel nome (`format_weekly_sheet_name`) di `BreakfastWeeklyExcelManager`.

        Args:
            ref_date (date): Data o timestamp di riferimento per riferimento data (`ref_date`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _format_weekly_sheet_name(ref_date)

    @staticmethod
    def _norm_room_key(val: Any) -> str:
        """Esegue l'operazione di norm camera chiave (`_norm_room_key`) di `BreakfastWeeklyExcelManager`.

        Args:
            val (Any): Valore di input da elaborare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _norm_room_key(val)

    @staticmethod
    def _format_cell_display(val: Any) -> str:
        """Formatta e genera l'output per cella visualizzazione (`_format_cell_display`) di `BreakfastWeeklyExcelManager`.

        Args:
            val (Any): Valore di input da elaborare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _format_cell_display(val)

    @staticmethod
    def _parse_pax_value(px_val: Any) -> Optional[int]:
        """Analizza ed estrae ospiti (pax) valore (`_parse_pax_value`) di `BreakfastWeeklyExcelManager`.

        Args:
            px_val (Any): Parametro relativo a px valore (`px_val`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        return _parse_pax_value(px_val)

    @staticmethod
    def _parse_cost_value(cs_val: Any) -> Optional[float]:
        """Analizza ed estrae cost valore (`_parse_cost_value`) di `BreakfastWeeklyExcelManager`.

        Args:
            cs_val (Any): Parametro relativo a cs valore (`cs_val`).

        Returns:
            Optional[float]: Valore numerico o monetario calcolato.
        """
        return _parse_cost_value(cs_val)

    @staticmethod
    def _extract_office_lock_owner(lock_path: str) -> str:
        """Analizza ed estrae Microsoft Office / Excel lock di concorrenza proprietario (`_extract_office_lock_owner`) di `BreakfastWeeklyExcelManager`.

        Args:
            lock_path (str): Percorso sul filesystem per lock di concorrenza percorso (`lock_path`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _extract_office_lock_owner(lock_path)

    @staticmethod
    def _diagnose_windows_write_error(target_path: str) -> tuple[Optional[int], bool]:
        """Esegue l'operazione di diagnose Windows scrittura errore (`_diagnose_windows_write_error`) di `BreakfastWeeklyExcelManager`.

        Args:
            target_path (str): Percorso sul filesystem per destinazione / target percorso (`target_path`).

        Returns:
            tuple[Optional[int], bool]: Collezione degli elementi estratti o elaborati.
        """
        return _diagnose_windows_write_error(target_path)

    @classmethod
    def _probe_os_write_access(
        cls,
        target_path: str,
        retries: int = 2,
        retry_delay: float = 0.12,
    ) -> tuple[bool, Optional[int], Optional[int], bool]:
        """Esegue l'operazione di sonda di verifica sistema operativo scrittura access (`_probe_os_write_access`) di `BreakfastWeeklyExcelManager`.

        Args:
            target_path (str): Percorso sul filesystem per destinazione / target percorso (`target_path`).
            retries (int): Parametro relativo a nuovi tentativi (`retries`).
            retry_delay (float): Parametro relativo a nuovo tentativo ritardo (`retry_delay`).

        Returns:
            tuple[bool, Optional[int], Optional[int], bool]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _probe_os_write_access(
            target_path,
            retries=retries,
            retry_delay=retry_delay,
            diag_fn=cls._diagnose_windows_write_error,
        )

    @classmethod
    def remove_orphan_office_lock(cls, file_path: str, lock_path: str) -> bool:
        """Rimuove o azzera orfano Microsoft Office / Excel lock di concorrenza (`remove_orphan_office_lock`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            lock_path (str): Percorso sul filesystem per lock di concorrenza percorso (`lock_path`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return _remove_orphan_office_lock(
            file_path, lock_path, probe_fn=cls._probe_os_write_access
        )

    @classmethod
    def check_excel_file_status(
        cls,
        file_path: str,
        ignore_own_lock: bool = False,
        require_write: bool = True,
        ignore_orphan_office_locks: bool = False,
    ) -> dict[str, Any]:
        """Verifica e valida Excel file stato (`check_excel_file_status`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            ignore_own_lock (bool): Parametro relativo a esclusione own lock di concorrenza (`ignore_own_lock`).
            require_write (bool): Parametro relativo a richiesta scrittura (`require_write`).
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return _check_excel_file_status(
            file_path,
            ignore_own_lock=ignore_own_lock,
            require_write=require_write,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            cls=cls,
        )

    @classmethod
    def check_excel_file_available(
        cls,
        file_path: str,
        ignore_own_lock: bool = False,
        require_write: bool = True,
        ignore_orphan_office_locks: bool = False,
    ) -> tuple[bool, str]:
        """Verifica e valida Excel file disponibili (`check_excel_file_available`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            ignore_own_lock (bool): Parametro relativo a esclusione own lock di concorrenza (`ignore_own_lock`).
            require_write (bool): Parametro relativo a richiesta scrittura (`require_write`).
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _check_excel_file_available(
            file_path,
            ignore_own_lock=ignore_own_lock,
            require_write=require_write,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            cls=cls,
        )

    @classmethod
    def _file_operation_lock(cls, file_path: str, ignore_orphan_office_locks: bool = False):
        """Esegue l'operazione di file operazione lock di concorrenza (`_file_operation_lock`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        return _file_operation_lock(
            file_path,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            cls=cls,
        )

    @classmethod
    def _atomic_save_workbook(
        cls,
        wb: Any,
        file_path: str,
        ignore_orphan_office_locks: bool = False,
    ) -> tuple[bool, str]:
        """Esegue l'operazione di atomico salvataggio cartella di lavoro Excel (`_atomic_save_workbook`) di `BreakfastWeeklyExcelManager`.

        Args:
            wb (Any): Cartella di lavoro Excel (`Workbook` di `openpyxl`).
            file_path (str): Percorso locale del file sul filesystem.
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _atomic_save_workbook(
            wb,
            file_path,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            cls=cls,
        )

    @staticmethod
    def _extract_box_count_from_pax(px_str: str) -> int:
        """Analizza ed estrae Breakfast Box conteggio da ospiti (pax) (`_extract_box_count_from_pax`) di `BreakfastWeeklyExcelManager`.

        Args:
            px_str (str): Stringa o testo per px stringa (`px_str`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return _extract_box_count_from_pax(px_str)

    @staticmethod
    def _build_merged_range_index(ws) -> dict[int, list[tuple[int, int, str]]]:
        """Costruisce e restituisce unito intervallo indice (`_build_merged_range_index`) di `BreakfastWeeklyExcelManager`.

        Args:
            ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.

        Returns:
            dict[int, list[tuple[int, int, str]]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return _build_merged_range_index(ws)

    @staticmethod
    def _clear_day_cell_block(
        ws,
        row_idx: int,
        col_start: int,
        merged_index: Optional[dict[int, list[tuple[int, int, str]]]] = None,
        *,
        empty_fill: Any = None,
        default_align: Any = None,
    ) -> None:
        """Rimuove o azzera giorno cella blocco (`_clear_day_cell_block`) di `BreakfastWeeklyExcelManager`.

        Args:
            ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
            row_idx (int): Valore numerico o indice per riga idx (`row_idx`).
            col_start (int): Parametro relativo a colonna avvio (`col_start`).
            merged_index (Optional[dict[int, list[tuple[int, int, str]]]]): Valore numerico o indice per unito indice (`merged_index`).
            empty_fill (Any): Parametro relativo a vuoto compilazione (`empty_fill`).
            default_align (Any): Parametro relativo a predefinito align (`default_align`).
        """
        _clear_day_cell_block(
            ws,
            row_idx,
            col_start,
            merged_index=merged_index,
            empty_fill=empty_fill,
            default_align=default_align,
        )

    @classmethod
    def _sheet_has_room_entries(cls, ws) -> bool:
        """Esegue l'operazione di foglio Excel presenza di camera voci (`_sheet_has_room_entries`) di `BreakfastWeeklyExcelManager`.

        Args:
            ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return _sheet_has_room_entries(ws)

    @classmethod
    def _sheet_has_other_days_entries(cls, ws, exclude_day: int = 0) -> bool:
        """Esegue l'operazione di foglio Excel presenza di other giorni voci (`_sheet_has_other_days_entries`) di `BreakfastWeeklyExcelManager`.

        Args:
            ws: Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
            exclude_day (int): Parametro relativo a exclude giorno (`exclude_day`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return _sheet_has_other_days_entries(ws, exclude_day=exclude_day)

    @classmethod
    def _resolve_target_worksheet(
        cls,
        wb: Any,
        service_date: Optional[date],
        target_day_int: int,
        adult_price: float,
        child_price: float,
        box_price: float,
        room_service_price: Optional[float] = None,
    ) -> Any:
        """Individua e risolve destinazione / target foglio di lavoro Excel (`_resolve_target_worksheet`) di `BreakfastWeeklyExcelManager`.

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
        return _resolve_target_worksheet(
            wb,
            service_date,
            target_day_int,
            adult_price,
            child_price,
            box_price,
            room_service_price=room_service_price,
        )

    @classmethod
    def _update_xlsx_file(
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
        """Aggiorna e sincronizza file Excel (.xlsx) file (`_update_xlsx_file`) di `BreakfastWeeklyExcelManager`.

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
        return _update_xlsx_file(
            cls,
            file_path,
            report,
            target_day,
            adult_price,
            child_price,
            box_price,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            explicit_extra_rows=explicit_extra_rows,
            room_service_price=room_service_price,
        )

    @classmethod
    def _populate_template_sheet(
        cls,
        ws: Any,
        adult_price: float,
        child_price: float,
        box_price: float,
        room_service_price: Optional[float] = None,
    ) -> None:
        """Compila e popola modello (template) foglio Excel (`_populate_template_sheet`) di `BreakfastWeeklyExcelManager`.

        Args:
            ws (Any): Foglio di lavoro (`Worksheet` di `openpyxl`) su cui operare.
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
        """
        _populate_template_sheet(
            ws,
            adult_price,
            child_price,
            box_price,
            room_service_price=room_service_price,
        )

    @classmethod
    def _create_fresh_workbook(
        cls,
        adult_price: float,
        child_price: float,
        box_price: float,
        sheet_title: str = "Foglio1",
        room_service_price: Optional[float] = None,
    ) -> Any:
        """Costruisce e restituisce nuovo cartella di lavoro Excel (`_create_fresh_workbook`) di `BreakfastWeeklyExcelManager`.

        Args:
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            sheet_title (str): Stringa o testo per foglio Excel titolo (`sheet_title`).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        return _create_fresh_workbook_impl(
            adult_price,
            child_price,
            box_price,
            sheet_title=sheet_title,
            room_service_price=room_service_price,
        )

    @classmethod
    def _update_csv_file(
        cls,
        file_path: str,
        report: BreakfastDayReport,
        target_day: int,
        adult_price: float,
        child_price: float,
        box_price: float,
        room_service_price: Optional[float] = None,
    ) -> tuple[bool, str]:
        """Aggiorna e sincronizza CSV file (`_update_csv_file`) di `BreakfastWeeklyExcelManager`.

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
        return _update_csv_file(
            cls,
            file_path,
            report,
            target_day,
            adult_price,
            child_price,
            box_price,
            room_service_price=room_service_price,
        )

    @classmethod
    def read_weekly_grid_data(
        cls,
        file_path: str,
        sheet_name: Optional[str] = None,
        sunday_date: Optional[date] = None,
    ) -> dict:
        """Recupera e restituisce settimanale griglia dati (`read_weekly_grid_data`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            sheet_name (Optional[str]): Stringa o testo per foglio Excel nome (`sheet_name`).
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.

        Returns:
            dict: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return _read_weekly_grid_data(cls, file_path, sheet_name=sheet_name, sunday_date=sunday_date)

    @classmethod
    def has_previous_week_data(
        cls,
        file_path: str,
        target_service_date: Optional[date] = None,
    ) -> bool:
        """Verifica la condizione relativa a precedente settimana dati (`has_previous_week_data`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            target_service_date (Optional[date]): Data o timestamp di riferimento per destinazione / target servizio data (`target_service_date`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return _has_previous_week_data(cls, file_path, target_service_date=target_service_date)

    @classmethod
    def archive_weekly_file(
        cls,
        file_path: str,
        sunday_date: Optional[date] = None,
        archive_dir: Optional[str] = None,
    ) -> tuple[bool, str]:
        """Esegue l'operazione di archivio settimanale file (`archive_weekly_file`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
            archive_dir (Optional[str]): Percorso della directory per archivio directory (`archive_dir`).

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _archive_weekly_file(file_path, sunday_date=sunday_date, archive_dir=archive_dir)

    @classmethod
    def reset_weekly_file(
        cls,
        file_path: str,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        ignore_orphan_office_locks: bool = False,
        room_service_price: Optional[float] = None,
    ) -> tuple[bool, str]:
        """Rimuove o azzera settimanale file (`reset_weekly_file`) di `BreakfastWeeklyExcelManager`.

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
        return _reset_weekly_file(
            cls,
            file_path,
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            room_service_price=room_service_price,
        )

    @classmethod
    def normalize_weekly_workbook(
        cls,
        file_path: str,
        reference_date: Optional[date] = None,
        backup: bool = True,
        ignore_orphan_office_locks: bool = False,
    ) -> tuple[bool, str]:
        """Normalizza e trasforma settimanale cartella di lavoro Excel (`normalize_weekly_workbook`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            reference_date (Optional[date]): Data o timestamp di riferimento per riferimento data (`reference_date`).
            backup (bool): Parametro relativo a backup (`backup`).
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _normalize_weekly_workbook(
            cls,
            file_path,
            reference_date=reference_date,
            backup=backup,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
        )

    @classmethod
    def render_weekly_grid_image(
        cls,
        file_path: str,
        output_image_path: str,
        hotel_name: Optional[str] = None,
        sunday_date: Optional[date] = None,
        image_renderer: Optional[ImageRendererFn] = None,
    ) -> tuple[bool, str, dict]:
        """Formatta e genera l'output per settimanale griglia immagine (`render_weekly_grid_image`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            output_image_path (str): Percorso sul filesystem per output immagine percorso (`output_image_path`).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
            image_renderer (Optional[ImageRendererFn]): Parametro relativo a immagine motore di rendering (`image_renderer`).

        Returns:
            tuple[bool, str, dict]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _render_weekly_grid_image(
            cls,
            file_path,
            output_image_path,
            hotel_name=hotel_name,
            sunday_date=sunday_date,
            image_renderer=image_renderer,
        )

    @classmethod
    def send_weekly_closing_email(
        cls,
        summary_stats: dict,
        image_path: str,
        excel_backup_path: Optional[str] = None,
        recipients: Optional[str] = None,
        hotel_name: Optional[str] = None,
        sunday_date: Optional[date] = None,
    ) -> tuple[bool, str]:
        """Invia o notifica settimanale chiusura email (`send_weekly_closing_email`) di `BreakfastWeeklyExcelManager`.

        Args:
            summary_stats (dict): Parametro relativo a riepilogo statistiche (`summary_stats`).
            image_path (str): Percorso sul filesystem per immagine percorso (`image_path`).
            excel_backup_path (Optional[str]): Percorso sul filesystem per Excel backup percorso (`excel_backup_path`).
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _send_weekly_closing_email(
            summary_stats=summary_stats,
            image_path=image_path,
            excel_backup_path=excel_backup_path,
            recipients=recipients,
            hotel_name=hotel_name,
            sunday_date=sunday_date,
        )

    @classmethod
    def needs_weekly_turnover(
        cls,
        file_path: str,
        target_service_date: date,
    ) -> bool:
        """Esegue l'operazione di needs settimanale turnover (`needs_weekly_turnover`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            target_service_date (date): Data o timestamp di riferimento per destinazione / target servizio data (`target_service_date`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return _needs_weekly_turnover(cls, file_path, target_service_date)

    @classmethod
    def apply_daily_report_to_weekly_file(
        cls,
        file_path: str,
        report: BreakfastDayReport,
        *,
        hotel_name: Optional[str] = None,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        room_service_price: Optional[float] = None,
        send_email: bool = False,
        ignore_orphan_office_locks: bool = False,
    ) -> tuple[bool, str, bool]:
        """Esegue la procedura di giornaliero report a settimanale file (`apply_daily_report_to_weekly_file`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
            send_email (bool): Parametro relativo a invio email (`send_email`).
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            tuple[bool, str, bool]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _apply_daily_report_to_weekly_file(
            cls,
            file_path,
            report,
            hotel_name=hotel_name,
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            room_service_price=room_service_price,
            send_email=send_email,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
        )

    @classmethod
    def execute_weekly_turnover(
        cls,
        file_path: str,
        monday_report: BreakfastDayReport,
        hotel_name: Optional[str] = None,
        sunday_date: Optional[date] = None,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        send_email: bool = True,
        ignore_orphan_office_locks: bool = False,
        room_service_price: Optional[float] = None,
    ) -> tuple[bool, str]:
        """Esegue la procedura di settimanale turnover (`execute_weekly_turnover`) di `BreakfastWeeklyExcelManager`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            monday_report (BreakfastDayReport): Parametro relativo a lunedì report (`monday_report`).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            send_email (bool): Parametro relativo a invio email (`send_email`).
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _execute_weekly_turnover(
            cls,
            file_path,
            monday_report,
            hotel_name=hotel_name,
            sunday_date=sunday_date,
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            send_email=send_email,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
            room_service_price=room_service_price,
        )


__all__ = [
    "BLANK_ROWS_BEFORE_TOTAL",
    "BreakfastWeeklyExcelManager",
    "CURRENCY_FORMAT",
    "DEFAULT_ROOM_SERVICE_PRICE",
    "HAS_OPENPYXL",
    "LOCK_STALE_SECONDS",
    "MONTHS_IT",
    "TOTAL_WEEKDAY_COLUMNS",
    "WEEKDAYS_IT",
    "ImageRendererFn",
    "build_default_weekly_grid",
    "get_weekday_column_indices",
    "register_qt_image_handler",
]
