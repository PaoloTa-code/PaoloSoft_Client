"""Modulo `features/breakfast/weekly_excel/closing_notifier.py` dedicato a chiusura notificatore (del modulo Report Colazioni)."""
from __future__ import annotations

import base64
import html as html_lib
import logging
import os
import sys
from datetime import date, timedelta
from typing import Optional

from core.paths import app_dir as _default_app_dir
from core.property_profile import get_property_profile
from features.breakfast.config import (
    get_breakfast_weekly_summary_recipients as _default_get_recipients,
    get_breakfast_weekly_summary_subject as _default_get_subject,
)
from features.breakfast.domain import BreakfastDayReport

logger = logging.getLogger(__name__)


def _facade_module():
    """Esegue l'operazione di facciata modulo (`_facade_module`) (del modulo Report Colazioni).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    return sys.modules.get("features.breakfast.excel_manager")


def _get_recipients() -> str:
    """Recupera e restituisce destinatari (`_get_recipients`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    mod = _facade_module()
    fn = getattr(mod, "get_breakfast_weekly_summary_recipients", _default_get_recipients)
    return fn()


def _get_subject() -> str:
    """Recupera e restituisce oggetto dell'email (`_get_subject`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    mod = _facade_module()
    fn = getattr(mod, "get_breakfast_weekly_summary_subject", _default_get_subject)
    return fn()


def _get_app_dir() -> str:
    """Recupera e restituisce applicazione directory (`_get_app_dir`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    mod = _facade_module()
    fn = getattr(mod, "app_dir", _default_app_dir)
    return fn()


def build_weekly_closing_email_content(
    summary_stats: dict,
    *,
    hotel_name: Optional[str] = None,
    sunday_date: Optional[date] = None,
    image_path: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    subject_template: Optional[str] = None,
) -> tuple[str, str, str]:
    """Costruisce e restituisce settimanale chiusura email contenuto (`build_weekly_closing_email_content`) (del modulo Report Colazioni).

    Args:
        summary_stats (dict): Parametro relativo a riepilogo statistiche (`summary_stats`).
        hotel_name (Optional[str]): Denominazione della struttura alberghiera.
        sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
        image_path (Optional[str]): Percorso sul filesystem per immagine percorso (`image_path`).
        image_bytes (Optional[bytes]): Parametro relativo a immagine byte (`image_bytes`).
        subject_template (Optional[str]): Parametro relativo a oggetto dell'email modello (template) (`subject_template`).

    Returns:
        tuple[str, str, str]: Collezione degli elementi estratti o elaborati.
    """
    resolved_hotel = hotel_name or get_property_profile().short_hotel_name
    s_date = sunday_date or date.today()
    s_str = s_date.strftime("%d/%m/%Y")
    subj_tpl = subject_template if subject_template is not None else _get_subject()
    subject = (
        subj_tpl.replace("{data_domenica}", s_str)
        .replace("{date}", s_str)
        .replace("{hotel_name}", resolved_hotel)
    )

    stats = summary_stats or {}
    tot_pax = stats.get("week_total_pax", 0)
    tot_cost = float(stats.get("week_total_cost", 0.0) or 0.0)

    raw_img: Optional[bytes] = image_bytes
    if raw_img is None and image_path and os.path.isfile(image_path):
        try:
            with open(image_path, "rb") as f_img:
                raw_img = f_img.read()
        except Exception as exc:
            logger.warning("Could not read weekly summary image for inline preview: %s", exc)

    img_tag = ""
    if raw_img:
        try:
            b64 = base64.b64encode(raw_img).decode("ascii")
            img_tag = (
                '<div style="margin-top: 18px; overflow-x: auto;">'
                f'<img src="data:image/png;base64,{b64}" style="max-width: 100%; height: auto; border: 1px solid #cbd5e1; border-radius: 6px;" alt="Riepilogo Settimanale Colazioni"/>'
                "</div>"
            )
        except Exception as exc:
            logger.warning("Could not encode weekly summary image to base64: %s", exc)

    custom_weekly_body = ""
    try:
        from features.breakfast.config import get_breakfast_weekly_summary_body

        custom_weekly_body = get_breakfast_weekly_summary_body().strip()
    except Exception:
        custom_weekly_body = ""

    safe_hotel_email_html = html_lib.escape(str(resolved_hotel or ""), quote=True)
    if custom_weekly_body:
        plain_text = (
            custom_weekly_body.replace("{hotel_name}", str(resolved_hotel or ""))
            .replace("{data_domenica}", s_str)
            .replace("{date}", s_str)
            .replace("{totale_pax}", str(tot_pax))
            .replace("{totale_incasso}", f"{tot_cost:.2f}")
        ).strip()
        safe_custom_html = html_lib.escape(plain_text, quote=True)
        body_html = (
            '<div style="font-family: Arial, Helvetica, sans-serif; font-size: 14px; color: #1e293b; line-height: 1.5;">'
            f'<h2 style="color: #0369a1; margin-bottom: 6px;">{html_lib.escape(subject, quote=True)}</h2>'
            f'<div style="white-space: pre-line; margin: 14px 0;">{safe_custom_html}</div>'
            f"{img_tag}"
            "</div>"
        )
        return subject, body_html, plain_text

    body_html = f"""<div style="font-family: Arial, Helvetica, sans-serif; font-size: 14px; color: #1e293b; line-height: 1.5;">
<h2 style="color: #0369a1; margin-bottom: 6px;">Riepilogo Settimanale Colazioni — {safe_hotel_email_html}</h2>
<p>Gentile Direzione / Amministrazione,</p>
<p>rimettiamo in allegato il riepilogo contabile e lo screenshot completo delle colazioni per la settimana conclusa il <strong>{s_str}</strong>.</p>
<div style="background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 12px 18px; margin: 16px 0; font-size: 13px;">
    <b>Totale Presenze Settimana:</b> <span style="font-size: 16px; font-weight: bold; color: #0f172a;">{tot_pax}</span> pax<br/>
    <b>Incasso Complessivo Colazioni:</b> <span style="font-size: 17px; font-weight: bold; color: #059669;">€ {tot_cost:.2f}</span>
</div>
{img_tag}
<p style="margin-top: 20px; font-size: 12px; color: #64748b;">
    In allegato sono disponibili lo screenshot ad alta risoluzione (PNG) e la copia conforme del file Excel (.xlsx) archiviato.<br/>
    Ricevimento {safe_hotel_email_html}
</p>
</div>"""

    plain_text = (
        f"Riepilogo Settimanale Colazioni — {resolved_hotel}\n"
        f"Settimana conclusa Domenica {s_str}\n\n"
        f"Totale Presenze: {tot_pax} pax\n"
        f"Incasso Complessivo: € {tot_cost:.2f}\n\n"
        f"In allegato lo screenshot ad alta risoluzione e la copia del file Excel archiviato.\n"
        f"Ricevimento {resolved_hotel}"
    )

    return subject, body_html, plain_text


def send_weekly_closing_email(
    summary_stats: dict,
    image_path: str,
    excel_backup_path: Optional[str] = None,
    recipients: Optional[str] = None,
    hotel_name: Optional[str] = None,
    sunday_date: Optional[date] = None,
) -> tuple[bool, str]:
    """Invia o notifica settimanale chiusura email (`send_weekly_closing_email`) (del modulo Report Colazioni).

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
    resolved_hotel = hotel_name or get_property_profile().short_hotel_name
    target_rec = (recipients or _get_recipients() or "").strip()
    if not target_rec:
        return (
            False,
            "Nessun indirizzo email configurato nelle Impostazioni per l'invio della chiusura settimanale.",
        )

    from core.service_ports import get_email_service_client

    email_cli = get_email_service_client()
    subject, body_html, plain_text = build_weekly_closing_email_content(
        summary_stats,
        hotel_name=resolved_hotel,
        sunday_date=sunday_date,
        image_path=image_path,
    )
    attachments = [p for p in (image_path, excel_backup_path) if p and os.path.isfile(p)]

    return email_cli.send_email(
        recipient=target_rec,
        subject=subject,
        html_content=body_html,
        custom_plain_text=plain_text,
        attachments=attachments,
        default_sender_name=resolved_hotel,
    )


def needs_weekly_turnover(cls, file_path: str, target_service_date: date) -> bool:
    """Esegue l'operazione di needs settimanale turnover (`needs_weekly_turnover`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        target_service_date (date): Data o timestamp di riferimento per destinazione / target servizio data (`target_service_date`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    return bool(
        target_service_date.weekday() == 0
        and cls.has_previous_week_data(file_path, target_service_date=target_service_date)
    )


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
    """Esegue la procedura di giornaliero report a settimanale file (`apply_daily_report_to_weekly_file`) (del modulo Report Colazioni).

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
    turnover = needs_weekly_turnover(cls, file_path, report.service_date)
    if turnover:
        ok, msg = cls.execute_weekly_turnover(
            file_path=file_path,
            monday_report=report,
            hotel_name=hotel_name,
            sunday_date=report.service_date - timedelta(days=1),
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            room_service_price=room_service_price,
            send_email=send_email,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
        )
        return ok, msg, True

    ok, msg = cls.update_weekly_file(
        file_path=file_path,
        report=report,
        adult_price=adult_price,
        child_price=child_price,
        box_price=box_price,
        room_service_price=room_service_price,
        ignore_orphan_office_locks=ignore_orphan_office_locks,
    )
    return ok, msg, False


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
    """Esegue la procedura di settimanale turnover (`execute_weekly_turnover`) (del modulo Report Colazioni).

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
    hotel_name = hotel_name or get_property_profile().short_hotel_name
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    s_date = sunday_date or (monday_report.service_date - timedelta(days=1))

    ok_avail, avail_msg = cls.check_excel_file_available(
        clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
    )
    if not ok_avail:
        return False, avail_msg

    temp_dir = os.path.join(_get_app_dir(), "temp")
    os.makedirs(temp_dir, exist_ok=True)
    img_name = f"Riepilogo_Settimanale_Colazioni_{s_date.strftime('%Y%m%d')}.png"
    img_path = os.path.join(temp_dir, img_name)

    ok_img, img_res, stats = cls.render_weekly_grid_image(
        file_path=clean_path,
        output_image_path=img_path,
        hotel_name=hotel_name,
        sunday_date=s_date,
    )

    ok_arch, arch_path = cls.archive_weekly_file(
        file_path=clean_path,
        sunday_date=s_date,
    )

    email_note = ""
    if send_email:
        rec = _get_recipients().strip()
        if rec:
            ok_mail, mail_msg = cls.send_weekly_closing_email(
                summary_stats=stats,
                image_path=img_path if ok_img else None,
                excel_backup_path=arch_path if ok_arch else clean_path,
                recipients=rec,
                hotel_name=hotel_name,
                sunday_date=s_date,
            )
            if ok_mail:
                email_note = f" Email inviata con successo a {rec}."
            else:
                email_note = f" Avviso invio email: {mail_msg}."
        else:
            email_note = " (Email non inviata: nessun indirizzo configurato in Impostazioni)."

    prev_sheet_name = cls.format_weekly_sheet_name(s_date)
    new_sheet_name = cls.format_weekly_sheet_name(monday_report.service_date)
    same_week = prev_sheet_name.lower() == new_sheet_name.lower()

    if same_week:
        ok_rst, rst_msg = cls.reset_weekly_file(
            file_path=clean_path,
            adult_price=adult_price,
            child_price=child_price,
            box_price=box_price,
            room_service_price=room_service_price,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
        )
        if not ok_rst:
            return False, f"Errore durante l'azzeramento del file Excel: {rst_msg}"

    ok_upd, upd_msg = cls.update_weekly_file(
        file_path=clean_path,
        report=monday_report,
        target_weekday=0,
        adult_price=adult_price,
        child_price=child_price,
        box_price=box_price,
        room_service_price=room_service_price,
        ignore_orphan_office_locks=ignore_orphan_office_locks,
    )
    if not ok_upd:
        err_prefix = "File azzerato, ma errore" if same_week else "Errore"
        return False, f"{err_prefix} durante l'inserimento di Lunedì: {upd_msg}"

    if same_week:
        sheet_note = "File Excel azzerato e aggiornato"
    else:
        sheet_note = (
            f"Foglio '{prev_sheet_name}' preservato; "
            f"creato nuovo foglio settimanale '{new_sheet_name}' aggiornato"
        )

    msg = (
        "Chiusura settimanale completata con successo! "
        f"Screenshot ad alta risoluzione generato ed archiviato a {arch_path}.{email_note} "
        f"{sheet_note} con {len(monday_report.rooms_with_breakfast)} camere per Lunedì."
    )
    return True, msg
