"""Modulo `features/night_audit/message_formatter.py` (Thin Client) per riepiloghi Email e WhatsApp."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Optional

from features.night_audit.domain import (
    DEPT_LABELS_IT,
    format_bill_account_label,
    format_eur_it,
    format_selected_departments_label,
    item_in_selected_departments,
    normalize_selected_departments,
)

DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT = "Controllo Addebiti Bar & Ristorante {nome_hotel} - {data}"
DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE = (
    "Buongiorno,\n\n"
    "di seguito il riepilogo del controllo notturno addebiti Bar & Ristorante per il giorno {data}:\n\n"
    "• Reparti inclusi: {reparti_inclusi}\n"
    "• Post-it mazzo: {totale_post_it}\n"
    "• Totale PMS: {totale_pms} | Differenza: {delta}\n"
    "• Righe spuntate: {spuntati}\n\n"
    "Subtotali per reparto:\n{subtotali_reparti}\n\n"
    "{blocco_anomalie}"
    "{note_turno}\n"
    "Cordiali saluti,\nPortiere di Notte — {nome_hotel}"
)
DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE = (
    "*Controllo Addebiti {data}*\n"
    "Reparti: {reparti_inclusi}\n"
    "📌 {totale_post_it}\n"
    "PMS: {totale_pms} | Delta: {delta} ({spuntati})\n"
    "{subtotali_reparti}\n"
    "{blocco_anomalie}"
    "{note_turno}"
)

DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_SUBJECT = "Riepilogo Addebiti Bar & Ristorante {nome_hotel} ({periodo})"
DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_TEMPLATE = (
    "Buongiorno,\n\n"
    "in allegato il riepilogo integrale (PDF + Excel) degli addebiti Bar & Ristorante per il periodo {periodo}.\n\n"
    "• Reparti inclusi: {reparti_inclusi}\n"
    "• Giornate verificate/chiuse: {giornate_chiuse}/{giornate_nel_periodo} (mancanti: {giornate_mancanti})\n"
    "• Totale Post-it (spuntato): {totale_post_it}\n"
    "• Totale PMS: {totale_pms} | Differenza: {delta}\n\n"
    "Totali per reparto:\n{subtotali_reparti}\n\n"
    "Dettaglio giornate:\n{riepilogo_giorni}\n\n"
    "{blocco_anomalie}"
    "Cordiali saluti,\n{nome_hotel}"
)
DEFAULT_NIGHT_AUDIT_SUMMARY_WHATSAPP_TEMPLATE = (
    "*Riepilogo Addebiti {periodo}*\n"
    "Reparti: {reparti_inclusi}\n"
    "📌 Post-it: {totale_post_it} | PMS: {totale_pms} | Delta: {delta}\n"
    "Giornate chiuse: {giornate_chiuse}/{giornate_nel_periodo}\n"
    "{subtotali_reparti}\n"
    "{blocco_anomalie}"
)


def _format_date_it(iso_date: str) -> str:
    """Formatta una data ISO `YYYY-MM-DD` in `dd/MM/yyyy` (`_format_date_it`).

    Args:
        iso_date (str): Stringa data ISO.

    Returns:
        str: Data formattata in italiano.
    """
    raw = str(iso_date or "").strip()[:10]
    try:
        return datetime.strptime(raw, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return raw


def build_night_audit_message_context(
    session_data: dict[str, Any],
    *,
    hotel_name: str = "",
    selected_departments: Optional[Iterable[str]] = None,
) -> dict[str, str]:
    """Costruisce la mappa segnaposto per template Email e WhatsApp filtrata per reparti (`build_night_audit_message_context`).

    Args:
        session_data (dict[str, Any]): Payload sessione Night Audit ricevuto dal Server.
        hotel_name (str): Denominazione della struttura alberghiera.
        selected_departments (Optional[Iterable[str]]): Override opzionale dei reparti inclusi.

    Returns:
        dict[str, str]: Mappa chiave -> valore testuale pronto per compilazione template.
    """
    audit_iso = str(session_data.get("audit_date") or "")
    date_it = _format_date_it(audit_iso)
    totals = session_data.get("totals") or {}
    by_dept = totals.get("by_department") or {}
    items = list(session_data.get("items") or [])
    unmatched = list(session_data.get("unmatched_tickets") or [])

    eff_depts = normalize_selected_departments(
        selected_departments
        if selected_departments is not None
        else (session_data.get("selected_departments") or totals.get("selected_departments"))
    )
    selected_set = set(eff_depts)
    reparti_inclusi = format_selected_departments_label(eff_depts)

    post_it = str(
        totals.get("post_it_text")
        or f"{date_it} Totale: {format_eur_it(int(totals.get('checked_target_cents') or 0))}"
    )
    totale_pms = format_eur_it(int(totals.get("pms_target_cents") or 0))
    delta = format_eur_it(int(totals.get("delta_cents") or 0))
    checked_cnt = int(totals.get("checked_count") or 0)
    total_cnt = int(totals.get("total_target_count") or 0)
    spuntati = f"{checked_cnt}/{total_cnt}"

    dept_lines: list[str] = []
    for key in eff_depts:
        d = by_dept.get(key) or {}
        lbl = DEPT_LABELS_IT.get(key, key)
        chk_c = int(d.get("checked_cents") or 0)
        pms_c = int(d.get("pms_cents") or 0)
        cnt_chk = int(d.get("checked_count") or 0)
        cnt_tot = int(d.get("total_count") or 0)
        dept_lines.append(
            f"- {lbl}: {format_eur_it(chk_c)} / PMS {format_eur_it(pms_c)} ({cnt_chk}/{cnt_tot})"
        )

    mismatch_lines: list[str] = []
    unchecked_lines: list[str] = []
    for it in items:
        if not item_in_selected_departments(it, eff_depts, include_other_departments=False):
            continue
        room = it.get("room_number") or "—"
        desc = it.get("description") or "—"
        amt = format_eur_it(int(it.get("total_cents") or 0))
        cat = it.get("charge_category_name") or "—"
        is_open = bool(it.get("is_bill_open", True))
        acct_lbl = str(it.get("bill_account_label") or "").strip() or format_bill_account_label(
            is_open, str(it.get("bill_document_label") or "")
        )
        closed_tag = f" [{acct_lbl}]" if not is_open else ""
        if it.get("has_mismatch"):
            mismatch_lines.append(
                f"- Cam. {room} | {cat} | {desc} ({amt}){closed_tag}: {it.get('mismatch_message') or ''}"
            )
        if it.get("scope_kind") == "target_department" and str(it.get("assigned_dept_key") or "") in selected_set:
            if not it.get("checked"):
                unchecked_lines.append(f"- Cam. {room} | {cat} | {desc} ({amt}){closed_tag}")

    unmatched_lines: list[str] = []
    for tk in unmatched:
        dk = str(tk.get("dept_key") or "").strip().lower()
        if dk not in selected_set:
            continue
        room = tk.get("room_number") or "—"
        lbl = DEPT_LABELS_IT.get(dk, dk)
        amt = format_eur_it(int(tk.get("amount_cents") or 0))
        desc = tk.get("description") or ""
        note = tk.get("note") or ""
        extra = " — ".join(p for p in (desc, note) if p)
        unmatched_lines.append(f"- Cam. {room} | {lbl} | {amt}" + (f" ({extra})" if extra else ""))

    anom_blocks: list[str] = []
    if mismatch_lines:
        anom_blocks.append("Avvisi reparto sospetto:\n" + "\n".join(mismatch_lines))
    if unchecked_lines:
        anom_blocks.append("Addebiti PMS non spuntati (biglietto mancante):\n" + "\n".join(unchecked_lines))
    if unmatched_lines:
        anom_blocks.append("Biglietti cartacei non trovati sul PMS:\n" + "\n".join(unmatched_lines))

    blocco_anomalie = ("\n\n".join(anom_blocks) + "\n") if anom_blocks else "Nessuna anomalia segnalata.\n"
    raw_notes = str(session_data.get("notes") or "").strip()
    note_turno = f"Note di turno: {raw_notes}\n" if raw_notes else ""

    return {
        "data": date_it,
        "reparti_inclusi": reparti_inclusi,
        "totale_post_it": post_it,
        "totale_pms": totale_pms,
        "delta": delta,
        "spuntati": spuntati,
        "subtotali_reparti": "\n".join(dept_lines),
        "anomalie_reparto": "\n".join(mismatch_lines) if mismatch_lines else "Nessuna",
        "non_spuntati": "\n".join(unchecked_lines) if unchecked_lines else "Nessuno",
        "biglietti_mancanti": "\n".join(unmatched_lines) if unmatched_lines else "Nessuno",
        "blocco_anomalie": blocco_anomalie,
        "note_turno": note_turno,
        "nome_hotel": (hotel_name or "").strip(),
    }


def build_night_audit_summary_message_context(
    summary_payload: dict[str, Any],
    *,
    hotel_name: str = "",
) -> dict[str, str]:
    """Costruisce i segnaposto Email/WhatsApp per il Riepilogo Multi-Data filtrato per reparto (`build_night_audit_summary_message_context`).

    Args:
        summary_payload (dict[str, Any]): Payload restituito da `GET /api/v1/night-audit/summary`.
        hotel_name (str): Denominazione della struttura alberghiera.

    Returns:
        dict[str, str]: Dizionario chiave -> testo compilato per i template di riepilogo periodo.
    """
    totals = summary_payload.get("totals") or {}
    by_dept = totals.get("by_department") or {}
    selected = normalize_selected_departments(summary_payload.get("selected_departments"))
    reparti_inclusi = format_selected_departments_label(selected)

    dal_it = str(summary_payload.get("start_date_it") or _format_date_it(str(summary_payload.get("start_date") or "")))
    al_it = str(summary_payload.get("end_date_it") or _format_date_it(str(summary_payload.get("end_date") or "")))
    periodo = str(summary_payload.get("period_label") or (dal_it if dal_it == al_it else f"{dal_it} – {al_it}"))

    tot_post_it = format_eur_it(int(totals.get("checked_target_cents") or 0))
    tot_pms = format_eur_it(int(totals.get("pms_target_cents") or 0))
    delta = format_eur_it(int(totals.get("delta_cents") or 0))
    days_total = int(totals.get("days_in_range") or 0)
    days_synced = int(totals.get("synced_days_count") or 0)
    days_closed = int(totals.get("closed_days_count") or 0)
    days_missing = int(totals.get("missing_days_count") or 0)

    dept_lines: list[str] = []
    for dk in selected:
        d = by_dept.get(dk) or {}
        lbl = DEPT_LABELS_IT.get(dk, dk)
        chk_c = int(d.get("checked_cents") or 0)
        pms_c = int(d.get("pms_cents") or 0)
        c_chk = int(d.get("checked_count") or 0)
        c_tot = int(d.get("total_count") or 0)
        dept_lines.append(
            f"- {lbl}: {format_eur_it(chk_c)} / PMS {format_eur_it(pms_c)} ({c_chk}/{c_tot})"
        )

    day_lines: list[str] = []
    for dr in summary_payload.get("daily_rows") or []:
        d_it = str(dr.get("audit_date_it") or _format_date_it(str(dr.get("audit_date") or "")))
        if not dr.get("synced", True):
            day_lines.append(f"- {d_it}: Non sincronizzata")
            continue
        st = str(dr.get("status_label") or dr.get("status") or "")
        c_str = format_eur_it(int(dr.get("checked_cents") or 0))
        p_str = format_eur_it(int(dr.get("pms_cents") or 0))
        delta_c = int(dr.get("delta_cents") or 0)
        extra = f" | Delta {format_eur_it(delta_c)}" if delta_c != 0 else ""
        day_lines.append(f"- {d_it} [{st}]: Post-it {c_str} / PMS {p_str}{extra}")

    anom_blocks: list[str] = []
    missing_dates = list(summary_payload.get("missing_dates") or [])
    if missing_dates:
        miss_fmt = ", ".join(_format_date_it(d) for d in missing_dates)
        anom_blocks.append(f"Giornate non sincronizzate: {miss_fmt}")

    mis_cnt = int(totals.get("mismatch_count") or 0)
    unm_cnt = int(totals.get("unmatched_tickets_count") or 0)
    unm_eur = format_eur_it(int(totals.get("unmatched_tickets_cents") or 0))
    if mis_cnt > 0:
        anom_blocks.append(f"Avvisi reparto sospetto rilevati: {mis_cnt}")
    if unm_cnt > 0:
        anom_blocks.append(f"Biglietti cartacei non presenti sul PMS: {unm_cnt} ({unm_eur})")

    blocco_anomalie = ("\n".join(anom_blocks) + "\n") if anom_blocks else "Nessuna anomalia nel periodo.\n"

    return {
        "nome_hotel": (hotel_name or "").strip(),
        "periodo": periodo,
        "dal": dal_it,
        "al": al_it,
        "reparti_inclusi": reparti_inclusi,
        "giornate_nel_periodo": str(days_total),
        "giornate_verificate": str(days_synced),
        "giornate_chiuse": str(days_closed),
        "giornate_mancanti": str(days_missing),
        "totale_post_it": tot_post_it,
        "totale_pms": tot_pms,
        "delta": delta,
        "spuntati": f"{int(totals.get('checked_count') or 0)}/{int(totals.get('total_target_count') or 0)}",
        "subtotali_reparti": "\n".join(dept_lines),
        "riepilogo_giorni": "\n".join(day_lines) if day_lines else "Nessuna giornata presente.",
        "blocco_anomalie": blocco_anomalie,
    }


def render_night_audit_template(template: str, context: dict[str, str]) -> str:
    """Compila un template testuale sostituendo in modo sicuro i segnaposto noti (`render_night_audit_template`).

    Args:
        template (str): Template sorgente con placeholder `{chiave}`.
        context (dict[str, str]): Mappa valori generata da `build_night_audit_message_context` o `build_night_audit_summary_message_context`.

    Returns:
        str: Testo compilato.
    """
    out = str(template or "")
    for key, val in context.items():
        out = out.replace("{" + key + "}", str(val or ""))
    return out.strip()
