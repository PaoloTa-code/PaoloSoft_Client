"""Modulo `features/credits_audit/message_formatter.py` per rendering template Email/WhatsApp del Controllo Accrediti."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional

from features.credits_audit.domain import (
    GROUP_LABELS_IT,
    TARGET_GROUP_KEYS,
    format_eur_it,
    format_post_it_breakdown,
    format_post_it_summary,
    format_selected_groups_label,
    normalize_selected_groups,
)

DEFAULT_CREDITS_AUDIT_EMAIL_SUBJECT = "Controllo Accrediti & Incassi {nome_hotel} - {data}"
DEFAULT_CREDITS_AUDIT_EMAIL_TEMPLATE = (
    "Buongiorno,\n\n"
    "di seguito il riepilogo del controllo accrediti e incassi per il giorno {data}:\n\n"
    "• Post-it mazzo: {totale_post_it}\n"
    "• Dettaglio circuiti/metodi spuntati: {dettaglio_circuiti}\n"
    "• Totale PMS ({gruppi_inclusi}): {totale_pms} | Differenza: {delta}\n"
    "• Righe spuntate: {spuntati}\n\n"
    "Subtotali per gruppo:\n{subtotali_gruppi}\n\n"
    "{blocco_anomalie}"
    "{note_turno}\n"
    "Cordiali saluti,\n{nome_hotel}"
)
DEFAULT_CREDITS_AUDIT_WHATSAPP_TEMPLATE = (
    "*Controllo Accrediti {data}*\n"
    "📌 {totale_post_it}\n"
    "{dettaglio_circuiti}\n"
    "PMS: {totale_pms} | Delta: {delta} ({spuntati})\n"
    "{subtotali_gruppi}\n"
    "{blocco_anomalie}"
    "{note_turno}"
)


def _fmt_date_it(iso_str: str) -> str:
    """Formatta una data ISO `YYYY-MM-DD` in `dd/MM/yyyy` (`_fmt_date_it`).

    Args:
        iso_str (str): Stringa data ISO.

    Returns:
        str: Data formattata in italiano.
    """
    raw = str(iso_str or "").strip()[:10]
    try:
        return datetime.strptime(raw, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return raw


def build_credits_audit_message_context(
    session_data: dict[str, Any],
    *,
    hotel_name: str = "",
    selected_groups: Optional[Iterable[str]] = None,
) -> dict[str, str]:
    """Costruisce il dizionario segnaposto per Email/WhatsApp della verifica giornaliera (`build_credits_audit_message_context`).

    Args:
        session_data (dict[str, Any]): Payload sessione serializzato.
        hotel_name (str): Nome struttura alberghiera.
        selected_groups (Optional[Iterable[str]]): Eventuale filtro gruppi attivo.

    Returns:
        dict[str, str]: Mappa `segnaposto -> testo`.
    """
    audit_date = str(session_data.get("audit_date") or "")[:10]
    norm_g = normalize_selected_groups(selected_groups or session_data.get("selected_groups"))
    totals = session_data.get("totals") or {}
    items = session_data.get("items") or []
    unmatched = session_data.get("unmatched_entries") or []

    checked_cents = int(totals.get("total_checked_cents") or 0)
    pms_cents = int(totals.get("total_pms_cents") or 0)
    delta_cents = int(totals.get("delta_cents") or (checked_cents - pms_cents))
    checked_n = int(totals.get("checked_count") or 0)
    items_n = int(totals.get("items_count") or 0)

    breakdown = format_post_it_breakdown(items, norm_g, only_checked=True) or "Nessuna riga spuntata"

    by_group = totals.get("by_group") or {}
    sub_lines: list[str] = []
    for gk in norm_g:
        gslot = by_group.get(gk) or {}
        sub_lines.append(
            f"- {GROUP_LABELS_IT[gk]}: spuntato {format_eur_it(int(gslot.get('checked_cents') or 0))} "
            f"/ PMS {format_eur_it(int(gslot.get('pms_cents') or 0))} ({int(gslot.get('checked_count') or 0)}/{int(gslot.get('count') or 0)})"
        )

    unm_lines: list[str] = []
    for u in unmatched:
        ugk = str(u.get("group_key") or "other")
        if ugk in TARGET_GROUP_KEYS and ugk not in norm_g:
            continue
        unm_lines.append(
            f"- Cam. {u.get('room_number') or '-'} | {u.get('payment_method_label') or GROUP_LABELS_IT.get(ugk, ugk)} | "
            f"{format_eur_it(int(u.get('amount_cents') or 0))} ({u.get('description') or ''})"
        )
    blocco_anomalie = ""
    if unm_lines:
        blocco_anomalie = "Anomalie (scontrini/transazioni non su PMS):\n" + "\n".join(unm_lines) + "\n\n"

    notes = str(session_data.get("notes") or "").strip()
    note_turno = f"Note turno:\n{notes}\n" if notes else ""

    return {
        "data": _fmt_date_it(audit_date),
        "nome_hotel": str(hotel_name or "Hotel").strip(),
        "totale_post_it": format_post_it_summary(audit_date, checked_cents) if audit_date else format_eur_it(checked_cents),
        "dettaglio_circuiti": breakdown,
        "totale_pms": format_eur_it(pms_cents),
        "totale_spuntato": format_eur_it(checked_cents),
        "delta": format_eur_it(delta_cents),
        "spuntati": f"{checked_n}/{items_n}",
        "gruppi_inclusi": format_selected_groups_label(norm_g),
        "subtotali_gruppi": "\n".join(sub_lines),
        "blocco_anomalie": blocco_anomalie,
        "note_turno": note_turno,
    }


def build_credits_audit_summary_message_context(
    summary_data: dict[str, Any],
    *,
    hotel_name: str = "",
) -> dict[str, str]:
    """Costruisce il dizionario segnaposto per Email/WhatsApp del riepilogo periodo (`build_credits_audit_summary_message_context`).

    Args:
        summary_data (dict[str, Any]): Payload riepilogo periodo.
        hotel_name (str): Nome struttura alberghiera.

    Returns:
        dict[str, str]: Mappa `segnaposto -> testo`.
    """
    s_it = _fmt_date_it(str(summary_data.get("start_date") or ""))
    e_it = _fmt_date_it(str(summary_data.get("end_date") or ""))
    periodo = s_it if s_it == e_it else f"{s_it} – {e_it}"

    norm_g = normalize_selected_groups(summary_data.get("selected_groups"))
    by_group = summary_data.get("by_group") or {}
    sub_lines: list[str] = []
    for gk in norm_g:
        gslot = by_group.get(gk) or {}
        sub_lines.append(
            f"- {GROUP_LABELS_IT[gk]}: spuntato {format_eur_it(int(gslot.get('checked_cents') or 0))} "
            f"/ PMS {format_eur_it(int(gslot.get('pms_cents') or 0))}"
        )

    day_lines: list[str] = []
    for d in summary_data.get("days") or []:
        d_it = _fmt_date_it(str(d.get("audit_date") or ""))
        if not d.get("synced"):
            day_lines.append(f"- {d_it}: non sincronizzata")
        else:
            day_lines.append(
                f"- {d_it} ({d.get('status')}): spuntato {format_eur_it(int(d.get('total_checked_cents') or 0))} "
                f"/ PMS {format_eur_it(int(d.get('total_pms_cents') or 0))}"
            )

    unmatched = summary_data.get("unmatched_entries") or []
    blocco_anomalie = ""
    if unmatched:
        blocco_anomalie = (
            f"Anomalie manuali nel periodo: {len(unmatched)} "
            f"(totale {format_eur_it(int(summary_data.get('unmatched_total_cents') or 0))})\n\n"
        )

    methods = summary_data.get("by_method") or []
    circuiti_str = " • ".join(
        f"{m.get('method_name')}: {format_eur_it(int(m.get('checked_cents') or 0))}"
        for m in methods
    ) or "Nessuna riga spuntata"

    return {
        "periodo": periodo,
        "nome_hotel": str(hotel_name or "Hotel").strip(),
        "gruppi_inclusi": str(summary_data.get("selected_groups_label") or format_selected_groups_label(norm_g)),
        "giornate_chiuse": str(int(summary_data.get("closed_days") or 0)),
        "giornate_nel_periodo": str(int(summary_data.get("total_days") or 0)),
        "giornate_mancanti": str(int(summary_data.get("missing_days") or 0)),
        "totale_post_it": format_eur_it(int(summary_data.get("total_checked_cents") or 0)),
        "dettaglio_circuiti": circuiti_str,
        "totale_pms": format_eur_it(int(summary_data.get("total_pms_cents") or 0)),
        "delta": format_eur_it(int(summary_data.get("delta_cents") or 0)),
        "subtotali_gruppi": "\n".join(sub_lines),
        "riepilogo_giorni": "\n".join(day_lines),
        "blocco_anomalie": blocco_anomalie,
    }


def render_credits_audit_template(template: str, context: dict[str, str]) -> str:
    """Sostituisce in sicurezza tutti i segnaposto `{chiave}` nel template (`render_credits_audit_template`).

    Args:
        template (str): Testo template con segnaposto.
        context (dict[str, str]): Mappa valori.

    Returns:
        str: Testo renderizzato.
    """
    out = str(template or "")
    for k, v in (context or {}).items():
        out = out.replace("{" + str(k) + "}", str(v if v is not None else ""))
    return out.strip()
