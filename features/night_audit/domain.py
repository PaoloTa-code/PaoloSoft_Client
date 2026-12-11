"""Modulo `features/night_audit/domain.py` (Thin Client) con costanti e formattatori per il Controllo Addebiti."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

DEPT_BAR = "bar"
DEPT_RESTAURANT = "restaurant"
DEPT_POOL_BAR = "pool_bar"
DEPT_EXTRA_BREAKFAST = "extra_breakfast"

TARGET_DEPT_KEYS: tuple[str, ...] = (
    DEPT_BAR,
    DEPT_RESTAURANT,
    DEPT_POOL_BAR,
    DEPT_EXTRA_BREAKFAST,
)

DEPT_LABELS_IT: dict[str, str] = {
    DEPT_BAR: "Bar",
    DEPT_RESTAURANT: "Ristorante",
    DEPT_POOL_BAR: "Bar Piscina",
    DEPT_EXTRA_BREAKFAST: "Colazioni Extra",
}

SCOPE_TARGET_DEPARTMENT = "target_department"
SCOPE_SUSPECT_OTHER_DEPARTMENT = "suspect_other_department"
SCOPE_OTHER_DEPARTMENT = "other_department"

STATUS_OPEN = "OPEN"
STATUS_CLOSED = "CLOSED"


def format_eur_it(cents: int) -> str:
    """Formatta un importo espresso in centesimi interi in valuta italiana (`format_eur_it`).

    Args:
        cents (int): Importo in centesimi interi.

    Returns:
        str: Stringa formattata es. `'€ 248,50'`.
    """
    sign = "-" if int(cents) < 0 else ""
    abs_cents = abs(int(cents))
    euros = abs_cents // 100
    rem = abs_cents % 100
    euro_str = f"{euros:,}".replace(",", ".")
    return f"{sign}€ {euro_str},{rem:02d}"


def format_post_it_summary(audit_date: date | str, checked_cents: int) -> str:
    """Costruisce la stringa pronta da trascrivere sul post-it del mazzo giornaliero (`format_post_it_summary`).

    Args:
        audit_date (date | str): Data della giornata controllata (`date` o stringa ISO `YYYY-MM-DD`).
        checked_cents (int): Totale verificato in centesimi interi.

    Returns:
        str: Testo pronto per il post-it, es. `'11/12/2026 Totale: € 248,50'`.
    """
    if isinstance(audit_date, str):
        dt = datetime.strptime(audit_date.strip()[:10], "%Y-%m-%d").date()
    else:
        dt = audit_date
    return f"{dt.strftime('%d/%m/%Y')} Totale: {format_eur_it(checked_cents)}"


def resolve_default_audit_date(
    hotel_date: Optional[date] = None,
    now_local: Optional[datetime] = None,
) -> date:
    """Calcola la data predefinita del controllo notturno in base a `hotelDate` o all'orario locale (`resolve_default_audit_date`).

    Args:
        hotel_date (Optional[date]): Eventuale data alberghiera del PMS.
        now_local (Optional[datetime]): Data/ora locale di riferimento.

    Returns:
        date: Data proposta per il turno notturno.
    """
    if hotel_date is not None:
        return hotel_date
    now = now_local or datetime.now()
    if now.hour < 6:
        return (now - timedelta(days=1)).date()
    return now.date()
