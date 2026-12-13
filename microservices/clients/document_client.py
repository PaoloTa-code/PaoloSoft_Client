"""Modulo `microservices/clients/document_client.py` dedicato a documento client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import base64
from dataclasses import fields as dataclass_fields, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
import os
from typing import Any, Optional, Sequence

from core.paths import app_dir
from core.property_profile import get_property_profile
from features.breakfast.domain import BreakfastDayReport, BreakfastForecastDay, BreakfastReportDiff
from features.housekeeping.domain import HousekeepingReport
from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import ServiceClientError


def _json_safe(value: Any) -> Any:
    """Esegue l'operazione di JSON sicuro (`_json_safe`) (dell'architettura Microservizi FastAPI).

    Args:
        value (Any): Valore da assegnare, convertire o validare.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return {f.name: _json_safe(getattr(value, f.name)) for f in dataclass_fields(value)}
    if isinstance(value, Enum):
        return _json_safe(value.value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    return str(value)


def breakfast_report_to_payload(report: BreakfastDayReport) -> dict[str, Any]:
    """Esegue l'operazione di colazioni report a payload (`breakfast_report_to_payload`) (dell'architettura Microservizi FastAPI).

    Args:
        report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    return _json_safe(report)


def housekeeping_report_to_payload(report: HousekeepingReport) -> dict[str, Any]:
    """Esegue l'operazione di Situazione Governante report a payload (`housekeeping_report_to_payload`) (dell'architettura Microservizi FastAPI).

    Args:
        report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    return _json_safe(report)


def _materialize_binary_if_needed(resp: dict[str, Any], local_output_path: Optional[str]) -> tuple[str, Optional[bytes]]:
    """Esegue l'operazione di materialize binary se necessario (`_materialize_binary_if_needed`) (dell'architettura Microservizi FastAPI).

    Args:
        resp (dict[str, Any]): Parametro relativo a risposta (`resp`).
        local_output_path (Optional[str]): Percorso sul filesystem per locale output percorso (`local_output_path`).

    Returns:
        tuple[str, Optional[bytes]]: Collezione degli elementi estratti o elaborati.
    """
    raw_b64 = resp.get("content_base64")
    raw_bytes = base64.b64decode(raw_b64.encode("ascii")) if raw_b64 else None
    out_path = str(resp.get("output_path") or "").strip()
    if local_output_path and raw_bytes is not None:
        clean_local = os.path.normpath(local_output_path)
        parent = os.path.dirname(os.path.abspath(clean_local))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(clean_local, "wb") as fh:
            fh.write(raw_bytes)
        out_path = clean_local
    return out_path, raw_bytes


class DocumentServiceClient(BaseServiceClient):
    """Client HTTP `DocumentServiceClient` verso il microservizio `document` per il rendering HTML/PDF/DOCX/Excel."""

    def __init__(self, **kwargs: Any) -> None:
        """Inizializza una nuova istanza di `DocumentServiceClient` configurando lo stato interno e le dipendenze.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__("document", **kwargs)

    def render_html(
        self,
        context: dict[str, Any],
        *,
        template_name: str = "live_preview.html",
        template_path: Optional[str] = None,
    ) -> str:
        """Formatta e genera l'output per HTML (`render_html`) di `DocumentServiceClient`.

        Args:
            context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            template_name (str): Stringa o testo per modello (template) nome (`template_name`).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        res = self._http().post(
            "/api/v1/documents/render/html",
            json={
                "context": _json_safe(context),
                "template_name": template_name,
                "template_path": template_path,
            },
        )
        return str(res.get("html") or "")

    def render_docx(
        self,
        context: dict[str, Any],
        output_path: str,
        *,
        template_name: str = "base_template.docx",
        template_path: Optional[str] = None,
    ) -> str:
        """Formatta e genera l'output per documento Word DOCX (`render_docx`) di `DocumentServiceClient`.

        Args:
            context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            output_path (str): Percorso di destinazione in cui salvare il file generato.
            template_name (str): Stringa o testo per modello (template) nome (`template_name`).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        res = self._http().post(
            "/api/v1/documents/render/docx",
            json={
                "context": _json_safe(context),
                "template_name": template_name,
                "template_path": template_path,
                "output_path": None,
                "return_base64": True,
            },
        )
        saved_path, _ = _materialize_binary_if_needed(res, output_path)
        return saved_path

    def render_quote_series_excel(
        self,
        context: dict[str, Any],
        output_path: str,
    ) -> str:
        """Richiede al Document Service la generazione del file Excel (.xlsx) per una Serie di Gruppi (`render_quote_series_excel`).

        Args:
            context (dict[str, Any]): Contesto documento prodotto da `DocumentContextBuilder`.
            output_path (str): Percorso locale su cui salvare il file `.xlsx` restituito dal Server.

        Returns:
            str: Percorso locale del file `.xlsx` salvato.
        """
        res = self._http().post(
            "/api/v1/documents/render/quote-series-excel",
            json={
                "context": _json_safe(context),
                "output_path": None,
                "return_base64": True,
            },
        )
        saved_path, _ = _materialize_binary_if_needed(res, output_path)
        return saved_path

    def render_whatsapp_text(self, context: dict[str, Any], *, template_path: Optional[str] = None) -> str:
        """Formatta e genera l'output per whatsapp testo (`render_whatsapp_text`) di `DocumentServiceClient`.

        Args:
            context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        res = self._http().post(
            "/api/v1/documents/render/whatsapp-text",
            json={"context": _json_safe(context), "template_path": template_path},
        )
        return str(res.get("text") or "")

    def render_pdf(
        self,
        html: str,
        output_path: str,
        *,
        margins_mm: tuple[float, float, float, float] = (11.0, 8.0, 11.0, 8.0),
        enforce_table_borders: bool = True,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Formatta e genera l'output per PDF (`render_pdf`) di `DocumentServiceClient`.

        Args:
            html (str): Parametro relativo a HTML (`html`).
            output_path (str): Percorso di destinazione in cui salvare il file generato.
            margins_mm (tuple[float, float, float, float]): Parametro relativo a margins mm (`margins_mm`).
            enforce_table_borders (bool): Parametro relativo a enforce tabella bordi (`enforce_table_borders`).

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        try:
            res = self._http().post(
                "/api/v1/documents/render/pdf",
                json={
                    "html": html,
                    "output_path": None,
                    "margins_mm": list(margins_mm),
                    "enforce_table_borders": enforce_table_borders,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, output_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_breakfast_pdf(
        self,
        report: BreakfastDayReport,
        *,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
        diff: Optional[BreakfastReportDiff] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Costruisce e restituisce colazioni PDF (`generate_breakfast_pdf`) di `DocumentServiceClient`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            output_path (Optional[str]): Percorso di destinazione in cui salvare il file generato.
            diff (Optional[BreakfastReportDiff]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        resolved_hotel = (hotel_name or "").strip() or get_property_profile().short_hotel_name
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(
                temp_dir,
                f"Cruscotto_Pasti_{report.service_date.strftime('%Y%m%d')}.pdf",
            )

        try:
            res = self._http().post(
                "/api/v1/documents/breakfast/pdf",
                json={
                    "report": breakfast_report_to_payload(report),
                    "hotel_name": resolved_hotel,
                    "output_path": None,
                    "return_base64": True,
                    "diff": diff.to_dict() if diff is not None else None,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_breakfast_forecast_pdf(
        self,
        forecast_days: Sequence[BreakfastForecastDay],
        *,
        generated_from_date: Optional[date] = None,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera via HTTP il PDF autonomo Forecast Colazioni 7 giorni (`generate_breakfast_forecast_pdf`).

        Args:
            forecast_days (Sequence[BreakfastForecastDay]): Giorni previsionali da esportare.
            generated_from_date (Optional[date]): Data di riferimento di estrazione.
            hotel_name (Optional[str]): Denominazione struttura alberghiera.
            output_path (Optional[str]): Percorso locale di destinazione.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla `(ok, saved_path, raw_bytes)`.
        """
        resolved_hotel = (hotel_name or "").strip() or get_property_profile().short_hotel_name
        ref_d = generated_from_date or (forecast_days[0].service_date if forecast_days else date.today())
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Forecast_Colazioni_{ref_d.strftime('%Y%m%d')}.pdf")
        try:
            res = self._http().post(
                "/api/v1/documents/breakfast/forecast/pdf",
                json={
                    "forecast_days": [_json_safe(f) for f in forecast_days],
                    "generated_from_date": generated_from_date.isoformat() if generated_from_date else None,
                    "hotel_name": resolved_hotel,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def update_breakfast_weekly_excel(
        self,
        report: BreakfastDayReport,
        *,
        excel_path: str,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        room_service_price: Optional[float] = None,
        hotel_name: Optional[str] = None,
        ignore_orphan_office_locks: bool = False,
    ) -> tuple[bool, str]:
        """Aggiorna e sincronizza colazioni settimanale Excel (`update_breakfast_weekly_excel`) di `DocumentServiceClient`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            excel_path (str): Percorso del file Excel settimanale delle colazioni (`.xlsx`).
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        resolved_hotel = (hotel_name or "").strip() or get_property_profile().short_hotel_name
        try:
            res = self._http().post(
                "/api/v1/documents/breakfast/weekly-excel",
                json={
                    "report": breakfast_report_to_payload(report),
                    "excel_path": excel_path,
                    "adult_price": adult_price,
                    "child_price": child_price,
                    "box_price": box_price,
                    "room_service_price": room_service_price,
                    "hotel_name": resolved_hotel,
                    "ignore_orphan_office_locks": ignore_orphan_office_locks,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc)
        return bool(res.get("ok")), str(res.get("message") or "")

    def generate_breakfast_weekly_image(
        self,
        excel_path: str,
        *,
        sunday_date: Optional[date] = None,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, dict[str, Any], Optional[bytes]]:
        """Costruisce e restituisce colazioni settimanale immagine (`generate_breakfast_weekly_image`) di `DocumentServiceClient`.

        Args:
            excel_path (str): Percorso del file Excel settimanale delle colazioni (`.xlsx`).
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            output_path (Optional[str]): Percorso di destinazione in cui salvare il file generato.

        Returns:
            tuple[bool, str, dict[str, Any], Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        resolved_hotel = (hotel_name or "").strip() or get_property_profile().short_hotel_name
        s_date = sunday_date or date.today()
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(
                temp_dir,
                f"Riepilogo_Settimanale_Colazioni_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png",
            )

        try:
            res = self._http().post(
                "/api/v1/documents/breakfast/weekly-image",
                json={
                    "excel_path": excel_path,
                    "sunday_date": s_date.isoformat(),
                    "hotel_name": resolved_hotel,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), {}, None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, dict(res.get("stats") or {}), raw_bytes

    def generate_housekeeping_pdf(
        self,
        report: HousekeepingReport,
        *,
        include_maintenance: bool = True,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Costruisce e restituisce Situazione Governante PDF (`generate_housekeeping_pdf`) di `DocumentServiceClient`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            include_maintenance (bool): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.
            output_path (Optional[str]): Percorso di destinazione in cui salvare il file generato.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(
                temp_dir,
                f"Situazione_Governante_{report.report_date.strftime('%Y%m%d')}.pdf",
            )

        try:
            res = self._http().post(
                "/api/v1/documents/housekeeping/pdf",
                json={
                    "report": housekeeping_report_to_payload(report),
                    "include_maintenance": include_maintenance,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_housekeeping_excel(
        self,
        report: HousekeepingReport,
        *,
        include_maintenance: bool = True,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Costruisce e restituisce Situazione Governante Excel (`generate_housekeeping_excel`) di `DocumentServiceClient`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            include_maintenance (bool): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.
            output_path (Optional[str]): Percorso di destinazione in cui salvare il file generato.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(
                temp_dir,
                f"Situazione_Governante_{report.report_date.strftime('%Y%m%d')}.xlsx",
            )

        try:
            res = self._http().post(
                "/api/v1/documents/housekeeping/excel",
                json={
                    "report": housekeeping_report_to_payload(report),
                    "include_maintenance": include_maintenance,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_night_audit_pdf(
        self,
        session_data: dict[str, Any],
        *,
        include_other_departments: bool = False,
        selected_departments: Optional[list[str]] = None,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server il PDF A4 del Controllo Addebiti e lo materializza localmente (`generate_night_audit_pdf`).

        Args:
            session_data (dict[str, Any]): Payload sessione Night Audit.
            include_other_departments (bool): Se `True`, include anche altri reparti extra non sospetti.
            selected_departments (Optional[list[str]]): Override opzionale dei reparti selezionati.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso di salvataggio locale desiderato.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_pdf)`.
        """
        audit_compact = str(session_data.get("audit_date") or "").replace("-", "")[:8] or "oggi"
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Controllo_Addebiti_{audit_compact}.pdf")

        try:
            res = self._http().post(
                "/api/v1/documents/night-audit/pdf",
                json={
                    "session": session_data,
                    "include_other_departments": include_other_departments,
                    "selected_departments": list(selected_departments) if selected_departments else None,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_night_audit_excel(
        self,
        session_data: dict[str, Any],
        *,
        include_other_departments: bool = False,
        selected_departments: Optional[list[str]] = None,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server il file Excel `.xlsx` del Controllo Addebiti e lo salva localmente (`generate_night_audit_excel`).

        Args:
            session_data (dict[str, Any]): Payload sessione Night Audit.
            include_other_departments (bool): Se `True`, include anche altri reparti extra non sospetti.
            selected_departments (Optional[list[str]]): Override opzionale dei reparti selezionati.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso `.xlsx` di destinazione locale.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_xlsx)`.
        """
        audit_compact = str(session_data.get("audit_date") or "").replace("-", "")[:8] or "oggi"
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Controllo_Addebiti_{audit_compact}.xlsx")

        try:
            res = self._http().post(
                "/api/v1/documents/night-audit/excel",
                json={
                    "session": session_data,
                    "include_other_departments": include_other_departments,
                    "selected_departments": list(selected_departments) if selected_departments else None,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_night_audit_summary_pdf(
        self,
        summary_data: dict[str, Any],
        *,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server il PDF A4 integrale del Riepilogo Periodo Night Audit (`generate_night_audit_summary_pdf`).

        Args:
            summary_data (dict[str, Any]): Payload riepilogo periodo da `GET /api/v1/night-audit/summary`.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso locale desiderato.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_pdf)`.
        """
        s_iso = str(summary_data.get("start_date") or "").replace("-", "")[:8] or "inizio"
        e_iso = str(summary_data.get("end_date") or s_iso).replace("-", "")[:8]
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Riepilogo_Addebiti_{s_iso}_{e_iso}.pdf")

        try:
            res = self._http().post(
                "/api/v1/documents/night-audit/summary/pdf",
                json={
                    "summary": summary_data,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_night_audit_summary_excel(
        self,
        summary_data: dict[str, Any],
        *,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server l'Excel `.xlsx` multi-foglio integrale del Riepilogo Periodo (`generate_night_audit_summary_excel`).

        Args:
            summary_data (dict[str, Any]): Payload riepilogo periodo da `GET /api/v1/night-audit/summary`.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso `.xlsx` locale desiderato.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_xlsx)`.
        """
        s_iso = str(summary_data.get("start_date") or "").replace("-", "")[:8] or "inizio"
        e_iso = str(summary_data.get("end_date") or s_iso).replace("-", "")[:8]
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Riepilogo_Addebiti_{s_iso}_{e_iso}.xlsx")

        try:
            res = self._http().post(
                "/api/v1/documents/night-audit/summary/excel",
                json={
                    "summary": summary_data,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_credits_audit_pdf(
        self,
        session_data: dict[str, Any],
        *,
        selected_groups: Optional[list[str]] = None,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server il PDF A4 del Controllo Accrediti e lo materializza localmente (`generate_credits_audit_pdf`).

        Args:
            session_data (dict[str, Any]): Payload sessione Controllo Accrediti.
            selected_groups (Optional[list[str]]): Override opzionale gruppi selezionati.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso di salvataggio locale.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_pdf)`.
        """
        audit_compact = str(session_data.get("audit_date") or "").replace("-", "")[:8] or "oggi"
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Controllo_Accrediti_{audit_compact}.pdf")

        try:
            res = self._http().post(
                "/api/v1/documents/credits-audit/pdf",
                json={
                    "session": session_data,
                    "selected_groups": list(selected_groups) if selected_groups else None,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_credits_audit_excel(
        self,
        session_data: dict[str, Any],
        *,
        selected_groups: Optional[list[str]] = None,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server il file Excel `.xlsx` del Controllo Accrediti (`generate_credits_audit_excel`).

        Args:
            session_data (dict[str, Any]): Payload sessione Controllo Accrediti.
            selected_groups (Optional[list[str]]): Override opzionale gruppi selezionati.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso locale `.xlsx`.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_xlsx)`.
        """
        audit_compact = str(session_data.get("audit_date") or "").replace("-", "")[:8] or "oggi"
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Controllo_Accrediti_{audit_compact}.xlsx")

        try:
            res = self._http().post(
                "/api/v1/documents/credits-audit/excel",
                json={
                    "session": session_data,
                    "selected_groups": list(selected_groups) if selected_groups else None,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_credits_audit_summary_pdf(
        self,
        summary_data: dict[str, Any],
        *,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server il PDF A4 Landscape del Riepilogo Periodo Accrediti (`generate_credits_audit_summary_pdf`).

        Args:
            summary_data (dict[str, Any]): Payload riepilogo periodo.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso locale desiderato.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_pdf)`.
        """
        s_iso = str(summary_data.get("start_date") or "").replace("-", "")[:8] or "inizio"
        e_iso = str(summary_data.get("end_date") or s_iso).replace("-", "")[:8]
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Riepilogo_Accrediti_{s_iso}_{e_iso}.pdf")

        try:
            res = self._http().post(
                "/api/v1/documents/credits-audit/summary/pdf",
                json={
                    "summary": summary_data,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes

    def generate_credits_audit_summary_excel(
        self,
        summary_data: dict[str, Any],
        *,
        hotel_name: Optional[str] = None,
        output_path: Optional[str] = None,
    ) -> tuple[bool, str, Optional[bytes]]:
        """Genera lato Server l'Excel `.xlsx` a 4 fogli del Riepilogo Periodo Accrediti (`generate_credits_audit_summary_excel`).

        Args:
            summary_data (dict[str, Any]): Payload riepilogo periodo.
            hotel_name (Optional[str]): Nome struttura opzionale.
            output_path (Optional[str]): Percorso `.xlsx` locale.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tripla `(ok, percorso_o_errore, bytes_xlsx)`.
        """
        s_iso = str(summary_data.get("start_date") or "").replace("-", "")[:8] or "inizio"
        e_iso = str(summary_data.get("end_date") or s_iso).replace("-", "")[:8]
        target_path = (output_path or "").strip()
        if not target_path:
            temp_dir = os.path.join(app_dir(), "temp")
            os.makedirs(temp_dir, exist_ok=True)
            target_path = os.path.join(temp_dir, f"Riepilogo_Accrediti_{s_iso}_{e_iso}.xlsx")

        try:
            res = self._http().post(
                "/api/v1/documents/credits-audit/summary/excel",
                json={
                    "summary": summary_data,
                    "hotel_name": hotel_name,
                    "output_path": None,
                    "return_base64": True,
                },
            )
        except ServiceClientError as exc:
            return False, str(exc), None
        saved_path, raw_bytes = _materialize_binary_if_needed(res, target_path)
        return bool(res.get("ok")), saved_path, raw_bytes
