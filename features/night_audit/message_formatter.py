"""Modulo `features/night_audit/message_formatter.py` (Thin Client) per riepiloghi Email e WhatsApp."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from features.night_audit.domain import (
    DEPT_LABELS_IT,
    TARGET_DEPT_KEYS,
    format_eur_it,
)

DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT = "Controllo Addebiti Bar & Ristorante {nome_hotel} - {data}"
DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE = (
    "Buongiorno,\n\n"
    "di seguito il riepilogo del controllo notturno addebiti Bar & Ristorante per il giorno {data}:\n\n"
    "• Post-it mazzo: {totale_post_it}\n"
    "• Totale PMS (4 reparti): {totale_pms} | Differenza: {delta}\n"
    "• Righe spuntate: {spuntati}\n\n"
    "Subtotali per reparto:\n{subtotali_reparti}\n\n"
    "{blocco_anomalie}"
    "{note_turno}\n"
    "Cordiali saluti,\nPortiere di Notte — {nome_hotel}"
)
DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE = (
    "*Controllo Addebiti {data}*\n"
    "📌 {totale_post_it}\n"
    "PMS: {totale_pms} | Delta: {delta} ({spuntati})\n"
    "{subtotali_reparti}\n"
    "{blocco_anomalie}"
    "{note_turno}"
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
) -> dict[str, str]:
    """Costruisce la mappa segnaposto per template Email e WhatsApp (`build_night_audit_message_context`).

    Args:
        session_data (dict[str, Any]): Payload sessione Night Audit ricevuto dal Server.
        hotel_name (str): Denominazione della struttura alberghiera.

    Returns:
        dict[str, str]: Mappa chiave -> valore testuale pronto per compilazione template.
    """
    audit_iso = str(session_data.get("audit_date") or "")
    date_it = _format_date_it(audit_iso)
    totals = session_data.get("totals") or {}
    by_dept = totals.get("by_department") or {}
    items = list(session_data.get("items") or [])
    unmatched = list(session_data.get("unmatched_tickets") or [])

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
    for key in TARGET_DEPT_KEYS:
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
        if it.get("is_removed_from_pms"):
            continue
        room = it.get("room_number") or "—"
        desc = it.get("description") or "—"
        amt = format_eur_it(int(it.get("total_cents") or 0))
        cat = it.get("charge_category_name") or "—"
        closed_tag = " [Conto chiuso]" if not it.get("is_bill_open", True) else ""
        if it.get("has_mismatch"):
            mismatch_lines.append(
                f"- Cam. {room} | {cat} | {desc} ({amt}){closed_tag}: {it.get('mismatch_message') or ''}"
            )
        if it.get("scope_kind") == "target_department" and not it.get("checked"):
            unchecked_lines.append(f"- Cam. {room} | {cat} | {desc} ({amt}){closed_tag}")

    unmatched_lines: list[str] = []
    for tk in unmatched:
        room = tk.get("room_number") or "—"
        lbl = DEPT_LABELS_IT.get(str(tk.get("dept_key") or ""), str(tk.get("dept_key") or ""))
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


def render_night_audit_template(template: str, context: dict[str, str]) -> str:
    """Compila un template testuale sostituendo in modo sicuro i segnaposto noti (`render_night_audit_template`).

    Args:
        template (str): Template sorgente con placeholder `{chiave}`.
        context (dict[str, str]): Mappa valori generata da `build_night_audit_message_context`.

    Returns:
        str: Testo compilato.
    """
    out = str(template or "")
    for key, val in context.items():
        out = out.replace("{" + key + "}", str(val or ""))
    return out.strip()
