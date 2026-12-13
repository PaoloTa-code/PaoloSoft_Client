"""Modulo `features/night_audit/domain.py` (Thin Client) con costanti, multiselezione e formattatori per il Controllo Addebiti."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import calendar
from typing import Any, Iterable, Optional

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

DEPT_SHORT_LABELS_IT: dict[str, str] = {
    DEPT_BAR: "Bar",
    DEPT_RESTAURANT: "Rist.",
    DEPT_POOL_BAR: "Pisc.",
    DEPT_EXTRA_BREAKFAST: "Colaz.",
}

DATE_RANGE_PRESETS: tuple[tuple[str, str], ...] = (
    ("yesterday", "Ieri (giornata singola)"),
    ("today", "Oggi (giornata singola)"),
    ("last_7_days", "Ultimi 7 giorni (fino a ieri)"),
    ("previous_week", "Settimana scorsa (Lun – Dom)"),
    ("current_month", "Mese corrente (dal 1° a ieri/oggi)"),
    ("previous_month", "Mese scorso (intero mese)"),
    ("last_n_days", "Ultimi N giorni personalizzati"),
)

SCOPE_TARGET_DEPARTMENT = "target_department"
SCOPE_SUSPECT_OTHER_DEPARTMENT = "suspect_other_department"
SCOPE_OTHER_DEPARTMENT = "other_department"

STATUS_OPEN = "OPEN"
STATUS_CLOSED = "CLOSED"


def normalize_selected_departments(raw: Optional[Iterable[str]]) -> tuple[str, ...]:
    """Normalizza l'elenco dei reparti attivi preservando l'ordine canonico (`normalize_selected_departments`).

    Se `raw` è `None`, vuoto o privo di chiavi valide, restituisce tutti e 4 i reparti target.

    Args:
        raw (Optional[Iterable[str]]): Chiavi reparto selezionate (es. `['bar', 'restaurant']`).

    Returns:
        tuple[str, ...]: Tupla non vuota di chiavi canoniche in `TARGET_DEPT_KEYS`.
    """
    if raw is None:
        return TARGET_DEPT_KEYS
    if isinstance(raw, str):
        tokens = [t.strip().lower() for t in raw.replace(";", ",").split(",") if t.strip()]
    else:
        tokens = [str(t or "").strip().lower() for t in raw if str(t or "").strip()]
    wanted = set(tokens)
    ordered = tuple(k for k in TARGET_DEPT_KEYS if k in wanted)
    return ordered if ordered else TARGET_DEPT_KEYS


def format_selected_departments_label(
    selected_departments: Optional[Iterable[str]],
    *,
    short: bool = False,
) -> str:
    """Restituisce l'etichetta leggibile del sottoinsieme di reparti selezionati (`format_selected_departments_label`).

    Args:
        selected_departments (Optional[Iterable[str]]): Elenco reparti selezionati.
        short (bool): Se `True`, usa etichette compatte per badge/colonne strette (es. `'Bar, Rist.'`).

    Returns:
        str: `'Tutti i reparti'` se tutti e 4 sono attivi, altrimenti l'elenco separato da virgole.
    """
    norm = normalize_selected_departments(selected_departments)
    if len(norm) == len(TARGET_DEPT_KEYS):
        return "Tutti i reparti"
    labels = DEPT_SHORT_LABELS_IT if short else DEPT_LABELS_IT
    return ", ".join(labels.get(k, k) for k in norm)


def format_bill_account_label(
    is_bill_open: bool,
    bill_document_label: str = "",
) -> str:
    """Formatta lo stato del conto per la colonna UI e i report (`format_bill_account_label`).

    Args:
        is_bill_open (bool): `True` se il conto è ancora aperto sul PMS.
        bill_document_label (str): Sigla fiscale italiana formattata (es. `'SC5159/2026'`, `'FT2005/2026'`).

    Returns:
        str: `'Aperto'`, `'Conto Chiuso - SC5159/2026'` oppure `'Conto Chiuso'`.
    """
    if is_bill_open:
        return "Aperto"
    doc_lbl = str(bill_document_label or "").strip()
    if doc_lbl:
        return f"Conto Chiuso - {doc_lbl}"
    return "Conto Chiuso"


def item_in_selected_departments(
    item: Any,
    selected_departments: Optional[Iterable[str]],
    *,
    include_other_departments: bool = False,
) -> bool:
    """Verifica se una riga addebito rientra nel perimetro dei reparti selezionati (`item_in_selected_departments`).

    Args:
        item (Any): Dizionario serializzato di riga addebito.
        selected_departments (Optional[Iterable[str]]): Reparti attivi nella verifica o nel report.
        include_other_departments (bool): Se `True`, include anche le righe `'other_department'`.

    Returns:
        bool: `True` se la riga va inclusa nella vista/report, `False` se appartiene a un reparto escluso.
    """
    selected_set = set(normalize_selected_departments(selected_departments))
    if isinstance(item, dict):
        is_removed = bool(item.get("is_removed_from_pms"))
        scope = str(item.get("scope_kind") or SCOPE_TARGET_DEPARTMENT)
        assigned = str(item.get("assigned_dept_key") or "")
        expected = str(item.get("expected_dept_key") or "")
        checked = bool(item.get("checked"))
    else:
        is_removed = bool(getattr(item, "is_removed_from_pms", False))
        scope = str(getattr(item, "scope_kind", SCOPE_TARGET_DEPARTMENT) or SCOPE_TARGET_DEPARTMENT)
        assigned = str(getattr(item, "assigned_dept_key", "") or "")
        expected = str(getattr(item, "expected_dept_key", "") or "")
        checked = bool(getattr(item, "checked", False))

    if is_removed:
        return False
    if scope == SCOPE_TARGET_DEPARTMENT:
        if assigned in selected_set:
            return True
        if expected and expected in selected_set:
            return True
        return False
    if scope == SCOPE_SUSPECT_OTHER_DEPARTMENT:
        if not expected:
            return True
        return expected in selected_set
    return bool(include_other_departments or checked)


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


def resolve_night_audit_date_range(
    preset: str = "yesterday",
    *,
    reference_date: Optional[date] = None,
    last_n_days: int = 7,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> tuple[date, date]:
    """Risolve l'intervallo `[start_date, end_date]` da un preset relativo o da date esplicite (`resolve_night_audit_date_range`).

    Args:
        preset (str): Identificativo preset (`yesterday`, `today`, `last_7_days`, `previous_week`,
            `current_month`, `previous_month`, `last_n_days`).
        reference_date (Optional[date]): Data di riferimento (default `date.today()`).
        last_n_days (int): Numero giorni usato quando `preset == 'last_n_days'` (`1..365`).
        start_date (Optional[date]): Data iniziale esplicita opzionale.
        end_date (Optional[date]): Data finale esplicita opzionale.

    Returns:
        tuple[date, date]: Coppia ordinata `(data_inizio, data_fine)` inclusiva.
    """
    if start_date is not None or end_date is not None:
        s = start_date or end_date or (reference_date or date.today())
        e = end_date or start_date or s
        return (min(s, e), max(s, e))

    today = reference_date or date.today()
    yesterday = today - timedelta(days=1)
    key = str(preset or "yesterday").strip().lower()

    if key == "today":
        return today, today
    if key == "last_7_days":
        return yesterday - timedelta(days=6), yesterday
    if key == "previous_week":
        this_monday = today - timedelta(days=today.weekday())
        prev_monday = this_monday - timedelta(days=7)
        prev_sunday = this_monday - timedelta(days=1)
        return prev_monday, prev_sunday
    if key == "current_month":
        first = date(today.year, today.month, 1)
        end_d = yesterday if today.day > 1 else today
        return first, end_d
    if key == "previous_month":
        if today.month == 1:
            py, pm = today.year - 1, 12
        else:
            py, pm = today.year, today.month - 1
        last_day = calendar.monthrange(py, pm)[1]
        return date(py, pm, 1), date(py, pm, last_day)
    if key == "last_n_days":
        n = max(1, min(365, int(last_n_days or 7)))
        return yesterday - timedelta(days=n - 1), yesterday
    return yesterday, yesterday
