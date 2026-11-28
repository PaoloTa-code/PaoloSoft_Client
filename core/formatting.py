"""Modulo `core/formatting.py` dedicato a formattazione (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

from datetime import date, datetime

MONTH_NAMES_IT: tuple[str, ...] = (
    "",
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)

MONTH_NAMES_IT_TITLE: tuple[str, ...] = (
    "",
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
)

WEEKDAY_NAMES_IT: tuple[str, ...] = (
    "lunedì",
    "martedì",
    "mercoledì",
    "giovedì",
    "venerdì",
    "sabato",
    "domenica",
)

WEEKDAY_NAMES_IT_TITLE: tuple[str, ...] = (
    "Lunedì",
    "Martedì",
    "Mercoledì",
    "Giovedì",
    "Venerdì",
    "Sabato",
    "Domenica",
)

WEEKDAY_SHORT_IT: tuple[str, ...] = (
    "lun",
    "mar",
    "mer",
    "gio",
    "ven",
    "sab",
    "dom",
)

WEEKDAY_SHORT_IT_TITLE: tuple[str, ...] = (
    "Lun",
    "Mar",
    "Mer",
    "Gio",
    "Ven",
    "Sab",
    "Dom",
)


def format_italian_date(d: date | datetime) -> str:
    """Formatta e genera l'output per italiano data (`format_italian_date`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        d (date | datetime): Parametro relativo a d (`d`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return f"{WEEKDAY_NAMES_IT_TITLE[d.weekday()]} {d.day} {MONTH_NAMES_IT_TITLE[d.month]} {d.year}"
