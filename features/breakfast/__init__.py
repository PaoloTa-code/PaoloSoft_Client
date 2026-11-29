"""Modulo `features/breakfast/__init__.py` dedicato a inizializzazione (del modulo Report Colazioni)."""
import importlib.util

from features.breakfast.config import (
    DEFAULT_BREAKFAST_ADULT_PRICE,
    DEFAULT_BREAKFAST_BOX_PRICE,
    DEFAULT_BREAKFAST_CHILD_PRICE,
    DEFAULT_BREAKFAST_EMAIL_TEMPLATE,
    DEFAULT_BREAKFAST_MIN_ADULT_AGE,
    DEFAULT_BREAKFAST_MIN_CHILD_AGE,
    DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE,
    DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE,
    DEFAULT_BREAKFAST_WEEKLY_SUMMARY_SUBJECT,
    get_breakfast_adult_price,
    get_breakfast_box_price,
    get_breakfast_child_price,
    get_breakfast_email_recipients,
    get_breakfast_email_template,
    get_breakfast_excel_path,
    get_breakfast_min_adult_age,
    get_breakfast_min_child_age,
    get_breakfast_room_service_price,
    get_breakfast_update_email_template,
    get_breakfast_weekly_summary_recipients,
    get_breakfast_weekly_summary_subject,
    set_breakfast_adult_price,
    set_breakfast_box_price,
    set_breakfast_child_price,
    set_breakfast_email_recipients,
    set_breakfast_email_template,
    set_breakfast_excel_path,
    set_breakfast_min_adult_age,
    set_breakfast_min_child_age,
    set_breakfast_room_service_price,
    set_breakfast_update_email_template,
    set_breakfast_weekly_summary_recipients,
    set_breakfast_weekly_summary_subject,
)
from features.breakfast.cruscotto_mapper import (
    TeamSystemBreakfastManager,
    extract_breakfast_report,
)
from features.breakfast.domain import (
    BreakfastDayReport,
    BreakfastDiffRoomEntry,
    BreakfastForecastDay,
    BreakfastGuestItem,
    BreakfastReportDiff,
    BreakfastRoomChange,
    BreakfastRoomItem,
    apply_manual_breakfast_overrides,
    build_breakfast_pms_charges,
    compute_breakfast_diff,
    compute_breakfast_pax_breakdown,
    compute_guest_age,
    normalize_breakfast_room_key,
)
def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza la presenza di un modulo DB opzionale escludendo namespace residui (`_has_module_spec`).

    Args:
        module_name (str): Nome del modulo da controllare.

    Returns:
        bool: `True` se disponibile come modulo reale nel runtime corrente.
    """
    try:
        spec = importlib.util.find_spec(module_name)
        return spec is not None and bool(getattr(spec, "origin", None))
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


if _has_module_spec("sqlalchemy") and _has_module_spec("core.db.base"):
    from features.breakfast.ledger_store import (
        BreakfastDailyEntryModel,
        BreakfastDailyLedgerModel,
        BreakfastLedgerStore,
        parse_weekly_sheet_monday,
    )
else:
    BreakfastDailyEntryModel = None  # type: ignore[assignment]
    BreakfastDailyLedgerModel = None  # type: ignore[assignment]
    BreakfastLedgerStore = None  # type: ignore[assignment]

    def parse_weekly_sheet_monday(*_args, **_kwargs):  # type: ignore[no-redef]
        """Stub Thin Client per `parse_weekly_sheet_monday` quando il layer ORM DB è assente.

        Args:
            *_args: Argomenti posizionali ignorati nello stub Client.
            **_kwargs: Argomenti nominali ignorati nello stub Client.

        Returns:
            None: Nessun parsing Excel locale sul Thin Client.
        """
        return None
from features.breakfast.excel_manager import (
    BreakfastWeeklyExcelManager,
    CURRENCY_FORMAT,
    HAS_OPENPYXL,
    TOTAL_WEEKDAY_COLUMNS,
    WEEKDAYS_IT,
    build_default_weekly_grid,
    get_weekday_column_indices,
    register_qt_image_handler,
)
from features.breakfast.pdf_export import (
    BreakfastPdfGenerator,
    MONTH_NAMES_IT,
    WEEKDAY_NAMES_IT,
    register_qt_print_handlers,
)

__all__ = [
    "BreakfastDailyEntryModel",
    "BreakfastDailyLedgerModel",
    "BreakfastDayReport",
    "BreakfastDiffRoomEntry",
    "BreakfastGuestItem",
    "BreakfastLedgerStore",
    "BreakfastPdfGenerator",
    "BreakfastReportDiff",
    "BreakfastRoomChange",
    "BreakfastRoomItem",
    "BreakfastWeeklyExcelManager",
    "CURRENCY_FORMAT",
    "DEFAULT_BREAKFAST_ADULT_PRICE",
    "DEFAULT_BREAKFAST_BOX_PRICE",
    "DEFAULT_BREAKFAST_CHILD_PRICE",
    "DEFAULT_BREAKFAST_EMAIL_TEMPLATE",
    "DEFAULT_BREAKFAST_MIN_ADULT_AGE",
    "DEFAULT_BREAKFAST_MIN_CHILD_AGE",
    "DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE",
    "DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE",
    "DEFAULT_BREAKFAST_WEEKLY_SUMMARY_SUBJECT",
    "HAS_OPENPYXL",
    "MONTH_NAMES_IT",
    "TOTAL_WEEKDAY_COLUMNS",
    "TeamSystemBreakfastManager",
    "WEEKDAYS_IT",
    "WEEKDAY_NAMES_IT",
    "build_default_weekly_grid",
    "compute_breakfast_diff",
    "compute_guest_age",
    "extract_breakfast_report",
    "get_breakfast_adult_price",
    "get_breakfast_box_price",
    "get_breakfast_child_price",
    "get_breakfast_email_recipients",
    "get_breakfast_email_template",
    "get_breakfast_excel_path",
    "get_breakfast_min_adult_age",
    "get_breakfast_min_child_age",
    "get_breakfast_room_service_price",
    "get_breakfast_update_email_template",
    "get_breakfast_weekly_summary_recipients",
    "get_breakfast_weekly_summary_subject",
    "get_weekday_column_indices",
    "normalize_breakfast_room_key",
    "parse_weekly_sheet_monday",
    "register_qt_image_handler",
    "register_qt_print_handlers",
    "set_breakfast_adult_price",
    "set_breakfast_box_price",
    "set_breakfast_child_price",
    "set_breakfast_email_recipients",
    "set_breakfast_email_template",
    "set_breakfast_excel_path",
    "set_breakfast_min_adult_age",
    "set_breakfast_min_child_age",
    "set_breakfast_room_service_price",
    "set_breakfast_update_email_template",
    "set_breakfast_weekly_summary_recipients",
    "set_breakfast_weekly_summary_subject",
]
