"""Modulo `features/housekeeping/report_runner.py` dedicato a report esecutore (del modulo Situazione Governante)."""
from __future__ import annotations

import os
from typing import Any, Optional

from core.paths import app_dir
from core.property_profile import get_property_profile


def get_hotel_name(default: str = "") -> str:
    """Restituisce il nome hotel via HTTP su Thin Client o DB locale (`get_hotel_name`).

    Args:
        default (str): Valore predefinito se non configurato.

    Returns:
        str: Denominazione della struttura.
    """
    try:
        from api_sdk.client_config import is_http_thin_client

        use_http = is_http_thin_client()
    except ImportError:
        use_http = False

    if use_http:
        try:
            from api_sdk.remote_catalogs import CatalogHttpCache

            val = str(getattr(CatalogHttpCache.get_system_settings(), "hotel_name", "") or "").strip()
            return val or default
        except Exception:
            return default
    from core.db.settings_bridge import get_hotel_name as _db_get_hotel

    return _db_get_hotel(default=default)
from features.housekeeping.config import (
    get_housekeeping_email_recipients,
    get_housekeeping_email_subject,
    get_housekeeping_email_template,
    get_housekeeping_include_maintenance,
    get_housekeeping_whatsapp_recipient,
    get_housekeeping_whatsapp_template,
)
from features.housekeeping.domain import HousekeepingReport
from features.housekeeping.pdf_export import (
    format_italian_date,
    print_housekeeping_report,
)


def _doc_client():
    """Esegue l'operazione di documento client (`_doc_client`) (del modulo Situazione Governante).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from core.service_ports import get_document_service_client

    return get_document_service_client()


class HousekeepingReportRunner:
    """Coordinatore operativo `HousekeepingReportRunner` responsabile di Situazione Governante report esecutore (del modulo Situazione Governante).
    """

    @staticmethod
    def build_context(report: HousekeepingReport) -> dict[str, Any]:
        """Costruisce e restituisce contesto (`build_context`) di `HousekeepingReportRunner`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        hotel_name = (
            report.hotel_name
            or get_hotel_name(default="")
            or get_property_profile().short_hotel_name
        )
        date_str = format_italian_date(report.report_date)
        return {
            "hotel_name": hotel_name,
            "date": date_str,
            "fermate_count": len(report.fermata_rows),
            "partenze_count": len(report.partenza_rows),
            "arrivi_count": len(report.arrivo_rows),
            "partenza_arrivo_count": len(report.partenza_arrivo_rows),
            "total_rooms": len(report.rows),
        }

    @classmethod
    def generate_temp_pdf_and_context(
        cls,
        report: HousekeepingReport,
        *,
        include_maintenance: Optional[bool] = None,
        output_pdf_path: Optional[str] = None,
    ) -> tuple[bool, str, dict[str, Any]]:
        """Costruisce e restituisce temporaneo PDF e contesto (`generate_temp_pdf_and_context`) di `HousekeepingReportRunner`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            include_maintenance (Optional[bool]): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.
            output_pdf_path (Optional[str]): Percorso sul filesystem per output PDF percorso (`output_pdf_path`).

        Returns:
            tuple[bool, str, dict[str, Any]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        inc_maint = (
            include_maintenance
            if include_maintenance is not None
            else get_housekeeping_include_maintenance()
        )
        if not output_pdf_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            output_pdf_path = os.path.join(
                temp_dir,
                f"Situazione_Governante_{report.report_date.strftime('%Y%m%d')}.pdf",
            )
        ok, resolved_pdf, _ = _doc_client().generate_housekeeping_pdf(
            report,
            include_maintenance=inc_maint,
            output_path=output_pdf_path,
        )
        ctx = cls.build_context(report)
        return ok, resolved_pdf or output_pdf_path, ctx

    @staticmethod
    def export_pdf(
        report: HousekeepingReport,
        target_path: str,
        *,
        include_maintenance: Optional[bool] = None,
    ) -> tuple[bool, str]:
        """Formatta e genera l'output per PDF (`export_pdf`) di `HousekeepingReportRunner`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            target_path (str): Percorso sul filesystem per destinazione / target percorso (`target_path`).
            include_maintenance (Optional[bool]): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        inc_maint = (
            include_maintenance
            if include_maintenance is not None
            else get_housekeeping_include_maintenance()
        )
        ok, saved_path, _ = _doc_client().generate_housekeeping_pdf(
            report,
            include_maintenance=inc_maint,
            output_path=target_path,
        )
        return ok, saved_path

    @staticmethod
    def export_excel(
        report: HousekeepingReport,
        target_path: str,
        *,
        include_maintenance: Optional[bool] = None,
    ) -> tuple[bool, str]:
        """Formatta e genera l'output per Excel (`export_excel`) di `HousekeepingReportRunner`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            target_path (str): Percorso sul filesystem per destinazione / target percorso (`target_path`).
            include_maintenance (Optional[bool]): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        inc_maint = (
            include_maintenance
            if include_maintenance is not None
            else get_housekeeping_include_maintenance()
        )
        ok, res_msg, _ = _doc_client().generate_housekeeping_excel(
            report,
            include_maintenance=inc_maint,
            output_path=target_path,
        )
        return ok, res_msg

    @staticmethod
    def print_report(
        report: HousekeepingReport,
        *,
        include_maintenance: Optional[bool] = None,
    ) -> tuple[bool, str]:
        """Esegue l'operazione di stampa report (`print_report`) di `HousekeepingReportRunner`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            include_maintenance (Optional[bool]): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        inc_maint = (
            include_maintenance
            if include_maintenance is not None
            else get_housekeeping_include_maintenance()
        )
        return print_housekeeping_report(report, include_maintenance=inc_maint)

    @staticmethod
    def build_email_payload(ctx: dict[str, Any]) -> tuple[str, str, str]:
        """Costruisce e restituisce email payload (`build_email_payload`) di `HousekeepingReportRunner`.

        Args:
            ctx (dict[str, Any]): Parametro relativo a contesto (`ctx`).

        Returns:
            tuple[str, str, str]: Collezione degli elementi estratti o elaborati.
        """
        hotel_name = ctx["hotel_name"]
        date_str = ctx["date"]
        try:
            subject = get_housekeeping_email_subject().format(**ctx)
        except Exception:
            subject = f"Situazione Governante {hotel_name} - {date_str}"
        try:
            body = get_housekeeping_email_template().format(**ctx)
        except Exception:
            body = f"In allegato la Situazione Governante di {hotel_name} per {date_str}."
        recipients = ", ".join(get_housekeeping_email_recipients())
        return recipients, subject, body

    @staticmethod
    def build_whatsapp_message(ctx: dict[str, Any]) -> tuple[str, str]:
        """Costruisce e restituisce whatsapp messaggio (`build_whatsapp_message`) di `HousekeepingReportRunner`.

        Args:
            ctx (dict[str, Any]): Parametro relativo a contesto (`ctx`).

        Returns:
            tuple[str, str]: Collezione degli elementi estratti o elaborati.
        """
        hotel_name = ctx["hotel_name"]
        date_str = ctx["date"]
        try:
            body = get_housekeeping_whatsapp_template().format(**ctx)
        except Exception:
            body = f"Situazione Governante {hotel_name} - {date_str}"
        return get_housekeeping_whatsapp_recipient(), body
