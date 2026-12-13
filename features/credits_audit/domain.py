"""Modulo `features/credits_audit/domain.py` con costanti, helper puri e totali del Controllo Accrediti (Client)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Iterable, Optional

GROUP_CARDS_POS = "cards_pos"
GROUP_BANK_TRANSFER = "bank_transfer"
GROUP_CASH = "cash"
GROUP_OTHER = "other"

TARGET_GROUP_KEYS: tuple[str, ...] = (
    GROUP_CARDS_POS,
    GROUP_BANK_TRANSFER,
    GROUP_CASH,
    GROUP_OTHER,
)

DEFAULT_SELECTED_GROUPS: tuple[str, ...] = (
    GROUP_CARDS_POS,
    GROUP_OTHER,
)

GROUP_LABELS_IT: dict[str, str] = {
    GROUP_CARDS_POS: "Carte & POS",
    GROUP_BANK_TRANSFER: "Bonifici",
    GROUP_CASH: "Contanti",
    GROUP_OTHER: "Altri",
}

GROUP_SHORT_LABELS_IT: dict[str, str] = {
    GROUP_CARDS_POS: "POS",
    GROUP_BANK_TRANSFER: "Bonif.",
    GROUP_CASH: "Cont.",
    GROUP_OTHER: "Altri",
}

STATUS_OPEN = "OPEN"
STATUS_CLOSED = "CLOSED"

TEYA_MATCH_NONE = "NONE"
TEYA_MATCH_MATCHED = "MATCHED"
TEYA_MATCH_CIRCUIT_MISMATCH = "CIRCUIT_MISMATCH"
TEYA_MATCH_NOT_FOUND = "NOT_FOUND"


def normalize_selected_groups(
    raw: Optional[Iterable[str]],
    *,
    default: tuple[str, ...] = DEFAULT_SELECTED_GROUPS,
) -> tuple[str, ...]:
    """Normalizza l'elenco dei gruppi attivi preservando l'ordine canonico (`normalize_selected_groups`).

    Args:
        raw (Optional[Iterable[str]]): Chiavi gruppo selezionate.
        default (tuple[str, ...]): Selezione predefinita di fallback (`('cards_pos', 'other')`).

    Returns:
        tuple[str, ...]: Tupla ordinata non vuota in `TARGET_GROUP_KEYS`.
    """
    if raw is None:
        return default
    if isinstance(raw, str):
        tokens = [t.strip().lower() for t in raw.replace(";", ",").split(",") if t.strip()]
    else:
        tokens = [str(t or "").strip().lower() for t in raw if str(t or "").strip()]
    wanted = set(tokens)
    ordered = tuple(k for k in TARGET_GROUP_KEYS if k in wanted)
    return ordered if ordered else default


def format_selected_groups_label(
    selected_groups: Optional[Iterable[str]],
    *,
    short: bool = False,
) -> str:
    """Restituisce l'etichetta leggibile del sottoinsieme di gruppi selezionati (`format_selected_groups_label`).

    Args:
        selected_groups (Optional[Iterable[str]]): Gruppi selezionati.
        short (bool): Se `True`, usa etichette compatte.

    Returns:
        str: `'Tutti i gruppi'` oppure elenco separato da virgole.
    """
    norm = normalize_selected_groups(selected_groups)
    if len(norm) == len(TARGET_GROUP_KEYS):
        return "Tutti i gruppi"
    labels = GROUP_SHORT_LABELS_IT if short else GROUP_LABELS_IT
    return ", ".join(labels.get(k, k) for k in norm)


def item_in_selected_groups(
    item: Any,
    selected_groups: Optional[Iterable[str]],
) -> bool:
    """Verifica se una riga accredito rientra nei gruppi selezionati (`item_in_selected_groups`).

    Args:
        item (Any): Dizionario o oggetto riga accredito.
        selected_groups (Optional[Iterable[str]]): Gruppi attivi.

    Returns:
        bool: `True` se la riga è inclusa nella vista/report.
    """
    selected_set = set(normalize_selected_groups(selected_groups))
    if isinstance(item, dict):
        is_removed = bool(item.get("is_removed_from_pms"))
        assigned = str(item.get("assigned_group_key") or GROUP_OTHER)
    else:
        is_removed = bool(getattr(item, "is_removed_from_pms", False))
        assigned = str(getattr(item, "assigned_group_key", GROUP_OTHER) or GROUP_OTHER)
    if is_removed:
        return False
    return assigned in selected_set


def format_eur_it(cents: int) -> str:
    """Formatta un importo espresso in centesimi interi in valuta italiana (`format_eur_it`).

    Args:
        cents (int): Importo in centesimi interi.

    Returns:
        str: Stringa formattata in stile italiano (es. `'€ 248,50'`).
    """
    sign = "-" if int(cents) < 0 else ""
    abs_cents = abs(int(cents))
    euros = abs_cents // 100
    rem = abs_cents % 100
    euro_str = f"{euros:,}".replace(",", ".")
    return f"{sign}€ {euro_str},{rem:02d}"


def format_post_it_summary(audit_date: date | str, checked_cents: int) -> str:
    """Costruisce la riga principale del Post-it del mazzo giornaliero (`format_post_it_summary`).

    Args:
        audit_date (date | str): Data della giornata controllata.
        checked_cents (int): Totale verificato/spuntato in centesimi.

    Returns:
        str: Stringa nel formato `'dd/MM/yyyy Totale: € X,XX'`.
    """
    if isinstance(audit_date, str):
        dt = datetime.strptime(audit_date.strip()[:10], "%Y-%m-%d").date()
    else:
        dt = audit_date
    return f"{dt.strftime('%d/%m/%Y')} Totale: {format_eur_it(checked_cents)}"


def format_post_it_breakdown(
    items: Iterable[Any],
    selected_groups: Optional[Iterable[str]] = None,
    *,
    only_checked: bool = True,
) -> str:
    """Costruisce la sottoriga compatta per circuito/metodo sotto il Post-it (`format_post_it_breakdown`).

    Args:
        items (Iterable[Any]): Righe accredito della sessione.
        selected_groups (Optional[Iterable[str]]): Gruppi attivi.
        only_checked (bool): Se `True`, somma solo le righe spuntate.

    Returns:
        str: Sottoriga tipo `'Mastercard: € 620,00 • Visa: € 420,50'` oppure `''`.
    """
    by_method: dict[str, int] = {}
    for it in items or ():
        if not item_in_selected_groups(it, selected_groups):
            continue
        checked = bool(it.get("checked") if isinstance(it, dict) else getattr(it, "checked", False))
        if only_checked and not checked:
            continue
        method = str(
            (it.get("payment_active_name") if isinstance(it, dict) else getattr(it, "payment_active_name", ""))
            or "Altro"
        ).strip()
        cents = int((it.get("amount_cents") if isinstance(it, dict) else getattr(it, "amount_cents", 0)) or 0)
        by_method[method] = by_method.get(method, 0) + cents
    if not by_method:
        return ""
    ordered = sorted(by_method.items(), key=lambda kv: (-abs(kv[1]), kv[0]))
    return " • ".join(f"{name}: {format_eur_it(cents)}" for name, cents in ordered)


def resolve_default_audit_date(
    hotel_date: Optional[date] = None,
    now_local: Optional[datetime] = None,
) -> date:
    """Determina la data predefinita del Controllo Accrediti (`resolve_default_audit_date`).

    Args:
        hotel_date (Optional[date]): Data alberghiera corrente PMS, se disponibile.
        now_local (Optional[datetime]): Data/ora locale di riferimento.

    Returns:
        date: Data operativa proposta.
    """
    if hotel_date is not None:
        return hotel_date
    now = now_local or datetime.now()
    if now.hour < 6:
        return (now - timedelta(days=1)).date()
    return now.date()


def compute_credits_audit_totals(
    items: Iterable[dict[str, Any]],
    unmatched_entries: Iterable[dict[str, Any]] = (),
    selected_groups: Optional[Iterable[str]] = None,
) -> dict[str, Any]:
    """Calcola subtotali per gruppo, per metodo/circuito, Post-it e quadratura (`compute_credits_audit_totals`).

    Args:
        items (Iterable[dict[str, Any]]): Righe accredito serializzate.
        unmatched_entries (Iterable[dict[str, Any]]): Anomalie manuali serializzate.
        selected_groups (Optional[Iterable[str]]): Gruppi attivi nella vista.

    Returns:
        dict[str, Any]: Totali e breakdown in centesimi interi.
    """
    norm_selected = normalize_selected_groups(selected_groups)
    selected_set = set(norm_selected)

    by_group: dict[str, dict[str, Any]] = {
        gk: {
            "group_key": gk,
            "label": GROUP_LABELS_IT[gk],
            "pms_cents": 0,
            "checked_cents": 0,
            "count": 0,
            "checked_count": 0,
            "included": gk in selected_set,
        }
        for gk in TARGET_GROUP_KEYS
    }
    by_method: dict[str, dict[str, Any]] = {}

    total_pms_cents = 0
    total_checked_cents = 0
    items_count = 0
    checked_count = 0
    teya_alert_count = 0
    draft_count = 0
    refund_count = 0

    for it in items or ():
        if bool(it.get("is_removed_from_pms")):
            continue
        gk = str(it.get("assigned_group_key") or GROUP_OTHER)
        if gk not in by_group:
            gk = GROUP_OTHER
        cents = int(it.get("amount_cents") or 0)
        checked = bool(it.get("checked"))
        method_name = str(it.get("payment_active_name") or "Altro").strip()

        slot = by_group[gk]
        slot["pms_cents"] += cents
        slot["count"] += 1
        if checked:
            slot["checked_cents"] += cents
            slot["checked_count"] += 1

        if gk not in selected_set:
            continue

        total_pms_cents += cents
        items_count += 1
        if checked:
            total_checked_cents += cents
            checked_count += 1
        if bool(it.get("has_teya_alert")):
            teya_alert_count += 1
        if bool(it.get("is_draft")):
            draft_count += 1
        if bool(it.get("is_refund")):
            refund_count += 1

        m_slot = by_method.setdefault(
            method_name,
            {
                "method_name": method_name,
                "group_key": gk,
                "group_label": GROUP_LABELS_IT.get(gk, "Altri"),
                "pms_cents": 0,
                "checked_cents": 0,
                "count": 0,
                "checked_count": 0,
            },
        )
        m_slot["pms_cents"] += cents
        m_slot["count"] += 1
        if checked:
            m_slot["checked_cents"] += cents
            m_slot["checked_count"] += 1

    unmatched_count = 0
    unmatched_total_cents = 0
    for u in unmatched_entries or ():
        ugk = str(u.get("group_key") or GROUP_OTHER)
        if ugk in TARGET_GROUP_KEYS and ugk not in selected_set:
            continue
        unmatched_count += 1
        unmatched_total_cents += int(u.get("amount_cents") or 0)

    sorted_methods = sorted(by_method.values(), key=lambda m: (-abs(m["pms_cents"]), m["method_name"]))

    return {
        "selected_groups": list(norm_selected),
        "total_pms_cents": total_pms_cents,
        "total_checked_cents": total_checked_cents,
        "delta_cents": total_checked_cents - total_pms_cents,
        "items_count": items_count,
        "checked_count": checked_count,
        "teya_alert_count": teya_alert_count,
        "draft_count": draft_count,
        "refund_count": refund_count,
        "unmatched_count": unmatched_count,
        "unmatched_total_cents": unmatched_total_cents,
        "by_group": by_group,
        "by_method": sorted_methods,
    }
