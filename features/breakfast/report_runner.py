"""Modulo `features/breakfast/report_runner.py` dedicato a report esecutore (del modulo Report Colazioni)."""
from __future__ import annotations

import os
from datetime import date, datetime
from typing import Any, Optional, Sequence

from core.paths import app_dir
from core.property_profile import get_property_profile
from features.breakfast.config import get_breakfast_weekly_summary_recipients
from features.breakfast.domain import BreakfastDayReport, BreakfastForecastDay
from features.breakfast.excel_manager import BreakfastWeeklyExcelManager
from features.breakfast.pdf_export import BreakfastPdfGenerator


from core.service_ports import get_core_service_client, get_document_service_client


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


def _doc_client():
    """Esegue l'operazione di documento client (`_doc_client`) (del modulo Report Colazioni).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    return get_document_service_client()


def _core_client():
    """Esegue l'operazione di nucleo client (`_core_client`) (del modulo Report Colazioni).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    return get_core_service_client()


class BreakfastReportRunner:
    """Coordinatore operativo `BreakfastReportRunner` responsabile di colazioni report esecutore (del modulo Report Colazioni).

    Attributes:
        excel_manager_cls: Parametro relativo a Excel gestore cls (`excel_manager_cls`).
        pdf_generator_cls: Parametro relativo a PDF generatore cls (`pdf_generator_cls`).
    """

    def __init__(
        self,
        *,
        excel_manager_cls: Any = None,
        pdf_generator_cls: Any = None,
    ) -> None:
        """Inizializza una nuova istanza di `BreakfastReportRunner` configurando lo stato interno e le dipendenze.

        Args:
            excel_manager_cls (Any): Parametro relativo a Excel gestore cls (`excel_manager_cls`).
            pdf_generator_cls (Any): Parametro relativo a PDF generatore cls (`pdf_generator_cls`).
        """
        self.excel_manager_cls = excel_manager_cls or BreakfastWeeklyExcelManager
        self.pdf_generator_cls = pdf_generator_cls or BreakfastPdfGenerator

    def generate_day_pdf(
        self,
        report: BreakfastDayReport,
        *,
        output_pdf_path: Optional[str] = None,
        hotel_name: Optional[str] = None,
    ) -> tuple[bool, str]:
        """Costruisce e restituisce giorno PDF (`generate_day_pdf`) di `BreakfastReportRunner`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            output_pdf_path (Optional[str]): Percorso sul filesystem per output PDF percorso (`output_pdf_path`).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        resolved_hotel = hotel_name or get_hotel_name() or get_property_profile().short_hotel_name
        if not output_pdf_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            pdf_name = f"Cruscotto_Pasti_{report.service_date.strftime('%Y%m%d')}.pdf"
            output_pdf_path = os.path.join(temp_dir, pdf_name)
        if self.pdf_generator_cls is BreakfastPdfGenerator:
            ok, saved_path, _ = _doc_client().generate_breakfast_pdf(
                report,
                hotel_name=resolved_hotel,
                output_path=output_pdf_path,
            )
            return ok, saved_path
        return self.pdf_generator_cls.generate_pdf(
            report=report,
            output_pdf_path=output_pdf_path,
            hotel_name=resolved_hotel,
        )

    def generate_forecast_pdf(
        self,
        forecast_days: Sequence[BreakfastForecastDay],
        *,
        generated_from_date: Optional[date] = None,
        output_pdf_path: Optional[str] = None,
        hotel_name: Optional[str] = None,
    ) -> tuple[bool, str]:
        """Genera il PDF autonomo del Forecast Colazioni 7 giorni (`generate_forecast_pdf`).

        Args:
            forecast_days (Sequence[BreakfastForecastDay]): Giorni previsionali da includere.
            generated_from_date (Optional[date]): Data base di riferimento estrazione.
            output_pdf_path (Optional[str]): Percorso locale opzionale del file PDF.
            hotel_name (Optional[str]): Denominazione struttura alberghiera.

        Returns:
            tuple[bool, str]: Esito booleano e percorso PDF salvato o messaggio di errore.
        """
        resolved_hotel = hotel_name or get_hotel_name() or get_property_profile().short_hotel_name
        ref_d = generated_from_date or (forecast_days[0].service_date if forecast_days else date.today())
        if not output_pdf_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            output_pdf_path = os.path.join(temp_dir, f"Forecast_Colazioni_{ref_d:%Y%m%d}.pdf")
        if self.pdf_generator_cls is BreakfastPdfGenerator:
            ok, saved_path, _ = _doc_client().generate_breakfast_forecast_pdf(
                forecast_days,
                generated_from_date=generated_from_date,
                hotel_name=resolved_hotel,
                output_path=output_pdf_path,
            )
            return ok, saved_path
        return self.pdf_generator_cls.generate_forecast_pdf(
            forecast_days=forecast_days,
            output_pdf_path=output_pdf_path,
            hotel_name=resolved_hotel,
            generated_from_date=generated_from_date,
        )

    def print_day_pdf(
        self,
        report: BreakfastDayReport,
        *,
        hotel_name: Optional[str] = None,
        printer_name: Optional[str] = None,
    ) -> tuple[bool, str]:
        """Esegue l'operazione di stampa giorno PDF (`print_day_pdf`) di `BreakfastReportRunner`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            printer_name (Optional[str]): Stringa o testo per stampante nome (`printer_name`).

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        if not report.rooms:
            return False, "Non ci sono alloggi da stampare."
        resolved_hotel = hotel_name or get_hotel_name() or get_property_profile().short_hotel_name
        return self.pdf_generator_cls.print_to_default_printer(
            report=report,
            hotel_name=resolved_hotel,
            printer_name=printer_name,
        )

    def render_weekly_summary_image(
        self,
        excel_path: str,
        *,
        sunday_date: Optional[date] = None,
        hotel_name: Optional[str] = None,
        output_image_path: Optional[str] = None,
    ) -> tuple[bool, str, dict]:
        """Formatta e genera l'output per settimanale riepilogo immagine (`render_weekly_summary_image`) di `BreakfastReportRunner`.

        Args:
            excel_path (str): Percorso del file Excel settimanale delle colazioni (`.xlsx`).
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            output_image_path (Optional[str]): Percorso sul filesystem per output immagine percorso (`output_image_path`).

        Returns:
            tuple[bool, str, dict]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        resolved_hotel = hotel_name or get_hotel_name() or get_property_profile().short_hotel_name
        s_date = sunday_date or date.today()
        if not output_image_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            img_name = f"Riepilogo_Settimanale_Colazioni_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            output_image_path = os.path.join(temp_dir, img_name)

        if self.excel_manager_cls is BreakfastWeeklyExcelManager:
            ok, img_res, stats, _ = _doc_client().generate_breakfast_weekly_image(
                excel_path,
                sunday_date=s_date,
                hotel_name=resolved_hotel,
                output_path=output_image_path,
            )
            return ok, img_res, stats

        return self.excel_manager_cls.render_weekly_grid_image(
            file_path=excel_path,
            output_image_path=output_image_path,
            hotel_name=resolved_hotel,
            sunday_date=s_date,
        )

    def send_weekly_summary_archive(
        self,
        *,
        excel_path: str,
        image_path: str = "",
        stats: Optional[dict] = None,
        sunday_date: date,
        recipients: Optional[str] = None,
        hotel_name: Optional[str] = None,
    ) -> tuple[bool, str]:
        """Invia o notifica settimanale riepilogo archivio (`send_weekly_summary_archive`) di `BreakfastReportRunner`.

        Args:
            excel_path (str): Percorso del file Excel settimanale delle colazioni (`.xlsx`).
            image_path (str): Percorso sul filesystem per immagine percorso (`image_path`).
            stats (Optional[dict]): Parametro relativo a statistiche (`stats`).
            sunday_date (date): Data della domenica di chiusura della settimana colazioni.
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        target_rec = (recipients or get_breakfast_weekly_summary_recipients() or "").strip()
        if not target_rec:
            return False, "Nessun destinatario email configurato per il riepilogo settimanale."

        try:
            res = _core_client().run_breakfast_weekly(
                sunday_date=sunday_date,
                excel_path=excel_path or None,
                delivery_channel="email",
                recipients=target_rec,
                only_if_changed=False,
                trigger_source="manual_ui",
            )
        except Exception as exc:
            return False, str(exc)

        ok = bool(res.get("ok"))
        msg = str(res.get("error_message") or res.get("summary") or "")
        return ok, msg
