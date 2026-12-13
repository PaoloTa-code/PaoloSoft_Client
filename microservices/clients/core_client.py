"""Modulo `microservices/clients/core_client.py` dedicato a nucleo client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import base64
from datetime import date
from typing import Any, Optional

from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import ServiceApiError


class CoreApiClient(BaseServiceClient):
    """Modello ORM SQLAlchemy `CoreApiClient` per la persistenza di nucleo API client (dell'architettura Microservizi FastAPI).

    Attributes:
        _registry: Parametro relativo a registro (`_registry`).
    """

    def __init__(self, registry: Optional[Any] = None, **kwargs: Any) -> None:
        """Inizializza una nuova istanza di `CoreApiClient` configurando lo stato interno e le dipendenze.

        Args:
            registry (Optional[Any]): Istanza del registro dei provider o degli adattatori.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__("core_api", **kwargs)
        self._registry = registry

    def system_health(self, *, timeout: float = 4.0) -> dict[str, Any]:
        """Esegue l'operazione di sistema stato di salute (/health) (`system_health`) di `CoreApiClient`.

        Args:
            timeout (float): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().get("/api/v1/system/health", timeout=timeout)

    def run_breakfast_daily(
        self,
        *,
        for_day: str = "today",
        query_date: Optional[date] = None,
        service_date: Optional[date] = None,
        update_excel: bool = False,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        only_if_changed: bool = False,
        auto_print: bool = False,
        printer_name: Optional[str] = None,
        dry_run: bool = False,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Esegue la procedura di colazioni giornaliero (`run_breakfast_daily`) di `CoreApiClient`.

        Args:
            for_day (str): Parametro relativo a per giorno (`for_day`).
            query_date (Optional[date]): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (Optional[date]): Data effettiva di fruizione del servizio (colazione o governante).
            update_excel (bool): Parametro relativo a aggiornamento Excel (`update_excel`).
            delivery_channel (Optional[str]): Canale di recapito selezionato per l'invio del report.
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            whatsapp_recipients (Optional[str]): Elenco dei numeri di telefono destinatari per l'invio tramite WhatsApp.
            only_if_changed (bool): Parametro relativo a esclusivamente se modificato (`only_if_changed`).
            auto_print (bool): Flag booleano di controllo per automatico stampa (`auto_print`).
            printer_name (Optional[str]): Stringa o testo per stampante nome (`printer_name`).
            dry_run (bool): Se `True`, simula l'operazione senza apportare modifiche persistenti o inviare comunicazioni.
            trigger_source (str): Origine che ha innescato l'esecuzione del job (es. `'scheduler'`, `'manual_ui'`, `'cli'`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        payload = {
            "for_day": for_day,
            "query_date": query_date.isoformat() if query_date else None,
            "service_date": service_date.isoformat() if service_date else None,
            "update_excel": update_excel,
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "only_if_changed": only_if_changed,
            "auto_print": auto_print,
            "printer_name": printer_name,
            "dry_run": dry_run,
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/breakfast/send-daily", json=payload)

    def run_breakfast_weekly(
        self,
        *,
        sunday_date: Optional[date] = None,
        excel_path: Optional[str] = None,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        only_if_changed: bool = False,
        dry_run: bool = False,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Esegue la procedura di colazioni settimanale (`run_breakfast_weekly`) di `CoreApiClient`.

        Args:
            sunday_date (Optional[date]): Data della domenica di chiusura della settimana colazioni.
            excel_path (Optional[str]): Percorso del file Excel settimanale delle colazioni (`.xlsx`).
            delivery_channel (Optional[str]): Canale di recapito selezionato per l'invio del report.
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            whatsapp_recipients (Optional[str]): Elenco dei numeri di telefono destinatari per l'invio tramite WhatsApp.
            only_if_changed (bool): Parametro relativo a esclusivamente se modificato (`only_if_changed`).
            dry_run (bool): Se `True`, simula l'operazione senza apportare modifiche persistenti o inviare comunicazioni.
            trigger_source (str): Origine che ha innescato l'esecuzione del job (es. `'scheduler'`, `'manual_ui'`, `'cli'`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        payload = {
            "sunday_date": sunday_date.isoformat() if sunday_date else None,
            "excel_path": excel_path,
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "only_if_changed": only_if_changed,
            "dry_run": dry_run,
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/breakfast/send-weekly", json=payload)

    def run_breakfast_forecast(
        self,
        *,
        start_day: str = "tomorrow",
        start_date: Optional[date] = None,
        days_count: int = 7,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        only_if_changed: bool = False,
        auto_print: bool = False,
        printer_name: Optional[str] = None,
        dry_run: bool = False,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Avvia il job schedulato Forecast Colazioni 7 giorni su Core API (`run_breakfast_forecast`).

        Args:
            start_day (str): Giorno di partenza relativo (`'tomorrow'` o `'today'`).
            start_date (Optional[date]): Data iniziale esplicita opzionale.
            days_count (int): Numero di giorni del forecast (default `7`).
            delivery_channel (Optional[str]): Canale invio (`'email'`, `'whatsapp'`, `'both'`).
            recipients (Optional[str]): Override destinatari email.
            whatsapp_recipients (Optional[str]): Override numeri WhatsApp.
            only_if_changed (bool): Invia solo se cambiato dall'ultimo invio.
            auto_print (bool): Flag stampa automatica PDF.
            printer_name (Optional[str]): Stampante Windows opzionale.
            dry_run (bool): Modalità simulazione senza invio.
            trigger_source (str): Origine esecuzione job.

        Returns:
            dict[str, Any]: Esito completo dell'esecuzione job.
        """
        payload = {
            "start_day": start_day,
            "start_date": start_date.isoformat() if start_date else None,
            "days_count": int(days_count or 7),
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "only_if_changed": only_if_changed,
            "auto_print": auto_print,
            "printer_name": printer_name,
            "dry_run": dry_run,
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/breakfast/send-forecast", json=payload)

    def run_options_check_expired(
        self,
        *,
        notify: bool = True,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        report_only_on_activity: bool = True,
        dry_run: bool = False,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Esegue la procedura di opzioni verifica scadute (`run_options_check_expired`) di `CoreApiClient`.

        Args:
            notify (bool): Parametro relativo a notifica (`notify`).
            delivery_channel (Optional[str]): Canale di recapito selezionato per l'invio del report.
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            whatsapp_recipients (Optional[str]): Elenco dei numeri di telefono destinatari per l'invio tramite WhatsApp.
            report_only_on_activity (bool): Parametro relativo a report esclusivamente su activity (`report_only_on_activity`).
            dry_run (bool): Se `True`, simula l'operazione senza apportare modifiche persistenti o inviare comunicazioni.
            trigger_source (str): Origine che ha innescato l'esecuzione del job (es. `'scheduler'`, `'manual_ui'`, `'cli'`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        payload = {
            "notify": notify,
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "report_only_on_activity": report_only_on_activity,
            "dry_run": dry_run,
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/options/check-expired", json=payload)

    def run_housekeeping_daily(
        self,
        *,
        for_day: str = "tomorrow",
        target_date: Optional[date] = None,
        include_maintenance: Optional[bool] = None,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        only_if_changed: bool = False,
        dry_run: bool = False,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Esegue la procedura di Situazione Governante giornaliero (`run_housekeeping_daily`) di `CoreApiClient`.

        Args:
            for_day (str): Parametro relativo a per giorno (`for_day`).
            target_date (Optional[date]): Data o timestamp di riferimento per destinazione / target data (`target_date`).
            include_maintenance (Optional[bool]): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.
            delivery_channel (Optional[str]): Canale di recapito selezionato per l'invio del report.
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            whatsapp_recipients (Optional[str]): Elenco dei numeri di telefono destinatari per l'invio tramite WhatsApp.
            only_if_changed (bool): Parametro relativo a esclusivamente se modificato (`only_if_changed`).
            dry_run (bool): Se `True`, simula l'operazione senza apportare modifiche persistenti o inviare comunicazioni.
            trigger_source (str): Origine che ha innescato l'esecuzione del job (es. `'scheduler'`, `'manual_ui'`, `'cli'`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        payload = {
            "for_day": for_day,
            "target_date": target_date.isoformat() if target_date else None,
            "include_maintenance": include_maintenance,
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "only_if_changed": only_if_changed,
            "dry_run": dry_run,
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/housekeeping/send-daily", json=payload)

    def run_night_audit_summary(
        self,
        *,
        date_range_preset: str = "yesterday",
        last_n_days: int = 7,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        departments: Optional[list[str]] = None,
        sync_from_pms: bool = True,
        include_other_departments: bool = False,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        only_if_changed: bool = False,
        dry_run: bool = False,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Avvia sul Server il job Riepilogo Addebiti Bar & Ristorante (`run_night_audit_summary`).

        Args:
            date_range_preset (str): Preset intervallo relativo (`yesterday`, `last_7_days`, ecc.).
            last_n_days (int): Numero giorni per `last_n_days`.
            start_date (Optional[date]): Data iniziale esplicita opzionale.
            end_date (Optional[date]): Data finale esplicita opzionale.
            departments (Optional[list[str]]): Filtro reparti opzionale.
            sync_from_pms (bool): Se `True`, sincronizza prima dal PMS i giorni mancanti/aperti.
            include_other_departments (bool): Se `True`, include altri reparti extra.
            delivery_channel (Optional[str]): Canale recapito (`email`, `whatsapp`, `both`).
            recipients (Optional[str]): Override destinatari Email.
            whatsapp_recipients (Optional[str]): Override numeri WhatsApp.
            only_if_changed (bool): Se `True`, salta invio se invariato.
            dry_run (bool): Se `True`, simula senza inviare comunicazioni.
            trigger_source (str): Origine del trigger.

        Returns:
            dict[str, Any]: Esito esecuzione job restituito da `core-api`.
        """
        payload = {
            "date_range_preset": date_range_preset,
            "last_n_days": int(last_n_days),
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "departments": list(departments) if departments else None,
            "sync_from_pms": bool(sync_from_pms),
            "include_other_departments": bool(include_other_departments),
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "only_if_changed": bool(only_if_changed),
            "dry_run": bool(dry_run),
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/night-audit/send-summary", json=payload, timeout=180.0)

    def run_db_backup(
        self,
        *,
        output_dir: Optional[str] = None,
        retention_days: int = 30,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        trigger_source: str = "cli",
    ) -> dict[str, Any]:
        """Esegue la procedura di database backup (`run_db_backup`) di `CoreApiClient`.

        Args:
            output_dir (Optional[str]): Directory di output in cui salvare gli artefatti o gli script generati.
            retention_days (int): Parametro relativo a retention giorni (`retention_days`).
            delivery_channel (Optional[str]): Canale di recapito selezionato per l'invio del report.
            recipients (Optional[str]): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            whatsapp_recipients (Optional[str]): Elenco dei numeri di telefono destinatari per l'invio tramite WhatsApp.
            trigger_source (str): Origine che ha innescato l'esecuzione del job (es. `'scheduler'`, `'manual_ui'`, `'cli'`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        payload = {
            "output_dir": output_dir,
            "retention_days": retention_days,
            "delivery_channel": delivery_channel,
            "recipients": recipients,
            "whatsapp_recipients": whatsapp_recipients,
            "trigger_source": trigger_source,
        }
        return self._http().post("/api/v1/jobs/db/backup", json=payload)

    def list_job_runs(
        self,
        *,
        limit: int = 50,
        job_name: Optional[str] = None,
        status: Optional[str] = None,
        unacknowledged: bool = False,
        include_success_notifications: bool = False,
    ) -> list[dict[str, Any]]:
        """Elenca gli elementi relativi a job schedulato esecuzioni (`list_job_runs`) di `CoreApiClient`.

        Args:
            limit (int): Numero massimo di record o messaggi da restituire.
            job_name (Optional[str]): Stringa o testo per job schedulato nome (`job_name`).
            status (Optional[str]): Stato contabile, operativo o del documento.
            unacknowledged (bool): Parametro relativo a non confermate (`unacknowledged`).
            include_success_notifications (bool): Flag booleano di controllo per inclusione success notifiche (`include_success_notifications`).

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        params: dict[str, Any] = {
            "limit": limit,
            "unacknowledged": unacknowledged,
            "include_success": include_success_notifications,
        }
        if job_name:
            params["job_name"] = job_name
        if status:
            params["status"] = status
        res = self._http().get("/api/v1/jobs/runs", params=params)
        return list(res.get("runs") or [])

    def acknowledge_job_run(self, run_id: int, *, user_name: Optional[str] = None) -> bool:
        """Esegue l'operazione di acknowledge job schedulato esecuzione (`acknowledge_job_run`) di `CoreApiClient`.

        Args:
            run_id (int): Identificativo univoco relativo a esecuzione (`run_id`).
            user_name (Optional[str]): Stringa o testo per utente nome (`user_name`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        try:
            res = self._http().post(
                f"/api/v1/jobs/runs/{int(run_id)}/ack",
                json={"user_name": user_name},
            )
        except ServiceApiError as exc:
            if exc.status_code == 404:
                return False
            raise
        return bool(res.get("ok"))

    def acknowledge_all_job_runs(self, *, user_name: Optional[str] = None) -> int:
        """Esegue l'operazione di acknowledge tutti gli elementi job schedulato esecuzioni (`acknowledge_all_job_runs`) di `CoreApiClient`.

        Args:
            user_name (Optional[str]): Stringa o testo per utente nome (`user_name`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        res = self._http().post(
            "/api/v1/jobs/runs/ack-all",
            json={"user_name": user_name},
        )
        return int(res.get("acknowledged_count") or 0)

    def list_report_dispatches(
        self,
        *,
        limit: int = 50,
        report_key: Optional[str] = None,
        report_date: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        """Elenca gli elementi relativi a report invii (`list_report_dispatches`) di `CoreApiClient`.

        Args:
            limit (int): Numero massimo di record o messaggi da restituire.
            report_key (Optional[str]): Parametro relativo a report chiave (`report_key`).
            report_date (Optional[str]): Data o timestamp di riferimento per report data (`report_date`).

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        params: dict[str, Any] = {"limit": limit}
        if report_key:
            params["report_key"] = report_key
        if report_date:
            params["report_date"] = report_date
        res = self._http().get("/api/v1/jobs/dispatches", params=params)
        return list(res.get("dispatches") or [])

    def record_report_dispatch(
        self,
        *,
        report_key: str,
        report_date: str,
        content_hash: str,
        channel: str = "email",
        recipients: str = "",
        trigger_source: str = "manual_ui",
        summary: str = "",
        snapshot_json: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """Salva in modo persistente report invio (`record_report_dispatch`) di `CoreApiClient`.

        Args:
            report_key (str): Parametro relativo a report chiave (`report_key`).
            report_date (str): Data o timestamp di riferimento per report data (`report_date`).
            content_hash (str): Parametro relativo a contenuto codice hash (`content_hash`).
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
            recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            trigger_source (str): Origine che ha innescato l'esecuzione del job (es. `'scheduler'`, `'manual_ui'`, `'cli'`).
            summary (str): Parametro relativo a riepilogo (`summary`).
            snapshot_json (Optional[str]): Parametro relativo a snapshot JSON (`snapshot_json`).

        Returns:
            Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        res = self._http().post(
            "/api/v1/jobs/dispatches",
            json={
                "report_key": report_key,
                "report_date": report_date,
                "content_hash": content_hash,
                "channel": channel,
                "recipients": recipients,
                "trigger_source": trigger_source,
                "summary": summary,
                "snapshot_json": snapshot_json,
            },
        )
        return res.get("dispatch") if isinstance(res, dict) else None

    def list_pending_deliveries(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Elenca gli elementi relativi a in attesa consegne (`list_pending_deliveries`) di `CoreApiClient`.

        Args:
            status (Optional[str]): Stato contabile, operativo o del documento.
            limit (int): Numero massimo di record o messaggi da restituire.

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        params: dict[str, Any] = {"limit": limit}
        if status:
            params["status"] = status
        res = self._http().get("/api/v1/jobs/outbox", params=params)
        return list(res.get("items") or [])

    def process_pending_deliveries(self) -> dict[str, Any]:
        """Esegue la procedura di in attesa consegne (`process_pending_deliveries`) di `CoreApiClient`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().post("/api/v1/jobs/outbox/process", json={})

    def cancel_pending_delivery(self, item_id: int) -> bool:
        """Chiude, arresta o rilascia in attesa recapito (`cancel_pending_delivery`) di `CoreApiClient`.

        Args:
            item_id (int): Identificativo univoco relativo a elemento (`item_id`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        try:
            res = self._http().delete(f"/api/v1/jobs/outbox/{int(item_id)}")
            return bool(res.get("ok"))
        except ServiceApiError as exc:
            if exc.status_code == 404:
                return False
            raise

    def list_breakfast_ledger_range(
        self,
        *,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        limit: int = 400,
        include_entries: bool = False,
    ) -> dict[str, Any]:
        """Elenca gli elementi relativi a colazioni registro giornaliero colazioni intervallo (`list_breakfast_ledger_range`) di `CoreApiClient`.

        Args:
            start_date (Optional[date]): Data iniziale dell'intervallo temporale richiesto.
            end_date (Optional[date]): Data finale dell'intervallo temporale richiesto.
            limit (int): Numero massimo di record o messaggi da restituire.
            include_entries (bool): Flag booleano di controllo per inclusione voci (`include_entries`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        params: dict[str, Any] = {"limit": limit, "include_entries": include_entries}
        if start_date is not None:
            params["start_date"] = start_date.isoformat()
        if end_date is not None:
            params["end_date"] = end_date.isoformat()
        return self._http().get("/api/v1/breakfast/ledger/range", params=params)

    def get_breakfast_ledger_day(self, service_date: date) -> Optional[dict[str, Any]]:
        """Recupera e restituisce colazioni registro giornaliero colazioni giorno (`get_breakfast_ledger_day`) di `CoreApiClient`.

        Args:
            service_date (date): Data effettiva di fruizione del servizio (colazione o governante).

        Returns:
            Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        try:
            res = self._http().get(f"/api/v1/breakfast/ledger/{service_date.isoformat()}")
        except ServiceApiError as exc:
            if exc.status_code == 404:
                return None
            raise
        return res.get("day") if isinstance(res, dict) else None

    def save_breakfast_ledger_day(
        self,
        service_date: date,
        entries: list[dict[str, Any]],
        *,
        query_date: Optional[date] = None,
        adult_price: Optional[float] = None,
        child_price: Optional[float] = None,
        box_price: Optional[float] = None,
        room_service_price: Optional[float] = None,
        source: str = "manual_history_edit",
        notes: Optional[str] = None,
        sync_excel: bool = False,
        excel_path: Optional[str] = None,
    ) -> dict[str, Any]:
        """Salva in modo persistente colazioni registro giornaliero colazioni giorno (`save_breakfast_ledger_day`) di `CoreApiClient`.

        Args:
            service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
            entries (list[dict[str, Any]]): Parametro relativo a voci (`entries`).
            query_date (Optional[date]): Data di interrogazione del Cruscotto o del Planning PMS.
            adult_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (Optional[float]): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
            source (str): Parametro relativo a sorgente (`source`).
            notes (Optional[str]): Parametro relativo a note (`notes`).
            sync_excel (bool): Parametro relativo a sincronizzazione Excel (`sync_excel`).
            excel_path (Optional[str]): Percorso del file Excel settimanale delle colazioni (`.xlsx`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().put(
            f"/api/v1/breakfast/ledger/{service_date.isoformat()}",
            json={
                "entries": entries,
                "query_date": query_date.isoformat() if query_date else None,
                "adult_price": adult_price,
                "child_price": child_price,
                "box_price": box_price,
                "room_service_price": room_service_price,
                "source": source,
                "notes": notes,
                "sync_excel": sync_excel,
                "excel_path": excel_path,
            },
        )

    def import_breakfast_ledger_excel(
        self,
        file_path: str,
        *,
        reference_year: Optional[int] = None,
        fallback_monday: Optional[date] = None,
        overwrite_existing: bool = True,
        target_date: Optional[date] = None,
    ) -> dict[str, Any]:
        """Esegue l'operazione di importazione colazioni registro giornaliero colazioni Excel (`import_breakfast_ledger_excel`) di `CoreApiClient`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            reference_year (Optional[int]): Parametro relativo a riferimento anno (`reference_year`).
            fallback_monday (Optional[date]): Parametro relativo a fallback lunedì (`fallback_monday`).
            overwrite_existing (bool): Parametro relativo a overwrite esistente (`overwrite_existing`).
            target_date (Optional[date]): Data singola opzionale da importare dal file Excel.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        import base64
        import os

        payload: dict[str, Any] = {
            "file_path": file_path,
            "reference_year": reference_year,
            "fallback_monday": fallback_monday.isoformat() if fallback_monday else None,
            "overwrite_existing": overwrite_existing,
            "target_date": target_date.isoformat() if target_date else None,
        }
        if file_path and os.path.isfile(file_path):
            with open(file_path, "rb") as fh:
                payload["file_base64"] = base64.b64encode(fh.read()).decode("ascii")
            payload["filename"] = os.path.basename(file_path)
        try:
            return self._http().post(
                "/api/v1/breakfast/ledger/import-excel",
                json=payload,
            )
        except ServiceApiError as exc:
            if exc.status_code == 400:
                details = exc.details if isinstance(exc.details, dict) else {}
                return {
                    "ok": False,
                    "error": str(exc),
                    "unmapped_sheets": list(details.get("unmapped_sheets") or []),
                    "imported_days": int(details.get("imported_days") or 0),
                }
            raise

    # ------------------------------------------------------------------
    # System Admin / Compatibility / Backups / Pairing
    # ------------------------------------------------------------------

    def get_system_compatibility(self, *, timeout: float = 4.0) -> dict[str, Any]:
        """Verifica versione, protocollo API e capacità esposte dal Server (`get_system_compatibility`).

        Args:
            timeout (float): Timeout massimo HTTP espresso in secondi.

        Returns:
            dict[str, Any]: Metadati di compatibilità client-server e backend database.
        """
        return self._http().get("/api/v1/system/compatibility", timeout=timeout)

    def list_system_backups(self) -> list[dict[str, Any]]:
        """Recupera l'elenco dei backup database disponibili sul Server (`list_system_backups`).

        Returns:
            list[dict[str, Any]]: Lista ordinata dei file di backup `.fbk` o `.db`.
        """
        res = self._http().get("/api/v1/system/backups")
        return list(res.get("backups") or []) if isinstance(res, dict) else []

    def trigger_system_backup(self) -> dict[str, Any]:
        """Avvia immediatamente un backup online sul Server (`trigger_system_backup`).

        Returns:
            dict[str, Any]: Esito e nome file del backup generato.
        """
        return self._http().post("/api/v1/system/backups")

    def restore_system_backup(self, filename: str, *, confirm_restore: bool = False) -> dict[str, Any]:
        """Ripristina un backup database sul Server previa conferma esplicita (`restore_system_backup`).

        Args:
            filename (str): Nome esatto del file di backup da ripristinare.
            confirm_restore (bool): Conferma esplicita dell'operazione distruttiva.

        Returns:
            dict[str, Any]: Risultato dell'operazione di ripristino sul Server.
        """
        return self._http().post(
            "/api/v1/system/backups/restore",
            json={"filename": filename, "confirm_restore": bool(confirm_restore)},
        )

    def create_pairing_bundle(
        self,
        *,
        server_url: Optional[str] = None,
        rotate_token: bool = False,
        port: int = 27400,
    ) -> dict[str, Any]:
        """Genera un codice e payload `.psconnect` per associare nuove postazioni Client (`create_pairing_bundle`).

        Args:
            server_url (Optional[str]): URL base esplicito opzionale da includere nel bundle.
            rotate_token (bool): Se `True`, ruota il token API LAN rigenerandone uno nuovo.
            port (int): Porta TCP del Server unificato.

        Returns:
            dict[str, Any]: Oggetto contenente `pairing` e stringa `psconnect_json`.
        """
        return self._http().post(
            "/api/v1/system/pairing-code",
            json={
                "server_url": server_url,
                "rotate_token": bool(rotate_token),
                "port": int(port),
            },
        )

    def get_system_admin(self) -> dict[str, Any]:
        """Legge la configurazione amministrativa di rete e scheduler del Server (`get_system_admin`).

        Returns:
            dict[str, Any]: Stato rete, `bind_host`, IP suggerito e presenza token LAN.
        """
        return self._http().get("/api/v1/system/admin")

    def update_system_admin(
        self,
        *,
        bind_host: Optional[str] = None,
        scheduler_engine_enabled: Optional[bool] = None,
        rotate_lan_api_token: bool = False,
        lan_api_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna le impostazioni amministrative di rete e sicurezza del Server (`update_system_admin`).

        Args:
            bind_host (Optional[str]): Interfaccia di ascolto (`127.0.0.1` o `0.0.0.0`).
            scheduler_engine_enabled (Optional[bool]): Flag di abilitazione dello scheduler automatico.
            rotate_lan_api_token (bool): Se `True`, genera un nuovo token API LAN.
            lan_api_token (Optional[str]): Valore esplicito del token API LAN da impostare.

        Returns:
            dict[str, Any]: Stato amministrativo aggiornato dal Server.
        """
        payload: dict[str, Any] = {"rotate_lan_api_token": bool(rotate_lan_api_token)}
        if bind_host is not None:
            payload["bind_host"] = bind_host
        if scheduler_engine_enabled is not None:
            payload["scheduler_engine_enabled"] = bool(scheduler_engine_enabled)
        if lan_api_token is not None:
            payload["lan_api_token"] = lan_api_token
        return self._http().put("/api/v1/system/admin", json=payload)

    # ------------------------------------------------------------------
    # Quotes, Guests & Option Ledger
    # ------------------------------------------------------------------

    def list_quotes(
        self,
        *,
        search: Optional[str] = None,
        document_type: Optional[str] = None,
        status_id: Optional[int] = None,
        only_options: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Ricerca ed elenca preventivi e conferme salvati sul Server (`list_quotes`).

        Args:
            search (Optional[str]): Testo opzionale per ricerca su codice, cognome, nome, email o telefono.
            document_type (Optional[str]): Filtro tipologia (`'Q'` o `'C'`).
            status_id (Optional[int]): Filtro opzionale sull'ID stato documento.
            only_options (bool): Se `True`, filtra i documenti con opzione PMS attiva.
            limit (int): Numero massimo di record restituiti.
            offset (int): Offset paginazione.

        Returns:
            list[dict[str, Any]]: Elenco sintetico dei documenti trovati.
        """
        params: dict[str, Any] = {
            "only_options": bool(only_options),
            "limit": int(limit),
            "offset": int(offset),
        }
        if search:
            params["search"] = search
        if document_type:
            params["document_type"] = document_type
        if status_id is not None:
            params["status_id"] = int(status_id)
        res = self._http().get("/api/v1/quotes", params=params)
        return list(res.get("documents") or []) if isinstance(res, dict) else []

    def peek_next_progressive(self, kind: str = "Q") -> dict[str, Any]:
        """Consulta il prossimo progressivo disponibile senza consumarlo (`peek_next_progressive`).

        Args:
            kind (str): Tipologia documento (`'Q'` o `'C'`).

        Returns:
            dict[str, Any]: Numero progressivo stimato e `preview_hash_id`.
        """
        return self._http().get("/api/v1/quotes/next-progressive", params={"kind": kind})

    def get_quote(self, doc_id: int) -> dict[str, Any]:
        """Carica l'intero oggetto preventivo/conferma dal Server tramite ID (`get_quote`).

        Args:
            doc_id (int): Identificativo numerico del documento sul database Server.

        Returns:
            dict[str, Any]: Dizionario completo serializzato del documento.
        """
        res = self._http().get(f"/api/v1/quotes/{int(doc_id)}")
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def get_quote_by_hash(self, hash_id: str) -> dict[str, Any]:
        """Carica un preventivo o conferma tramite `hash_id` (`get_quote_by_hash`).

        Args:
            hash_id (str): Codice univoco documento (es. `'P2026-0001'`).

        Returns:
            dict[str, Any]: Dizionario completo serializzato del documento.
        """
        res = self._http().get(f"/api/v1/quotes/by-hash/{hash_id}")
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def save_quote(
        self,
        document: dict[str, Any],
        *,
        doc_id: Optional[int] = None,
        assign_progressive: bool = True,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Crea o aggiorna un preventivo/conferma tramite API REST Server (`save_quote`).

        Args:
            document (dict[str, Any]): Payload JSON completo dell'entità `Document`.
            doc_id (Optional[int]): Identificativo database per `PUT` su documento esistente, altrimenti `POST`.
            assign_progressive (bool): Se `True`, assegna automaticamente il progressivo mancante in creazione.
            session_id (Optional[str]): ID sessione client per tracciamento concorrenza.

        Returns:
            dict[str, Any]: Documento persistito e riletto dal Server.
        """
        payload = {
            "document": document,
            "assign_progressive": bool(assign_progressive),
            "session_id": session_id,
        }
        if doc_id is not None:
            res = self._http().put(f"/api/v1/quotes/{int(doc_id)}", json=payload)
        else:
            res = self._http().post("/api/v1/quotes", json=payload)
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def delete_quote(self, doc_id: int) -> bool:
        """Elimina un preventivo/conferma dal database Server (`delete_quote`).

        Args:
            doc_id (int): Identificativo database del documento da eliminare.

        Returns:
            bool: `True` se l'eliminazione è andata a buon fine.
        """
        res = self._http().delete(f"/api/v1/quotes/{int(doc_id)}")
        return bool(res.get("ok")) if isinstance(res, dict) else False

    def patch_quote_status(
        self,
        doc_id: int,
        *,
        status_id: Optional[int] = None,
        dispatch_channel: Optional[str] = None,
        recipient_contact: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna stato catalogo o canale di invio di un documento (`patch_quote_status`).

        Args:
            doc_id (int): Identificativo documento.
            status_id (Optional[int]): Nuovo ID stato da assegnare.
            dispatch_channel (Optional[str]): Canale di recapito utilizzato (`'email'`, `'whatsapp'`).
            recipient_contact (Optional[str]): Recapito destinatario registrato.

        Returns:
            dict[str, Any]: Risposta con `document_id` e `status_id` effettivo.
        """
        return self._http().patch(
            f"/api/v1/quotes/{int(doc_id)}/status",
            json={
                "status_id": status_id,
                "dispatch_channel": dispatch_channel,
                "recipient_contact": recipient_contact,
            },
        )

    def duplicate_quote(self, doc_id: int, *, target_kind: Optional[str] = None) -> dict[str, Any]:
        """Duplica un documento esistente generando un nuovo progressivo (`duplicate_quote`).

        Args:
            doc_id (int): ID del documento sorgente da clonare.
            target_kind (Optional[str]): Tipologia opzionale del clone (`'Q'` o `'C'`).

        Returns:
            dict[str, Any]: Nuovo documento creato e salvato dal Server.
        """
        body = {"target_kind": target_kind} if target_kind else None
        res = self._http().post(f"/api/v1/quotes/{int(doc_id)}/duplicate", json=body)
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def convert_quote_to_confirmation(self, doc_id: int) -> dict[str, Any]:
        """Converte un preventivo in conferma ufficiale assegnando progressivo `C` (`convert_quote_to_confirmation`).

        Args:
            doc_id (int): ID del preventivo sorgente.

        Returns:
            dict[str, Any]: Nuova conferma salvata sul database Server.
        """
        res = self._http().post(f"/api/v1/quotes/{int(doc_id)}/convert")
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def upload_quote_archive(
        self,
        doc_id: int,
        *,
        filename: str,
        content_bytes: bytes,
        target: str = "primary",
    ) -> dict[str, Any]:
        """Carica un file PDF o DOCX generato nell'archivio del Server (`upload_quote_archive`).

        Args:
            doc_id (int): Identificativo documento associato.
            filename (str): Nome del file da archiviare sul Server.
            content_bytes (bytes): Byte grezzi del documento.
            target (str): Archivio destinazione (`'primary'` o `'secondary'`).

        Returns:
            dict[str, Any]: Conferma salvataggio archivio Server.
        """
        b64 = base64.b64encode(content_bytes).decode("ascii")
        return self._http().post(
            f"/api/v1/quotes/{int(doc_id)}/archive",
            json={"filename": filename, "content_base64": b64, "target": target},
        )

    def download_quote_archive(
        self,
        doc_id: int,
        *,
        filename: str,
        target: str = "primary",
    ) -> bytes:
        """Scarica via HTTP un documento archiviato sul Server (`download_quote_archive`).

        Args:
            doc_id (int): Identificativo documento associato.
            filename (str): Nome sicuro del file archiviato sul Server.
            target (str): Archivio di origine (`'primary'` o `'secondary'`).

        Returns:
            bytes: Contenuto binario scaricato dal Server.
        """
        return self._http().request_bytes(
            "GET",
            f"/api/v1/quotes/{int(doc_id)}/archive/download",
            params={"filename": filename, "target": target},
        )

    def list_guests(self, *, search: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        """Ricerca ospiti in anagrafica sul Server (`list_guests`).

        Args:
            search (Optional[str]): Termine opzionale di ricerca su nome, email o telefono.
            limit (int): Numero massimo di righe restituite.

        Returns:
            list[dict[str, Any]]: Elenco ospiti serializzati.
        """
        params: dict[str, Any] = {"limit": int(limit)}
        if search:
            params["search"] = search
        res = self._http().get("/api/v1/quotes/guests", params=params)
        return list(res.get("guests") or []) if isinstance(res, dict) else []

    def upsert_guest(
        self,
        first_name: str,
        last_name: str,
        *,
        email: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> dict[str, Any]:
        """Crea o aggiorna un nominativo ospite in anagrafica Server (`upsert_guest`).

        Args:
            first_name (str): Nome dell'ospite.
            last_name (str): Cognome dell'ospite.
            email (Optional[str]): Indirizzo email opzionale.
            phone (Optional[str]): Numero di telefono opzionale.

        Returns:
            dict[str, Any]: Dizionario dell'ospite salvato comprensivo di ID.
        """
        res = self._http().post(
            "/api/v1/quotes/guests",
            json={
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "phone": phone,
            },
        )
        return dict(res.get("guest") or {}) if isinstance(res, dict) else {}

    def update_guest(
        self,
        guest_id: int,
        first_name: str,
        last_name: str,
        *,
        email: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna un ospite esistente identificato da `guest_id` (`update_guest`).

        Args:
            guest_id (int): Identificativo DB dell'ospite.
            first_name (str): Nome aggiornato.
            last_name (str): Cognome aggiornato.
            email (Optional[str]): Email aggiornata.
            phone (Optional[str]): Telefono aggiornato.

        Returns:
            dict[str, Any]: Dati ospite aggiornati dal Server.
        """
        res = self._http().put(
            f"/api/v1/quotes/guests/{int(guest_id)}",
            json={
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "phone": phone,
            },
        )
        return dict(res.get("guest") or {}) if isinstance(res, dict) else {}

    def list_option_expirations(self, *, only_expired: bool = False) -> list[dict[str, Any]]:
        """Restituisce il ledger delle opzioni PMS e relative scadenze (`list_option_expirations`).

        Args:
            only_expired (bool): Se `True`, filtra le sole opzioni già scadute.

        Returns:
            list[dict[str, Any]]: Voci presenti sul registro opzioni del Server.
        """
        res = self._http().get("/api/v1/quotes/options", params={"only_expired": bool(only_expired)})
        return list(res.get("options") or []) if isinstance(res, dict) else []

    def update_option_status(
        self,
        doc_hash: str,
        *,
        pms_status: Optional[str] = None,
        dispatch_channel: Optional[str] = None,
        recipient_contact: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna stato PMS o canale notifica nel registro opzioni Server (`update_option_status`).

        Args:
            doc_hash (str): Hash documento dell'opzione.
            pms_status (Optional[str]): Nuovo stato PMS (es. `'Cancellata'`).
            dispatch_channel (Optional[str]): Canale di invio associato.
            recipient_contact (Optional[str]): Recapito destinatario.

        Returns:
            dict[str, Any]: Risultato dell'aggiornamento sul Server.
        """
        return self._http().patch(
            f"/api/v1/quotes/options/{doc_hash}/status",
            json={
                "pms_status": pms_status,
                "dispatch_channel": dispatch_channel,
                "recipient_contact": recipient_contact,
            },
        )

    # ------------------------------------------------------------------
    # Catalogs & Languages
    # ------------------------------------------------------------------

    def get_catalogs_bootstrap(self) -> dict[str, Any]:
        """Scarica in un'unica chiamata tutti i cataloghi, impostazioni e lingue del Server (`get_catalogs_bootstrap`).

        Returns:
            dict[str, Any]: Payload completo per inizializzare la UI del Client allo startup.
        """
        return self._http().get("/api/v1/catalogs/bootstrap")

    def list_languages(self) -> list[dict[str, Any]]:
        """Elenca le lingue supportate configurate sul Server (`list_languages`).

        Returns:
            list[dict[str, Any]]: Lista ordinata di lingue configurate.
        """
        res = self._http().get("/api/v1/catalogs/languages")
        return list(res.get("languages") or []) if isinstance(res, dict) else []

    def upsert_language(
        self,
        code: str,
        name: str,
        *,
        sort_order: int = 0,
        is_default: bool = False,
    ) -> dict[str, Any]:
        """Inserisce o aggiorna una lingua supportata sul Server (`upsert_language`).

        Args:
            code (str): Codice ISO lingua (es. `'IT'`, `'DE'`).
            name (str): Denominazione estesa.
            sort_order (int): Posizione di ordinamento.
            is_default (bool): Flag lingua predefinita di sistema.

        Returns:
            dict[str, Any]: Record lingua salvato sul Server.
        """
        res = self._http().post(
            "/api/v1/catalogs/languages",
            json={
                "code": code,
                "name": name,
                "sort_order": int(sort_order),
                "is_default": bool(is_default),
            },
        )
        return dict(res.get("language") or {}) if isinstance(res, dict) else {}

    def delete_language(self, lang_code: str) -> dict[str, Any]:
        """Elimina una lingua non predefinita dal catalogo Server (`delete_language`).

        Args:
            lang_code (str): Codice lingua da rimuovere.

        Returns:
            dict[str, Any]: Conferma di eliminazione.
        """
        return self._http().delete(f"/api/v1/catalogs/languages/{lang_code}")

    def list_catalog_items(self, entity_type: str) -> list[dict[str, Any]]:
        """Elenca gli elementi di uno specifico catalogo (`list_catalog_items`).

        Args:
            entity_type (str): Chiave entità catalogo (es. `'room_types'`, `'rate_plans'`, `'supplements'`).

        Returns:
            list[dict[str, Any]]: Record serializzati comprensivi di traduzioni.
        """
        res = self._http().get(f"/api/v1/catalogs/{entity_type}")
        return list(res.get("items") or []) if isinstance(res, dict) else []

    def create_catalog_item(self, entity_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Crea un nuovo record nel catalogo specificato (`create_catalog_item`).

        Args:
            entity_type (str): Chiave entità catalogo.
            payload (dict[str, Any]): Attributi e traduzioni del record.

        Returns:
            dict[str, Any]: Record creato dal Server con ID assegnato.
        """
        res = self._http().post(f"/api/v1/catalogs/{entity_type}", json=payload)
        return dict(res.get("item") or {}) if isinstance(res, dict) else {}

    def update_catalog_item(self, entity_type: str, item_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna un record catalogo esistente (`update_catalog_item`).

        Args:
            entity_type (str): Chiave entità catalogo.
            item_id (int): Chiave primaria del record.
            payload (dict[str, Any]): Campi e traduzioni da aggiornare.

        Returns:
            dict[str, Any]: Record aggiornato riletto dal Server.
        """
        res = self._http().put(f"/api/v1/catalogs/{entity_type}/{int(item_id)}", json=payload)
        return dict(res.get("item") or {}) if isinstance(res, dict) else {}

    def delete_catalog_item(self, entity_type: str, item_id: int) -> dict[str, Any]:
        """Elimina una voce catalogo esistente (`delete_catalog_item`).

        Args:
            entity_type (str): Chiave entità catalogo.
            item_id (int): Chiave primaria del record da eliminare.

        Returns:
            dict[str, Any]: Conferma di eliminazione.
        """
        return self._http().delete(f"/api/v1/catalogs/{entity_type}/{int(item_id)}")

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def get_system_settings(self) -> dict[str, Any]:
        """Legge le impostazioni globali di sistema con segreti mascherati (`get_system_settings`).

        Returns:
            dict[str, Any]: Dizionario configurazione generale, PMS, Email e Gateway.
        """
        res = self._http().get("/api/v1/settings/system")
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def update_system_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna campi o traduzioni delle impostazioni globali sul Server (`update_system_settings`).

        Args:
            payload (dict[str, Any]): Patch JSON con campi modificati e/o `translations`.

        Returns:
            dict[str, Any]: Impostazioni salvate con segreti mascherati.
        """
        res = self._http().put("/api/v1/settings/system", json=payload)
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def get_housekeeping_settings(self) -> dict[str, Any]:
        """Legge la configurazione del modulo Situazione Governante dal Server (`get_housekeeping_settings`).

        Returns:
            dict[str, Any]: Dizionario impostazioni export ed invio Governante.
        """
        res = self._http().get("/api/v1/settings/housekeeping")
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def update_housekeeping_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Salva le impostazioni del modulo Situazione Governante sul Server (`update_housekeeping_settings`).

        Args:
            payload (dict[str, Any]): Coppie chiave-valore della configurazione Governante.

        Returns:
            dict[str, Any]: Configurazione aggiornata.
        """
        res = self._http().put("/api/v1/settings/housekeeping", json=payload)
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def get_property_profile(self) -> dict[str, Any]:
        """Legge il profilo identità della struttura alberghiera (`get_property_profile`).

        Returns:
            dict[str, Any]: Dizionario campi `PropertyProfile`.
        """
        res = self._http().get("/api/v1/settings/property-profile")
        return dict(res.get("profile") or {}) if isinstance(res, dict) else {}

    def update_property_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna il file `property_profile.json` sul Server (`update_property_profile`).

        Args:
            payload (dict[str, Any]): Campi del profilo struttura da modificare.

        Returns:
            dict[str, Any]: Profilo aggiornato.
        """
        res = self._http().put("/api/v1/settings/property-profile", json=payload)
        return dict(res.get("profile") or {}) if isinstance(res, dict) else {}

    def get_feature_setting(self, namespace: str, key: str) -> Any:
        """Legge un'impostazione granulare consentita nella tabella `feature_settings` (`get_feature_setting`).

        Args:
            namespace (str): Namespace consentito (es. `'quotes'`, `'ui_prefs'`, `'housekeeping'`).
            key (str): Chiave specifica dell'impostazione.

        Returns:
            Any: Valore deserializzato dal Server oppure `None`.
        """
        res = self._http().get(f"/api/v1/settings/feature/{namespace}/{key}")
        return res.get("value") if isinstance(res, dict) else None

    def set_feature_setting(self, namespace: str, key: str, value: Any) -> dict[str, Any]:
        """Salva un'impostazione granulare consentita sul database Server (`set_feature_setting`).

        Args:
            namespace (str): Namespace consentito.
            key (str): Chiave impostazione.
            value (Any): Valore JSON serializzabile da persistere.

        Returns:
            dict[str, Any]: Conferma di salvataggio.
        """
        return self._http().put(
            f"/api/v1/settings/feature/{namespace}/{key}",
            json={"value": value},
        )

    # ------------------------------------------------------------------
    # Sessions & Document Locks
    # ------------------------------------------------------------------

    def register_session(
        self,
        *,
        machine_name: Optional[str] = None,
        user_name: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Registra una postazione Client attiva presso il Server (`register_session`).

        Args:
            machine_name (Optional[str]): Hostname della postazione.
            user_name (Optional[str]): Nome operatore attivo.
            session_id (Optional[str]): Eventuale `session_id` esistente da rinnovare.

        Returns:
            dict[str, Any]: Dati della sessione registrata con `session_id`.
        """
        return self._http().post(
            "/api/v1/sessions/register",
            json={
                "machine_name": machine_name,
                "user_name": user_name,
                "session_id": session_id,
            },
        )

    def heartbeat_session(self, session_id: str) -> dict[str, Any]:
        """Invia un heartbeat di presenza per mantenere viva la sessione Client (`heartbeat_session`).

        Args:
            session_id (str): Identificativo sessione precedentemente assegnato dal Server.

        Returns:
            dict[str, Any]: Conferma di aggiornamento timestamp heartbeat.
        """
        return self._http().post(f"/api/v1/sessions/{session_id}/heartbeat")

    def unregister_session(self, session_id: str) -> dict[str, Any]:
        """Chiude pulitamente la sessione Client rilasciando i relativi lock (`unregister_session`).

        Args:
            session_id (str): Identificativo sessione Client.

        Returns:
            dict[str, Any]: Conferma di disconnessione.
        """
        return self._http().delete(f"/api/v1/sessions/{session_id}")

    def list_active_sessions(self) -> list[dict[str, Any]]:
        """Elenca tutte le postazioni Client attualmente collegate al Server (`list_active_sessions`).

        Returns:
            list[dict[str, Any]]: Lista sessioni attive.
        """
        res = self._http().get("/api/v1/sessions")
        return list(res.get("sessions") or []) if isinstance(res, dict) else []

    def acquire_document_lock(
        self,
        document_id: int,
        *,
        session_id: str,
        machine_name: str = "",
        user_name: str = "",
    ) -> dict[str, Any]:
        """Acquisisce un lock di modifica esclusivo su un documento o segnala eventuale conflitto 409 (`acquire_document_lock`).

        Args:
            document_id (int): Identificativo documento da bloccare.
            session_id (str): Session ID della postazione richiedente.
            machine_name (str): Nome macchina da mostrare ad altri operatori.
            user_name (str): Nominativo operatore richiedente.

        Returns:
            dict[str, Any]: Esito con flag `acquired` ed eventuale `locked_by` in caso di conflitto.
        """
        try:
            return self._http().post(
                f"/api/v1/locks/{int(document_id)}/acquire",
                json={
                    "session_id": session_id,
                    "machine_name": machine_name,
                    "user_name": user_name,
                },
            )
        except ServiceApiError as exc:
            if exc.status_code == 409:
                return {
                    "ok": False,
                    "acquired": False,
                    "document_id": int(document_id),
                    "error_code": exc.error_code,
                    "locked_by": (exc.details or {}).get("locked_by", ""),
                    "message": str(exc),
                }
            raise

    def release_document_lock(
        self,
        document_id: int,
        *,
        session_id: str,
        machine_name: str = "",
        user_name: str = "",
    ) -> dict[str, Any]:
        """Rilascia il lock di modifica precedentemente acquisito su un documento (`release_document_lock`).

        Args:
            document_id (int): Identificativo documento da sbloccare.
            session_id (str): Session ID titolare del lock.
            machine_name (str): Hostname postazione.
            user_name (str): Nome operatore.

        Returns:
            dict[str, Any]: Conferma di rilascio.
        """
        return self._http().post(
            f"/api/v1/locks/{int(document_id)}/release",
            json={
                "session_id": session_id,
                "machine_name": machine_name,
                "user_name": user_name,
            },
        )

    def list_document_locks(self) -> list[dict[str, Any]]:
        """Elenca tutti i lock documento attualmente attivi sul Server (`list_document_locks`).

        Returns:
            list[dict[str, Any]]: Voci della tabella `editing_locks`.
        """
        res = self._http().get("/api/v1/locks")
        return list(res.get("locks") or []) if isinstance(res, dict) else []

    # ------------------------------------------------------------------
    # Scheduler
    # ------------------------------------------------------------------

    def list_scheduler_tasks(self) -> dict[str, Any]:
        """Elenca i task automatici configurati sullo scheduler del Server (`list_scheduler_tasks`).

        Returns:
            dict[str, Any]: Stato motore scheduler ed elenco `tasks`.
        """
        return self._http().get("/api/v1/scheduler/tasks")

    def update_scheduler_task(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna pianificazione e opzioni di un task automatico (`update_scheduler_task`).

        Args:
            task_id (str): Identificativo univoco del task schedulato.
            payload (dict[str, Any]): Parametri aggiornati (`enabled`, `time_of_day`, `options`, ecc.).

        Returns:
            dict[str, Any]: Definizione task salvata sul Server.
        """
        return self._http().put(f"/api/v1/scheduler/tasks/{task_id}", json=payload)

    def reset_scheduler_task(self, task_id: str) -> dict[str, Any]:
        """Ripristina ai valori predefiniti un task schedulato sul Server (`reset_scheduler_task`).

        Args:
            task_id (str): Identificativo univoco del task schedulato.

        Returns:
            dict[str, Any]: Specifica ripristinata.
        """
        return self._http().post(f"/api/v1/scheduler/tasks/{task_id}/reset")

    def run_scheduler_task_now(self, task_id: str) -> dict[str, Any]:
        """Esegue immediatamente un task pianificato sul Server (`run_scheduler_task_now`).

        Args:
            task_id (str): Identificativo univoco del task da eseguire subito.

        Returns:
            dict[str, Any]: Risultato dell'esecuzione immediata.
        """
        return self._http().post(f"/api/v1/scheduler/tasks/{task_id}/run-now")

    def get_scheduler_system_defaults(self) -> dict[str, Any]:
        """Legge i canali e destinatari di notifica globali dei job schedulati (`get_scheduler_system_defaults`).

        Returns:
            dict[str, Any]: Configurazione `channel`, `email_recipients`, `whatsapp_recipients`.
        """
        return self._http().get("/api/v1/scheduler/system-defaults")

    def put_scheduler_system_defaults(
        self,
        *,
        channel: str = "none",
        email_recipients: str = "",
        whatsapp_recipients: str = "",
    ) -> dict[str, Any]:
        """Salva i canali di notifica globali dello scheduler sul Server (`put_scheduler_system_defaults`).

        Args:
            channel (str): Canale notifiche (`'none'`, `'email'`, `'whatsapp'`, `'both'`).
            email_recipients (str): Elenco destinatari email separati da virgola.
            whatsapp_recipients (str): Elenco destinatari WhatsApp separati da virgola.

        Returns:
            dict[str, Any]: Valori salvati dal Server.
        """
        return self._http().put(
            "/api/v1/scheduler/system-defaults",
            json={
                "channel": channel,
                "email_recipients": email_recipients,
                "whatsapp_recipients": whatsapp_recipients,
            },
        )

    # ------------------------------------------------------------------
    # Night Audit / Controllo Addebiti Bar & Ristorante
    # ------------------------------------------------------------------

    def get_night_audit_config(self) -> dict[str, Any]:
        """Recupera la configurazione del Controllo Addebiti Bar & Ristorante (`get_night_audit_config`).

        Returns:
            dict[str, Any]: Mappature reparti, regole keyword e template Email/WhatsApp.
        """
        return self._http().get("/api/v1/night-audit/config")

    def save_night_audit_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Salva la configurazione del Controllo Addebiti Bar & Ristorante (`save_night_audit_config`).

        Args:
            payload (dict[str, Any]): Campi configurazione da persistere sul Server.

        Returns:
            dict[str, Any]: Configurazione aggiornata.
        """
        return self._http().put("/api/v1/night-audit/config", json=payload)

    def auto_detect_night_audit_departments(self) -> dict[str, Any]:
        """Richiede al Server il rilevamento automatico dei 4 reparti target dal Catalogo POS (`auto_detect_night_audit_departments`).

        Returns:
            dict[str, Any]: Mappature suggerite `department_category_ids` e `department_category_names`.
        """
        return self._http().post("/api/v1/night-audit/config/auto-detect")

    def preview_night_audit_classification(
        self,
        *,
        description: str,
        charge_category_id: str = "",
        charge_category_name: str = "",
        config_override: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Testa in tempo reale la classificazione di una descrizione sul Server (`preview_night_audit_classification`).

        Args:
            description (str): Descrizione addebito da verificare.
            charge_category_id (str): ID categoria PMS simulata.
            charge_category_name (str): Nome categoria PMS simulata.
            config_override (Optional[dict[str, Any]]): Eventuale configurazione bozza non ancora salvata.

        Returns:
            dict[str, Any]: Esito classificazione e messaggio avviso.
        """
        body: dict[str, Any] = {
            "description": description,
            "charge_category_id": charge_category_id,
            "charge_category_name": charge_category_name,
        }
        if config_override is not None:
            body["config_override"] = config_override
        return self._http().post("/api/v1/night-audit/classify-preview", json=body)

    def sync_night_audit_session(
        self,
        audit_date: date | str,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Esegue sync read-only da TeamSystem PMS e riconcilia la sessione Night Audit su Firebird (`sync_night_audit_session`).

        Supporta opzionalmente `progress_cb(step, total, message)` effettuando polling su
        `/api/v1/pms/operations/{operation_id}/progress` in parallelo alla chiamata di sincronizzazione.

        Args:
            audit_date (date | str): Data della giornata da controllare (`YYYY-MM-DD`).
            headless (Optional[bool]): Se `True`, eventuale rinnovo sessione PMS in modalità headless.
            unattended (bool): Flag modalità non presidiata.
            progress_cb (Optional[Any]): Callback opzionale `(step, total, message)` per barra avanzamento UI.

        Returns:
            dict[str, Any]: Sessione sincronizzata completa di righe, anomalie, totali e testo Post-it.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        op_id: Optional[str] = None
        stop_evt = None
        poll_thread = None
        if progress_cb is not None:
            import threading
            import uuid

            op_id = f"na-{uuid.uuid4().hex[:12]}"
            stop_evt = threading.Event()
            seen_idx = [0]

            def _poll_loop() -> None:
                """Esegue il polling periodico dell'avanzamento operazione PMS sul Server (`_poll_loop`)."""
                while not stop_evt.is_set():
                    try:
                        pr = self._http().get(
                            f"/api/v1/pms/operations/{op_id}/progress",
                            params={"since": seen_idx[0]},
                            timeout=3.0,
                        )
                        events = pr.get("events") or []
                        for ev in events:
                            try:
                                progress_cb(
                                    int(ev.get("step") or 0),
                                    int(ev.get("total") or 5),
                                    str(ev.get("message") or ""),
                                )
                            except Exception:
                                pass
                        seen_idx[0] = int(pr.get("next_index") or seen_idx[0])
                        if pr.get("done"):
                            break
                    except Exception:
                        pass
                    stop_evt.wait(0.25)

            poll_thread = threading.Thread(target=_poll_loop, daemon=True)
            poll_thread.start()

        try:
            res = self._http().post(
                f"/api/v1/night-audit/sessions/{iso}/sync",
                json={
                    "headless": headless,
                    "unattended": unattended,
                    "operation_id": op_id,
                },
                timeout=120.0,
            )
            return res.get("session") or res
        finally:
            if stop_evt is not None:
                stop_evt.set()
            if poll_thread is not None:
                poll_thread.join(timeout=1.0)

    def get_night_audit_session(self, audit_date: date | str) -> Optional[dict[str, Any]]:
        """Carica una sessione Night Audit già salvata sul Server senza interrogare il PMS (`get_night_audit_session`).

        Args:
            audit_date (date | str): Data richiesta (`YYYY-MM-DD`).

        Returns:
            Optional[dict[str, Any]]: Sessione completa oppure `None` se non ancora presente in DB.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        res = self._http().get(f"/api/v1/night-audit/sessions/{iso}")
        if not res.get("found"):
            return None
        return res.get("session")

    def list_night_audit_sessions(
        self,
        *,
        start_date: Optional[date | str] = None,
        end_date: Optional[date | str] = None,
        status: Optional[str] = None,
        only_with_anomalies: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Elenca le sessioni storiche di controllo addebiti (`list_night_audit_sessions`).

        Args:
            start_date (Optional[date | str]): Data iniziale inclusa.
            end_date (Optional[date | str]): Data finale inclusa.
            status (Optional[str]): Filtro stato (`OPEN` o `CLOSED`).
            only_with_anomalies (bool): Se `True`, filtra solo giornate con anomalie o differenze.
            limit (int): Numero massimo record.

        Returns:
            list[dict[str, Any]]: Lista riepilogativa delle sessioni storiche.
        """
        params: dict[str, Any] = {"limit": limit}
        if start_date:
            params["start_date"] = start_date.isoformat() if isinstance(start_date, date) else str(start_date)[:10]
        if end_date:
            params["end_date"] = end_date.isoformat() if isinstance(end_date, date) else str(end_date)[:10]
        if status:
            params["status"] = status
        if only_with_anomalies:
            params["only_with_anomalies"] = True
        res = self._http().get("/api/v1/night-audit/sessions", params=params)
        return list(res.get("sessions") or [])

    def update_night_audit_item(
        self,
        audit_date: date | str,
        item_id: int,
        *,
        checked: Optional[bool] = None,
        operator_note: Optional[str] = None,
    ) -> dict[str, Any]:
        """Salva stato spunta e/o nota operatore per una singola riga addebito (`update_night_audit_item`).

        Args:
            audit_date (date | str): Data della sessione.
            item_id (int): ID locale della riga.
            checked (Optional[bool]): Nuovo stato spunta.
            operator_note (Optional[str]): Nota operatore.

        Returns:
            dict[str, Any]: Sessione aggiornata con totali ricalcolati.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        body: dict[str, Any] = {}
        if checked is not None:
            body["checked"] = bool(checked)
        if operator_note is not None:
            body["operator_note"] = str(operator_note)
        res = self._http().patch(f"/api/v1/night-audit/sessions/{iso}/items/{int(item_id)}", json=body)
        return res.get("session") or res

    def batch_update_night_audit_items(
        self,
        audit_date: date | str,
        updates: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Aggiorna in blocco spunte/note su più righe della stessa giornata (`batch_update_night_audit_items`).

        Args:
            audit_date (date | str): Data della sessione.
            updates (list[dict[str, Any]]): Elenco dizionari `{item_id, checked?, operator_note?}`.

        Returns:
            dict[str, Any]: Sessione aggiornata con totali ricalcolati.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        res = self._http().patch(f"/api/v1/night-audit/sessions/{iso}/items", json={"updates": updates})
        return res.get("session") or res

    def add_night_audit_unmatched_ticket(
        self,
        audit_date: date | str,
        *,
        room_number: str,
        dept_key: str,
        amount_cents: int,
        description: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        """Registra un biglietto cartaceo firmato non trovato sul PMS (`add_night_audit_unmatched_ticket`).

        Args:
            audit_date (date | str): Data della sessione.
            room_number (str): Numero camera del biglietto.
            dept_key (str): Reparto (`bar`, `restaurant`, `pool_bar`, `extra_breakfast`).
            amount_cents (int): Importo in centesimi interi.
            description (str): Descrizione breve.
            note (str): Nota per il turno del mattino.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        res = self._http().post(
            f"/api/v1/night-audit/sessions/{iso}/unmatched",
            json={
                "room_number": room_number,
                "dept_key": dept_key,
                "amount_cents": int(amount_cents),
                "description": description,
                "note": note,
            },
        )
        return res.get("session") or res

    def delete_night_audit_unmatched_ticket(
        self,
        audit_date: date | str,
        ticket_id: int,
    ) -> dict[str, Any]:
        """Rimuove un biglietto cartaceo anomalo registrato nella sessione (`delete_night_audit_unmatched_ticket`).

        Args:
            audit_date (date | str): Data della sessione.
            ticket_id (int): ID del biglietto anomalo.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        res = self._http().delete(f"/api/v1/night-audit/sessions/{iso}/unmatched/{int(ticket_id)}")
        return res.get("session") or res

    def update_night_audit_session_status(
        self,
        audit_date: date | str,
        *,
        status: Optional[str] = None,
        notes: Optional[str] = None,
        selected_departments: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Aggiorna stato (`OPEN`/`CLOSED`), note turno e/o multiselezione reparti della giornata (`update_night_audit_session_status`).

        Args:
            audit_date (date | str): Data della sessione.
            status (Optional[str]): Nuovo stato (`'OPEN'` o `'CLOSED'`).
            notes (Optional[str]): Note generali di turno/consegne.
            selected_departments (Optional[list[str]]): Reparti selezionati nella sessione.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        body: dict[str, Any] = {}
        if status is not None:
            body["status"] = status
        if notes is not None:
            body["notes"] = notes
        if selected_departments is not None:
            body["selected_departments"] = list(selected_departments)
        res = self._http().patch(f"/api/v1/night-audit/sessions/{iso}/status", json=body)
        return res.get("session") or res

    def get_night_audit_summary(
        self,
        start_date: date | str,
        end_date: date | str,
        *,
        departments: Optional[list[str]] = None,
        include_other_departments: bool = False,
    ) -> dict[str, Any]:
        """Recupera il Riepilogo Periodo integrale filtrato per reparti dal Server (`get_night_audit_summary`).

        Args:
            start_date (date | str): Data iniziale inclusa.
            end_date (date | str): Data finale inclusa.
            departments (Optional[list[str]]): Elenco reparti da includere (vuoto = tutti e 4).
            include_other_departments (bool): Se `True`, include altri reparti extra.

        Returns:
            dict[str, Any]: Payload completo riepilogo periodo (`totals`, `daily_rows`, `items`, `unmatched_tickets`, `missing_dates`).
        """
        s_iso = start_date.isoformat() if isinstance(start_date, date) else str(start_date).strip()[:10]
        e_iso = end_date.isoformat() if isinstance(end_date, date) else str(end_date).strip()[:10]
        params: dict[str, Any] = {
            "start_date": s_iso,
            "end_date": e_iso,
        }
        if departments:
            params["departments"] = ",".join(str(d).strip().lower() for d in departments if str(d).strip())
        if include_other_departments:
            params["include_other_departments"] = True
        res = self._http().get("/api/v1/night-audit/summary", params=params)
        return res.get("summary") or res

    def sync_night_audit_summary_missing(
        self,
        start_date: date | str,
        end_date: date | str,
        *,
        departments: Optional[list[str]] = None,
        refresh_open_days: bool = False,
        include_other_departments: bool = False,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Sincronizza dal PMS i giorni mancanti (e opzionalmente aperti) nel periodo preservando spunte/note (`sync_night_audit_summary_missing`).

        Args:
            start_date (date | str): Data iniziale inclusa.
            end_date (date | str): Data finale inclusa.
            departments (Optional[list[str]]): Filtro reparti per il riepilogo restituito.
            refresh_open_days (bool): Se `True`, aggiorna dal PMS anche le giornate ancora `OPEN`.
            include_other_departments (bool): Se `True`, include altri reparti extra.
            headless (Optional[bool]): Modalità headless per eventuale rinnovo sessione PMS.
            unattended (bool): Flag modalità non presidiata.
            progress_cb (Optional[Any]): Callback opzionale `(step, total, message)`.

        Returns:
            dict[str, Any]: Dizionario con `summary`, `synced_dates` e `warnings`.
        """
        s_iso = start_date.isoformat() if isinstance(start_date, date) else str(start_date).strip()[:10]
        e_iso = end_date.isoformat() if isinstance(end_date, date) else str(end_date).strip()[:10]
        op_id: Optional[str] = None
        stop_evt = None
        poll_thread = None
        if progress_cb is not None:
            import threading
            import uuid

            op_id = f"nar-{uuid.uuid4().hex[:12]}"
            stop_evt = threading.Event()
            seen_idx = [0]

            def _poll_range_loop() -> None:
                """Esegue il polling periodico dell'avanzamento sync PMS multi-giorno (`_poll_range_loop`)."""
                while not stop_evt.is_set():
                    try:
                        pr = self._http().get(
                            f"/api/v1/pms/operations/{op_id}/progress",
                            params={"since": seen_idx[0]},
                            timeout=3.0,
                        )
                        for ev in pr.get("events") or []:
                            try:
                                progress_cb(
                                    int(ev.get("step") or 0),
                                    int(ev.get("total") or 5),
                                    str(ev.get("message") or ""),
                                )
                            except Exception:
                                pass
                        seen_idx[0] = int(pr.get("next_index") or seen_idx[0])
                        if pr.get("done"):
                            break
                    except Exception:
                        pass
                    stop_evt.wait(0.25)

            poll_thread = threading.Thread(target=_poll_range_loop, daemon=True)
            poll_thread.start()

        try:
            return self._http().post(
                "/api/v1/night-audit/summary/sync-missing",
                json={
                    "start_date": s_iso,
                    "end_date": e_iso,
                    "departments": list(departments) if departments else None,
                    "refresh_open_days": bool(refresh_open_days),
                    "include_other_departments": bool(include_other_departments),
                    "headless": headless,
                    "unattended": unattended,
                    "operation_id": op_id,
                },
                timeout=180.0,
            )
        finally:
            if stop_evt is not None:
                stop_evt.set()
            if poll_thread is not None:
                poll_thread.join(timeout=1.0)

    # ------------------------------------------------------------------
    # Credits Audit / Controllo Accrediti & Incassi
    # ------------------------------------------------------------------

    def get_credits_audit_config(self) -> dict[str, Any]:
        """Recupera la configurazione del Controllo Accrediti & Incassi (`get_credits_audit_config`).

        Returns:
            dict[str, Any]: Mappature gruppi pagamento e template Email/WhatsApp.
        """
        return self._http().get("/api/v1/credits-audit/config")

    def save_credits_audit_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Salva la configurazione del Controllo Accrediti & Incassi (`save_credits_audit_config`).

        Args:
            payload (dict[str, Any]): Campi configurazione da salvare.

        Returns:
            dict[str, Any]: Configurazione aggiornata.
        """
        return self._http().put("/api/v1/credits-audit/config", json=payload)

    def auto_detect_credits_audit_config(self) -> dict[str, Any]:
        """Richiede al Server il rilevamento automatico dei `PaymentActives` dal PMS (`auto_detect_credits_audit_config`).

        Returns:
            dict[str, Any]: Configurazione aggiornata con gli ID/nomi rilevati.
        """
        return self._http().post("/api/v1/credits-audit/config/auto-detect")

    def sync_credits_audit_session(
        self,
        audit_date: date | str,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Esegue sync read-only da TeamSystem PMS per il Controllo Accrediti (`sync_credits_audit_session`).

        Args:
            audit_date (date | str): Data da sincronizzare (`YYYY-MM-DD`).
            headless (Optional[bool]): Modalità headless per eventuale rinnovo sessione PMS.
            unattended (bool): Flag esecuzione non presidiata.
            progress_cb (Optional[Any]): Callback `(step, total, message)` per barra avanzamento UI.

        Returns:
            dict[str, Any]: Sessione sincronizzata completa.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        op_id: Optional[str] = None
        stop_evt = None
        poll_thread = None
        if progress_cb is not None:
            import threading
            import uuid

            op_id = f"ca-{uuid.uuid4().hex[:12]}"
            stop_evt = threading.Event()
            seen_idx = [0]

            def _poll_ca_loop() -> None:
                while not stop_evt.is_set():
                    try:
                        pr = self._http().get(
                            f"/api/v1/pms/operations/{op_id}/progress",
                            params={"since": seen_idx[0]},
                            timeout=3.0,
                        )
                        for ev in pr.get("events") or []:
                            try:
                                progress_cb(
                                    int(ev.get("step") or 0),
                                    int(ev.get("total") or 5),
                                    str(ev.get("message") or ""),
                                )
                            except Exception:
                                pass
                        seen_idx[0] = int(pr.get("next_index") or seen_idx[0])
                        if pr.get("done"):
                            break
                    except Exception:
                        pass
                    stop_evt.wait(0.25)

            poll_thread = threading.Thread(target=_poll_ca_loop, daemon=True)
            poll_thread.start()

        try:
            return self._http().post(
                f"/api/v1/credits-audit/sessions/{iso}/sync",
                json={
                    "headless": headless,
                    "unattended": unattended,
                    "operation_id": op_id,
                },
                timeout=120.0,
            )
        finally:
            if stop_evt is not None:
                stop_evt.set()
            if poll_thread is not None:
                poll_thread.join(timeout=1.0)

    def _post_credits_audit_teya(
        self,
        endpoint: str,
        *,
        headless: bool = True,
        unattended: bool = True,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Esegue una verifica Teya (intera giornata o singola riga) con polling di progresso (`_post_credits_audit_teya`).

        Args:
            endpoint (str): Percorso REST relativo dell'endpoint `verify-teya`.
            headless (bool): Se `True`, non apre browser visibili lato Server.
            unattended (bool): Se `True`, solleva `ServiceApiError(409)` su `TEYA_INTERACTIVE_LOGIN_REQUIRED`.
            progress_cb (Optional[Any]): Callback `(step, total, message)`.

        Returns:
            dict[str, Any]: Sessione aggiornata serializzata.
        """
        op_id: Optional[str] = None
        stop_evt = None
        poll_thread = None
        if progress_cb is not None:
            import threading
            import uuid

            op_id = f"cat-{uuid.uuid4().hex[:12]}"
            stop_evt = threading.Event()
            seen_idx = [0]

            def _poll_teya_loop() -> None:
                while not stop_evt.is_set():
                    try:
                        pr = self._http().get(
                            f"/api/v1/payments/operations/{op_id}/progress",
                            params={"since": seen_idx[0]},
                            timeout=3.0,
                        )
                        for ev in pr.get("events") or []:
                            try:
                                progress_cb(
                                    int(ev.get("step") or 0),
                                    int(ev.get("total") or 3),
                                    str(ev.get("message") or ""),
                                )
                            except Exception:
                                pass
                        seen_idx[0] = int(pr.get("next_index") or seen_idx[0])
                        if pr.get("done"):
                            break
                    except Exception:
                        pass
                    stop_evt.wait(0.25)

            poll_thread = threading.Thread(target=_poll_teya_loop, daemon=True)
            poll_thread.start()

        try:
            return self._http().post(
                endpoint,
                json={
                    "headless": bool(headless),
                    "unattended": bool(unattended),
                    "operation_id": op_id,
                },
                timeout=90.0,
            )
        finally:
            if stop_evt is not None:
                stop_evt.set()
            if poll_thread is not None:
                poll_thread.join(timeout=1.0)

    def verify_credits_audit_teya(
        self,
        audit_date: date | str,
        *,
        headless: bool = True,
        unattended: bool = True,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Avvia la verifica on-demand su Teya per la giornata indicata (`verify_credits_audit_teya`).

        Args:
            audit_date (date | str): Data della sessione da confrontare.
            headless (bool): Se `True`, non apre browser visibili lato Server.
            unattended (bool): Se `True`, solleva `ServiceApiError(409)` su `TEYA_INTERACTIVE_LOGIN_REQUIRED`.
            progress_cb (Optional[Any]): Callback `(step, total, message)`.

        Returns:
            dict[str, Any]: Sessione aggiornata con badge informativi Teya ed elenco separato non abbinate.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        return self._post_credits_audit_teya(
            f"/api/v1/credits-audit/sessions/{iso}/verify-teya",
            headless=headless,
            unattended=unattended,
            progress_cb=progress_cb,
        )

    def verify_credits_audit_item_teya(
        self,
        audit_date: date | str,
        item_id: int,
        *,
        headless: bool = True,
        unattended: bool = True,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Verifica su Teya un singolo accredito non ancora spuntato (`verify_credits_audit_item_teya`).

        Args:
            audit_date (date | str): Data della sessione.
            item_id (int): Identificativo della riga accredito da verificare.
            headless (bool): Se `True`, non apre browser visibili lato Server.
            unattended (bool): Se `True`, solleva `ServiceApiError(409)` su `TEYA_INTERACTIVE_LOGIN_REQUIRED`.
            progress_cb (Optional[Any]): Callback `(step, total, message)`.

        Returns:
            dict[str, Any]: Sessione aggiornata (con riga auto-spuntata se trovata su Teya).
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        return self._post_credits_audit_teya(
            f"/api/v1/credits-audit/sessions/{iso}/items/{int(item_id)}/verify-teya",
            headless=headless,
            unattended=unattended,
            progress_cb=progress_cb,
        )

    def get_credits_audit_session(self, audit_date: date | str) -> Optional[dict[str, Any]]:
        """Carica una sessione Controllo Accrediti già salvata sul Server (`get_credits_audit_session`).

        Args:
            audit_date (date | str): Data richiesta (`YYYY-MM-DD`).

        Returns:
            Optional[dict[str, Any]]: Sessione completa oppure `None` se non ancora sincronizzata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        try:
            return self._http().get(f"/api/v1/credits-audit/sessions/{iso}")
        except ServiceApiError as exc:
            if exc.status_code == 404:
                return None
            raise

    def list_credits_audit_sessions(
        self,
        *,
        start_date: Optional[date | str] = None,
        end_date: Optional[date | str] = None,
        status: Optional[str] = None,
        only_with_anomalies: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Elenca le sessioni storiche di controllo accrediti (`list_credits_audit_sessions`).

        Args:
            start_date (Optional[date | str]): Data iniziale inclusa.
            end_date (Optional[date | str]): Data finale inclusa.
            status (Optional[str]): Filtro stato (`OPEN` o `CLOSED`).
            only_with_anomalies (bool): Se `True`, filtra solo giornate con anomalie.
            limit (int): Numero massimo record.

        Returns:
            list[dict[str, Any]]: Lista riepilogativa delle sessioni storiche.
        """
        params: dict[str, Any] = {"limit": limit}
        if start_date:
            params["start_date"] = start_date.isoformat() if isinstance(start_date, date) else str(start_date)[:10]
        if end_date:
            params["end_date"] = end_date.isoformat() if isinstance(end_date, date) else str(end_date)[:10]
        if status:
            params["status"] = status
        if only_with_anomalies:
            params["only_with_anomalies"] = True
        res = self._http().get("/api/v1/credits-audit/sessions", params=params)
        return list(res.get("sessions") or [])

    def update_credits_audit_item(
        self,
        audit_date: date | str,
        item_id: int,
        *,
        checked: Optional[bool] = None,
        verification_source: Optional[str] = None,
        operator_note: Optional[str] = None,
    ) -> dict[str, Any]:
        """Salva stato spunta, fonte di verifica e/o nota operatore per una singola riga accredito (`update_credits_audit_item`).

        Args:
            audit_date (date | str): Data sessione.
            item_id (int): ID riga.
            checked (Optional[bool]): Nuovo stato spunta.
            verification_source (Optional[str]): Fonte/gateway di verifica (es. `'WorldLine'`, `'SumUp'`, `'Teya'`).
            operator_note (Optional[str]): Nota operatore.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        body: dict[str, Any] = {}
        if checked is not None:
            body["checked"] = bool(checked)
        if verification_source is not None:
            body["verification_source"] = str(verification_source)
        if operator_note is not None:
            body["operator_note"] = str(operator_note)
        return self._http().patch(f"/api/v1/credits-audit/sessions/{iso}/items/{int(item_id)}", json=body)

    def batch_update_credits_audit_items(
        self,
        audit_date: date | str,
        updates: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Aggiorna in blocco spunte/note su più righe della stessa giornata (`batch_update_credits_audit_items`).

        Args:
            audit_date (date | str): Data sessione.
            updates (list[dict[str, Any]]): Elenco `{item_id, checked?, operator_note?}`.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        return self._http().patch(f"/api/v1/credits-audit/sessions/{iso}/items", json={"updates": updates})

    def add_credits_audit_unmatched_entry(
        self,
        audit_date: date | str,
        *,
        room_number: str,
        group_key: str,
        payment_method_label: str = "",
        amount_cents: int,
        description: str = "",
        note: str = "",
    ) -> dict[str, Any]:
        """Registra manualmente uno scontrino/transazione non trovata sul PMS (`add_credits_audit_unmatched_entry`).

        Args:
            audit_date (date | str): Data sessione.
            room_number (str): Numero camera o riferimento.
            group_key (str): Gruppo (`cards_pos`, `bank_transfer`, `cash`, `other`).
            payment_method_label (str): Metodo/circuito.
            amount_cents (int): Importo in centesimi interi.
            description (str): Descrizione breve.
            note (str): Nota per il turno successivo.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        return self._http().post(
            f"/api/v1/credits-audit/sessions/{iso}/unmatched",
            json={
                "room_number": room_number,
                "group_key": group_key,
                "payment_method_label": payment_method_label,
                "amount_cents": int(amount_cents),
                "description": description,
                "note": note,
            },
        )

    def delete_credits_audit_unmatched_entry(
        self,
        audit_date: date | str,
        entry_id: int,
    ) -> dict[str, Any]:
        """Rimuove un'anomalia manuale registrata nella sessione (`delete_credits_audit_unmatched_entry`).

        Args:
            audit_date (date | str): Data sessione.
            entry_id (int): ID anomalia.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        return self._http().delete(f"/api/v1/credits-audit/sessions/{iso}/unmatched/{int(entry_id)}")

    def update_credits_audit_session_status(
        self,
        audit_date: date | str,
        *,
        status: Optional[str] = None,
        notes: Optional[str] = None,
        selected_groups: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Aggiorna stato (`OPEN`/`CLOSED`), note turno e/o multiselezione gruppi (`update_credits_audit_session_status`).

        Args:
            audit_date (date | str): Data sessione.
            status (Optional[str]): Nuovo stato (`OPEN` o `CLOSED`).
            notes (Optional[str]): Note di turno.
            selected_groups (Optional[list[str]]): Gruppi selezionati.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        iso = audit_date.isoformat() if isinstance(audit_date, date) else str(audit_date).strip()[:10]
        body: dict[str, Any] = {}
        if status is not None:
            body["status"] = status
        if notes is not None:
            body["notes"] = notes
        if selected_groups is not None:
            body["selected_groups"] = list(selected_groups)
        return self._http().patch(f"/api/v1/credits-audit/sessions/{iso}/status", json=body)

    def get_credits_audit_summary(
        self,
        start_date: date | str,
        end_date: date | str,
        *,
        groups: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        """Recupera il Riepilogo Periodo aggregato filtrato per gruppi (`get_credits_audit_summary`).

        Args:
            start_date (date | str): Data iniziale inclusa.
            end_date (date | str): Data finale inclusa.
            groups (Optional[list[str]]): Gruppi da includere (default `cards_pos,other`).

        Returns:
            dict[str, Any]: Riepilogo periodo completo.
        """
        s_iso = start_date.isoformat() if isinstance(start_date, date) else str(start_date).strip()[:10]
        e_iso = end_date.isoformat() if isinstance(end_date, date) else str(end_date).strip()[:10]
        params: dict[str, Any] = {"start_date": s_iso, "end_date": e_iso}
        if groups:
            params["groups"] = ",".join(str(g).strip().lower() for g in groups if str(g).strip())
        return self._http().get("/api/v1/credits-audit/summary", params=params)

    def sync_credits_audit_summary_missing(
        self,
        start_date: date | str,
        end_date: date | str,
        *,
        groups: Optional[list[str]] = None,
        include_open_sessions: bool = True,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[Any] = None,
    ) -> dict[str, Any]:
        """Sincronizza dal PMS i giorni mancanti/aperti nel periodo preservando spunte/note (`sync_credits_audit_summary_missing`).

        Args:
            start_date (date | str): Data iniziale inclusa.
            end_date (date | str): Data finale inclusa.
            groups (Optional[list[str]]): Filtro gruppi per il riepilogo restituito.
            include_open_sessions (bool): Se `True`, aggiorna anche le giornate ancora `OPEN`.
            headless (Optional[bool]): Modalità headless.
            unattended (bool): Flag non presidiato.
            progress_cb (Optional[Any]): Callback `(step, total, message)`.

        Returns:
            dict[str, Any]: Riepilogo aggiornato con `synced_dates` e `warnings`.
        """
        s_iso = start_date.isoformat() if isinstance(start_date, date) else str(start_date).strip()[:10]
        e_iso = end_date.isoformat() if isinstance(end_date, date) else str(end_date).strip()[:10]
        op_id: Optional[str] = None
        stop_evt = None
        poll_thread = None
        if progress_cb is not None:
            import threading
            import uuid

            op_id = f"car-{uuid.uuid4().hex[:12]}"
            stop_evt = threading.Event()
            seen_idx = [0]

            def _poll_ca_range_loop() -> None:
                while not stop_evt.is_set():
                    try:
                        pr = self._http().get(
                            f"/api/v1/pms/operations/{op_id}/progress",
                            params={"since": seen_idx[0]},
                            timeout=3.0,
                        )
                        for ev in pr.get("events") or []:
                            try:
                                progress_cb(
                                    int(ev.get("step") or 0),
                                    int(ev.get("total") or 5),
                                    str(ev.get("message") or ""),
                                )
                            except Exception:
                                pass
                        seen_idx[0] = int(pr.get("next_index") or seen_idx[0])
                        if pr.get("done"):
                            break
                    except Exception:
                        pass
                    stop_evt.wait(0.25)

            poll_thread = threading.Thread(target=_poll_ca_range_loop, daemon=True)
            poll_thread.start()

        try:
            return self._http().post(
                "/api/v1/credits-audit/summary/sync-missing",
                json={
                    "start_date": s_iso,
                    "end_date": e_iso,
                    "groups": list(groups) if groups else None,
                    "include_open_sessions": bool(include_open_sessions),
                    "headless": headless,
                    "unattended": unattended,
                    "operation_id": op_id,
                },
                timeout=180.0,
            )
        finally:
            if stop_evt is not None:
                stop_evt.set()
            if poll_thread is not None:
                poll_thread.join(timeout=1.0)

    def run_credits_audit_summary(
        self,
        *,
        date_range_preset: str = "yesterday",
        last_n_days: int = 7,
        start_date: Optional[date | str] = None,
        end_date: Optional[date | str] = None,
        groups: Optional[list[str]] = None,
        sync_from_pms: bool = True,
        delivery_channel: Optional[str] = None,
        recipients: Optional[str] = None,
        whatsapp_recipients: Optional[str] = None,
        only_if_changed: bool = False,
        dry_run: bool = False,
        trigger_source: str = "manual_ui",
    ) -> dict[str, Any]:
        """Invoca il job schedulato `POST /api/v1/jobs/credits-audit/send-summary` (`run_credits_audit_summary`).

        Returns:
            dict[str, Any]: Esito esecuzione job.
        """
        s_iso = start_date.isoformat() if isinstance(start_date, date) else start_date
        e_iso = end_date.isoformat() if isinstance(end_date, date) else end_date
        return self._http().post(
            "/api/v1/jobs/credits-audit/send-summary",
            json={
                "date_range_preset": date_range_preset,
                "last_n_days": last_n_days,
                "start_date": s_iso,
                "end_date": e_iso,
                "groups": list(groups) if groups else None,
                "sync_from_pms": bool(sync_from_pms),
                "delivery_channel": delivery_channel,
                "recipients": recipients,
                "whatsapp_recipients": whatsapp_recipients,
                "only_if_changed": bool(only_if_changed),
                "dry_run": bool(dry_run),
                "trigger_source": trigger_source,
            },
            timeout=180.0,
        )
