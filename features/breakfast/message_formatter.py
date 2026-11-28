"""Modulo `features/breakfast/message_formatter.py` dedicato a messaggio formattatore (del modulo Report Colazioni)."""
from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Optional

from core.property_profile import get_property_profile

_WEEKDAYS_IT = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")


def format_excluded_rooms_note(report: Any) -> str:
    """Formatta e genera l'output per esclusi camere nota (`format_excluded_rooms_note`) (del modulo Report Colazioni).

    Args:
        report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    lines: list[str] = []
    if report.excluded_noshow_rooms:
        items = [
            f"#{r.room_number} ({r.booker_name}, {r.breakfast_allocation_label()})"
            if r.booker_name
            else f"#{r.room_number} ({r.breakfast_allocation_label()})"
            for r in report.excluded_noshow_rooms
        ]
        lines.append(
            "Nota — Camere ancora senza check-in / probabili no-show (escluse dal conteggio colazioni): "
            + ", ".join(items)
            + "."
        )
    if report.excluded_early_checkout_rooms:
        items = [
            f"#{r.room_number} ({r.booker_name}, {r.breakfast_allocation_label()})"
            if r.booker_name
            else f"#{r.room_number} ({r.breakfast_allocation_label()})"
            for r in report.excluded_early_checkout_rooms
        ]
        lines.append(
            "Nota — Partenze anticipate già in check-out senza BOX (escluse dal conteggio colazioni): "
            + ", ".join(items)
            + "."
        )
    return "\n".join(lines)


def format_update_email_body(
    report: Any,
    diff: Any,
    *,
    hotel_name: Optional[str] = None,
    template: Optional[str] = None,
    sent_at: Optional[datetime] = None,
) -> str:
    """Formatta e genera l'output per aggiornamento email corpo (`format_update_email_body`) (del modulo Report Colazioni).

    Args:
        report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        diff (Any): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.
        hotel_name (Optional[str]): Denominazione della struttura alberghiera.
        template (Optional[str]): Parametro relativo a modello (template) (`template`).
        sent_at (Optional[datetime]): Data o timestamp di riferimento per Posta Inviata at (`sent_at`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    resolved_hotel = hotel_name or get_property_profile().short_hotel_name
    date_str = f"{_WEEKDAYS_IT[report.service_date.weekday()]} {report.service_date.strftime('%d/%m/%Y')}"
    q_date_str = f"{_WEEKDAYS_IT[report.query_date.weekday()]} {report.query_date.strftime('%d/%m/%Y')}"
    now_dt = sent_at or datetime.now()

    tpl = template
    if not tpl or not tpl.strip():
        try:
            from features.breakfast.config import get_breakfast_update_email_template

            tpl = get_breakfast_update_email_template()
        except Exception:
            tpl = (
                "Gentili colleghi,\n\n"
                "si segnala un aggiornamento del Report Colazioni per oggi {data_colazione} "
                "(rilevazione delle {ora_invio}, rispetto all'invio delle {ora_precedente}).\n\n"
                "{riepilogo_variazioni}\n\n"
                "Totale aggiornato: {totale_attuale} (precedente: {totale_precedente}).\n"
                "{note_escluse}\n"
                "In allegato il Report Colazioni aggiornato con le novità evidenziate.\n\n"
                "Cordiali saluti,"
            )

    prev_tot = f"{diff.previous_rooms_count} camere / {diff.previous_total_pax} pax"
    curr_tot = f"{diff.current_rooms_count} camere / {diff.current_total_pax} pax"
    replacements = {
        "{data_colazione}": date_str,
        "{data}": date_str,
        "{data_rilevazione}": q_date_str,
        "{ora_invio}": now_dt.strftime("%H:%M"),
        "{ora_precedente}": diff.format_baseline_time(),
        "{riepilogo_variazioni}": diff.format_summary_text(),
        "{camere_aggiunte}": diff.format_added_rooms_inline(),
        "{camere_rimosse}": diff.format_removed_rooms_inline(),
        "{camere_modificate}": diff.format_modified_rooms_inline(),
        "{totale_precedente}": prev_tot,
        "{totale_attuale}": curr_tot,
        "{totale_camere}": str(diff.current_rooms_count),
        "{totale_pax}": str(diff.current_total_pax),
        "{delta_camere}": f"{diff.delta_rooms:+d}",
        "{delta_pax}": f"{diff.delta_pax:+d}",
        "{note_escluse}": format_excluded_rooms_note(report),
        "{nome_hotel}": resolved_hotel,
        "{hotel_name}": resolved_hotel,
    }
    has_diff_placeholder = any(
        ph in tpl
        for ph in ("{riepilogo_variazioni}", "{camere_aggiunte}", "{camere_modificate}", "{camere_rimosse}")
    )
    res = tpl
    for placeholder, val in replacements.items():
        res = res.replace(placeholder, val)
    if not has_diff_placeholder and diff.has_changes:
        res = f"{res.rstrip()}\n\n{diff.format_summary_text()}"
    return re.sub(r"\n{3,}", "\n\n", res).strip()


def format_whatsapp_message(
    report: Any,
    diff: Optional[Any] = None,
    *,
    hotel_name: Optional[str] = None,
    same_day_effective: bool = False,
    sent_at: Optional[datetime] = None,
) -> str:
    """Formatta e genera l'output per whatsapp messaggio (`format_whatsapp_message`) (del modulo Report Colazioni).

    Args:
        report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        diff (Optional[Any]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.
        hotel_name (Optional[str]): Denominazione della struttura alberghiera.
        same_day_effective (bool): Parametro relativo a medesimo giorno effettivo (`same_day_effective`).
        sent_at (Optional[datetime]): Data o timestamp di riferimento per Posta Inviata at (`sent_at`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    resolved_hotel = hotel_name or get_property_profile().short_hotel_name
    date_str = f"{_WEEKDAYS_IT[report.service_date.weekday()]} {report.service_date.strftime('%d/%m/%Y')}"
    now_dt = sent_at or datetime.now()
    time_str = now_dt.strftime("%H:%M")

    bf_rooms_cnt = len(report.rooms_with_breakfast)
    bf_pax_cnt = sum(r.total_pax_breakfast for r in report.rooms_with_breakfast)
    excl_note = format_excluded_rooms_note(report).strip()

    if diff is None or not (diff.has_baseline and diff.has_changes):
        try:
            from features.breakfast.config import get_breakfast_whatsapp_template

            custom_wa_tpl = get_breakfast_whatsapp_template().strip()
        except Exception:
            custom_wa_tpl = ""
        if custom_wa_tpl:
            pending_rooms_str = (
                ", ".join(f"#{rm}" for rm in report.pending_checkin_rooms)
                if (not same_day_effective and report.pending_checkin_rooms)
                else "Nessuna"
            )
            rendered_wa = (
                custom_wa_tpl.replace("{hotel_name}", resolved_hotel)
                .replace("{data_colazione}", date_str)
                .replace("{ora_invio}", time_str)
                .replace("{totale_camere}", str(bf_rooms_cnt))
                .replace("{totale_pax}", str(bf_pax_cnt))
                .replace("{camere_in_attesa}", pending_rooms_str)
                .replace("{note_escluse}", excl_note)
            )
            return re.sub(r"\n{3,}", "\n\n", rendered_wa).strip()

    if diff is not None and diff.has_baseline and diff.has_changes:
        lines: list[str] = [
            f"*Aggiornamento Colazioni {resolved_hotel} — {date_str}*",
            f"Rilevazione delle {time_str} (rispetto a {diff.format_baseline_time()})",
            "",
        ]
        if diff.added_rooms:
            add_pax = sum(r.total_pax for r in diff.added_rooms)
            lines.append(f"*CAMERE AGGIUNTE (+{len(diff.added_rooms)} cam., +{add_pax} pax):*")
            for r in diff.added_rooms:
                who = r.guest_names or r.booker_name
                who_txt = f" — {who}" if who else ""
                note_txt = f" [Nota: {r.meal_note}]" if r.meal_note else ""
                lines.append(f"+ Camera *#{r.room_number}*: {r.pax_label} ({r.total_pax} pax){who_txt}{note_txt}")
            lines.append("")
        if diff.modified_rooms:
            lines.append(f"*CAMERE MODIFICATE ({len(diff.modified_rooms)}):*")
            for c in diff.modified_rooms:
                lines.append(f"~ Camera *#{c.room_number}*: {c.changes_summary}")
            lines.append("")
        if diff.removed_rooms:
            rem_pax = sum(r.total_pax for r in diff.removed_rooms)
            lines.append(f"*CAMERE RIMOSSE / ESCLUSE (-{len(diff.removed_rooms)} cam., -{rem_pax} pax):*")
            for r in diff.removed_rooms:
                reason_txt = f" — {r.reason}" if r.reason else ""
                lines.append(f"- Camera *#{r.room_number}*: {r.pax_label} ({r.total_pax} pax){reason_txt}")
            lines.append("")

        lines.append(
            f"*Totale aggiornato:* {diff.current_rooms_count} camere / {diff.current_total_pax} pax "
            f"(prec.: {diff.previous_rooms_count} cam. / {diff.previous_total_pax} pax | "
            f"{diff.delta_rooms:+d} cam., {diff.delta_pax:+d} pax)"
        )
        if excl_note:
            lines.extend(["", excl_note])
        lines.extend(["", "In allegato il PDF aggiornato con le novità evidenziate."])
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

    if diff is not None and diff.has_baseline and not diff.has_changes:
        lines = [
            f"*Report Colazioni {resolved_hotel} — {date_str}* (ore {time_str})",
            "",
            f"Nessuna variazione rispetto al report del {diff.format_baseline_time()}.",
            f"*Totale confermato:* {bf_rooms_cnt} camere / {bf_pax_cnt} pax",
        ]
        if excl_note:
            lines.extend(["", excl_note])
        lines.extend(["", "In allegato il PDF del Report Colazioni."])
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()

    lines = [
        f"*Report Colazioni {resolved_hotel} — {date_str}* (ore {time_str})",
        "",
        f"*Totale colazioni {'effettive' if same_day_effective else 'previste'}:* {bf_rooms_cnt} camere / {bf_pax_cnt} pax",
    ]
    if not same_day_effective and report.pending_checkin_rooms:
        rooms_list_str = ", ".join(f"#{rm}" for rm in report.pending_checkin_rooms)
        lines.append(f"Camere ancora in attesa di check-in: {rooms_list_str}")
    if excl_note:
        lines.extend(["", excl_note])
    lines.extend(["", "In allegato il PDF del Report Colazioni."])
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def format_email_body(
    report: Any,
    hotel_name: Optional[str] = None,
    template: Optional[str] = None,
) -> str:
    """Formatta e genera l'output per email corpo (`format_email_body`) (del modulo Report Colazioni).

    Args:
        report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        hotel_name (Optional[str]): Denominazione della struttura alberghiera.
        template (Optional[str]): Parametro relativo a modello (template) (`template`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    resolved_hotel = hotel_name or get_property_profile().short_hotel_name
    date_str = f"{_WEEKDAYS_IT[report.service_date.weekday()]} {report.service_date.strftime('%d/%m/%Y')}"
    q_date_str = f"{_WEEKDAYS_IT[report.query_date.weekday()]} {report.query_date.strftime('%d/%m/%Y')}"

    pending = report.pending_checkin_rooms
    if len(pending) == 1:
        checkin_statement = f"Vi informiamo inoltre che la camera #{pending[0]} deve ancora effettuare il check-in."
        rooms_list_str = f"#{pending[0]}"
    elif len(pending) > 1:
        rooms_list_str = ", ".join(f"#{rm}" for rm in pending)
        checkin_statement = f"Vi informiamo inoltre che le camere {rooms_list_str} devono ancora effettuare il check-in."
    else:
        checkin_statement = "Vi informiamo inoltre che tutte le camere hanno già effettuato il check-in."
        rooms_list_str = "Nessuna"

    tpl = template
    if not tpl or not tpl.strip():
        try:
            from features.breakfast.config import get_breakfast_email_template

            tpl = get_breakfast_email_template()
        except Exception:
            tpl = (
                "Gentili colleghi,\n\n"
                "rimettiamo in allegato il file colazioni per il giorno {data_colazione}.\n\n"
                "{camere_in_attesa}\n\n"
                "Cordiali saluti,"
            )

    replacements = {
        "{data_colazione}": date_str,
        "{data}": date_str,
        "{data_rilevazione}": q_date_str,
        "{camere_in_attesa}": checkin_statement,
        "{camere_senza_checkin}": checkin_statement,
        "{elenco_camere_in_attesa}": rooms_list_str,
        "{totale_camere}": str(len(report.rooms_with_breakfast)),
        "{totale_pax}": str(sum(r.total_pax_breakfast for r in report.rooms_with_breakfast)),
        "{note_escluse}": format_excluded_rooms_note(report),
        "{nome_hotel}": resolved_hotel,
        "{hotel_name}": resolved_hotel,
    }
    res = tpl
    for placeholder, val in replacements.items():
        res = res.replace(placeholder, val)
    return res
