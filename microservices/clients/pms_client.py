"""Modulo `microservices/clients/pms_client.py` dedicato a PMS TeamSystem client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import ServiceClientError
from services.contracts.pms import (
    BasePmsClient,
    PmsBillChargeItem,
    PmsBillChargeOutcome,
    PmsBillChargesBatchResult,
    PmsCapabilities,
    PmsInsertionResult,
    PmsOptionExpirationBatchResult,
    PmsOptionExpirationItemResult,
    PmsPosCatalog,
    PmsPosDepartment,
    PmsPosProduct,
    PmsProgressCallback,
    PmsReservationRequest,
    RawBookingSearchQuery,
    RawCruscottoGuest,
    RawCruscottoOccupancyResult,
    RawCruscottoResource,
    RawHousekeepingSnapshot,
    RawPmsDailyCharge,
    RawPmsDailyChargesRangeSnapshot,
    RawPmsDailyChargesSnapshot,
    RawScrapedAvailabilityResult,
    RawScrapedRoomOffer,
    normalize_vat_rate_percent,
)


def _parse_iso_date(val: Any) -> Optional[date]:
    """Analizza ed estrae ISO data (`_parse_iso_date`) (dell'architettura Microservizi FastAPI).

    Args:
        val (Any): Valore di input da elaborare.

    Returns:
        Optional[date]: Istanza di `Optional[date]` risultante dall'esecuzione.
    """
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, str) and val.strip():
        try:
            return date.fromisoformat(val.strip()[:10])
        except ValueError:
            return None
    return None


class HttpPmsClientAdapter(BasePmsClient):
    """Modello ORM SQLAlchemy `HttpPmsClientAdapter` per la persistenza di HTTP PMS TeamSystem client adattatore (dell'architettura Microservizi FastAPI).

    Attributes:
        _client: Parametro relativo a client (`_client`).
        _headless_override: Parametro relativo a headless sovrascrittura (`_headless_override`).
    """

    def __init__(
        self,
        pms_client: "PmsServiceClient",
        *,
        headless_override: Optional[bool] = None,
    ) -> None:
        """Inizializza una nuova istanza di `HttpPmsClientAdapter` configurando lo stato interno e le dipendenze.

        Args:
            pms_client ('PmsServiceClient'): Parametro relativo a PMS TeamSystem client (`pms_client`).
            headless_override (Optional[bool]): Sovrascrittura opzionale della modalità headless configurata.
        """
        self._client = pms_client
        self._headless_override = headless_override

    @property
    def provider_name(self) -> str:
        """Esegue l'operazione di provider nome (`provider_name`) di `HttpPmsClientAdapter`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return "TeamSystem Hospitality (HTTP)"

    def verify_credentials(self, progress_cb: Optional[PmsProgressCallback] = None) -> tuple[bool, str]:
        """Verifica e valida credenziali (`verify_credentials`) di `HttpPmsClientAdapter`.

        Args:
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return self._client.verify_session(
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def insert_reservation(
        self,
        request: PmsReservationRequest,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsInsertionResult:
        """Esegue l'operazione di inserimento prenotazione (`insert_reservation`) di `HttpPmsClientAdapter`.

        Args:
            request (PmsReservationRequest): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsInsertionResult: Istanza di `PmsInsertionResult` risultante dall'esecuzione.
        """
        return self._client.insert_reservation(
            request,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def cancel_expired_options(
        self,
        expired_options: list[dict[str, Any]],
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsOptionExpirationBatchResult:
        """Chiude, arresta o rilascia scadute opzioni (`cancel_expired_options`) di `HttpPmsClientAdapter`.

        Args:
            expired_options (list[dict[str, Any]]): Parametro relativo a scadute opzioni (`expired_options`).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsOptionExpirationBatchResult: Istanza di `PmsOptionExpirationBatchResult` risultante dall'esecuzione.
        """
        return self._client.cancel_expired_options(
            expired_options,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def insert_bill_charges(
        self,
        charges: list[PmsBillChargeItem],
        progress_cb: Optional[PmsProgressCallback] = None,
        *,
        operator_confirmed: bool = False,
    ) -> PmsBillChargesBatchResult:
        """Inoltra via HTTP l'inserimento addebiti sui conti prenotazione PMS (`insert_bill_charges`) di `HttpPmsClientAdapter`.

        Args:
            charges (list[PmsBillChargeItem]): Elenco degli addebiti da inserire.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)`.
            operator_confirmed (bool): Flag di conferma esplicita dell'operatore.

        Returns:
            PmsBillChargesBatchResult: Risultato del lotto elaborato sul Server.
        """
        return self._client.insert_bill_charges(
            charges,
            operator_confirmed=operator_confirmed,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def delete_bill_charges(
        self,
        charges: list[PmsBillChargeItem],
        progress_cb: Optional[PmsProgressCallback] = None,
        *,
        operator_confirmed: bool = False,
    ) -> PmsBillChargesBatchResult:
        """Inoltra via HTTP la rimozione addebiti dai conti aperti PMS (`delete_bill_charges`) di `HttpPmsClientAdapter`.

        Args:
            charges (list[PmsBillChargeItem]): Elenco degli addebiti da rimuovere.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)`.
            operator_confirmed (bool): Flag di conferma esplicita dell'operatore.

        Returns:
            PmsBillChargesBatchResult: Risultato del lotto elaborato sul Server.
        """
        return self._client.delete_bill_charges(
            charges,
            operator_confirmed=operator_confirmed,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def fetch_cruscotto_occupancy(
        self,
        query_date: date,
        service_date: Optional[date] = None,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawCruscottoOccupancyResult:
        """Recupera e restituisce Cruscotto PMS occupazione (`fetch_cruscotto_occupancy`) di `HttpPmsClientAdapter`.

        Args:
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (Optional[date]): Data effettiva di fruizione del servizio (colazione o governante).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            RawCruscottoOccupancyResult: Istanza di `RawCruscottoOccupancyResult` risultante dall'esecuzione.
        """
        return self._client.fetch_cruscotto_occupancy(
            query_date=query_date,
            service_date=service_date,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def fetch_cruscotto_range(
        self,
        start_date: date,
        end_date: date,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> list[dict[str, Any]]:
        """Recupera risorse grezze multi-giorno per il Forecast Colazioni via HTTP (`fetch_cruscotto_range`).

        Args:
            start_date (date): Data iniziale inclusa dell'intervallo.
            end_date (date): Data finale inclusa dell'intervallo.
            progress_cb (Optional[PmsProgressCallback]): Callback avanzamento opzionale.

        Returns:
            list[dict[str, Any]]: Lista risorse grezze dell'intervallo richiesto.
        """
        return self._client.fetch_cruscotto_range(
            start_date=start_date,
            end_date=end_date,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def fetch_housekeeping_snapshot(
        self,
        query_date: date,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawHousekeepingSnapshot:
        """Recupera e restituisce Situazione Governante snapshot (`fetch_housekeeping_snapshot`) di `HttpPmsClientAdapter`.

        Args:
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            RawHousekeepingSnapshot: Istanza di `RawHousekeepingSnapshot` risultante dall'esecuzione.
        """
        return self._client.fetch_housekeeping_snapshot(
            query_date=query_date,
            headless=self._headless_override,
            progress_cb=progress_cb,
        )

    def fetch_active_payment_methods(
        self,
        *,
        force_refresh: bool = False,
        unattended: Optional[bool] = None,
        allow_browser_refresh: bool = True,
    ) -> list[dict[str, Any]]:
        """Recupera dal Server HTTP le modalità di pagamento attive del PMS (`fetch_active_payment_methods`) di `HttpPmsClientAdapter`.

        Args:
            force_refresh (bool): Se `True`, ignora la cache lato Server e forza la lettura live.
            unattended (Optional[bool]): Se `True`, opera in modalità non presidiata senza browser interattivo.
            allow_browser_refresh (bool): Se `False`, limita la chiamata al solo Layer 1 HTTP diretto.

        Returns:
            list[dict[str, Any]]: Elenco normalizzato di modalità di pagamento PMS (`id`, `name`, `payment_type_code`, `sign`).
        """
        return self._client.get_payment_methods(
            force_refresh=force_refresh,
            unattended=True if unattended is None else bool(unattended),
            layer1_only=not bool(allow_browser_refresh),
        )

    def fetch_pos_catalog(
        self,
        force_refresh: bool = False,
        unattended: Optional[bool] = None,
        allow_browser_refresh: bool = True,
    ) -> PmsPosCatalog:
        """Recupera o sincronizza dal Server HTTP il catalogo POS PMS (`fetch_pos_catalog`) di `HttpPmsClientAdapter`.

        Args:
            force_refresh (bool): Se `True`, richiede al Server la sincronizzazione live da TeamSystem.
            unattended (Optional[bool]): Se `True`, opera senza aprire browser interattivo.
            allow_browser_refresh (bool): Se `False`, limita l'eventuale sync al solo Layer 1 diretto.

        Returns:
            PmsPosCatalog: Catalogo reparti e articoli POS.
        """
        if force_refresh:
            return self._client.sync_pos_catalog(
                unattended=True if unattended is None else bool(unattended),
                allow_browser_refresh=bool(allow_browser_refresh),
            )
        return self._client.get_pos_catalog(
            auto_sync_if_empty=True,
            layer1_only=not bool(allow_browser_refresh),
        )

    def get_capabilities(self) -> PmsCapabilities:
        """Recupera dal Server HTTP le capacità del provider PMS attivo (`get_capabilities`) di `HttpPmsClientAdapter`.

        Returns:
            PmsCapabilities: Descrittore delle funzionalità supportate dal PMS configurato sul server.
        """
        return self._client.get_capabilities()


class PmsServiceClient(BaseServiceClient):
    """Modello ORM SQLAlchemy `PmsServiceClient` per la persistenza di PMS TeamSystem servizio client (dell'architettura Microservizi FastAPI).
    """

    def __init__(self, **kwargs: Any) -> None:
        """Inizializza una nuova istanza di `PmsServiceClient` configurando lo stato interno e le dipendenze.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__("pms", **kwargs)

    def _request_with_progress(
        self,
        method: str,
        path: str,
        *,
        payload: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        progress_cb: Optional[PmsProgressCallback] = None,
        default_total: int = 10,
    ) -> dict[str, Any]:
        """Esegue l'operazione di richiesta con avanzamento (`_request_with_progress`) di `PmsServiceClient`.

        Args:
            method (str): Parametro relativo a metodo (`method`).
            path (str): Percorso del file o della directory sul filesystem.
            payload (Optional[dict[str, Any]]): Parametro relativo a payload (`payload`).
            params (Optional[dict[str, Any]]): Parametro relativo a parametri (`params`).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.
            default_total (int): Importo o valore economico per predefinito totale (`default_total`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._request_with_progress_polling(
            method,
            path,
            progress_base_path="/api/v1/pms/operations",
            payload=payload,
            params=params,
            progress_cb=progress_cb,
            default_total=default_total,
            poll_interval_sec=0.25,
            thread_name_prefix="PmsProgressPoller",
        )

    def as_pms_client(self, *, headless_override: Optional[bool] = True) -> BasePmsClient:
        """Esegue l'operazione di as PMS TeamSystem client (`as_pms_client`) di `PmsServiceClient`.

        Args:
            headless_override (Optional[bool]): Sovrascrittura opzionale della modalità headless configurata.

        Returns:
            BasePmsClient: Istanza di `BasePmsClient` risultante dall'esecuzione.
        """
        return HttpPmsClientAdapter(self, headless_override=headless_override)

    def verify_session(
        self,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        config: Optional[Any] = None,
        request_headers: Optional[dict[str, str]] = None,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> tuple[bool, str]:
        """Verifica e valida sessione (`verify_session`) di `PmsServiceClient`.

        Args:
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, opera in modalità non presidiata (schedulata) senza aprire finestre interattive su sfida CAPTCHA/2FA.
            config (Optional[Any]): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            request_headers (Optional[dict[str, str]]): Eventuali header HTTP personalizzati in anteprima da usare durante la verifica.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        try:
            payload: Optional[dict[str, Any]] = None
            eff_headers = request_headers
            if eff_headers is None and config is not None:
                cfg_hdrs = getattr(config, "request_headers_dict", None)
                if cfg_hdrs is None:
                    raw_hdrs = getattr(config, "request_headers", None)
                    if isinstance(raw_hdrs, dict):
                        cfg_hdrs = raw_hdrs
                    elif isinstance(raw_hdrs, (list, tuple)) and raw_hdrs:
                        cfg_hdrs = dict(raw_hdrs)
                if isinstance(cfg_hdrs, dict):
                    eff_headers = dict(cfg_hdrs)
            if config is not None or eff_headers is not None:
                payload = {
                    "provider": getattr(config, "provider", None) if config is not None else None,
                    "login_url": getattr(config, "login_url", None) if config is not None else None,
                    "username": getattr(config, "username", None) if config is not None else None,
                    "password": (getattr(config, "password", None) or None) if config is not None else None,
                    "headless": getattr(config, "headless", headless) if config is not None else headless,
                    "unattended": bool(unattended),
                }
                if eff_headers is not None:
                    payload["request_headers"] = dict(eff_headers)
            params: dict[str, Any] = {}
            if headless is not None:
                params["headless"] = headless
            if unattended:
                params["unattended"] = True
            res = self._request_with_progress(
                "POST",
                "/api/v1/pms/session/verify",
                params=params or None,
                payload=payload,
                progress_cb=progress_cb,
                default_total=3,
            )
            return bool(res.get("ok")), str(res.get("message") or "")
        except ServiceClientError as exc:
            return False, str(exc)

    def get_request_headers(self) -> dict[str, Any]:
        """Recupera dal Server gli header HTTP personalizzati di TeamSystem PMS (`get_request_headers`) di `PmsServiceClient`.

        Returns:
            dict[str, Any]: Risposta strutturata con `headers`, `fingerprint`, `count` e `headers_changed_since_session`.
        """
        return self._http().get("/api/v1/pms/headers")

    def save_request_headers(self, headers: dict[str, str]) -> dict[str, Any]:
        """Salva sul Server gli header HTTP personalizzati di TeamSystem PMS (`save_request_headers`) di `PmsServiceClient`.

        Args:
            headers (dict[str, str]): Mappa chiave-valore degli header HTTP personalizzati.

        Returns:
            dict[str, Any]: Risposta strutturata con gli header salvati e normalizzati.
        """
        return self._http().put("/api/v1/pms/headers", json={"headers": dict(headers or {})})

    def session_status(self) -> dict[str, Any]:
        """Esegue l'operazione di sessione stato (`session_status`) di `PmsServiceClient`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().get("/api/v1/pms/session/status")

    def insert_reservation(
        self,
        request: PmsReservationRequest,
        *,
        headless: Optional[bool] = None,
        progress_cb: Optional[PmsProgressCallback] = None,
        operator_confirmed_fiscal_emission: Optional[bool] = None,
    ) -> PmsInsertionResult:
        """Esegue l'operazione di inserimento prenotazione (`insert_reservation`) di `PmsServiceClient`.

        Args:
            request (PmsReservationRequest): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.
            operator_confirmed_fiscal_emission (Optional[bool]): Parametro relativo a operatore confermato fiscale emission (`operator_confirmed_fiscal_emission`).

        Returns:
            PmsInsertionResult: Istanza di `PmsInsertionResult` risultante dall'esecuzione.
        """
        try:
            res = self._request_with_progress(
                "POST",
                "/api/v1/pms/reservations",
                payload={
                    "document_id": request.document_id,
                    "document_hash": request.document_hash,
                    "source_quote_hash": request.source_quote_hash,
                    "first_name": request.first_name,
                    "last_name": request.last_name,
                    "email": request.email,
                    "phone": request.phone,
                    "check_in": request.check_in.isoformat(),
                    "check_out": request.check_out.isoformat(),
                    "rooms": [
                        {
                            "room_name": r.room_name,
                            "rate_plan_name": r.rate_plan_name,
                            "board_basis_name": r.board_basis_name,
                            "check_in": r.check_in.isoformat(),
                            "check_out": r.check_out.isoformat(),
                            "adults": r.adults,
                            "children": r.children,
                            "infants": r.infants,
                            "quantity": r.quantity,
                            "list_total_price": r.list_total_price,
                            "agreed_total_price": r.agreed_total_price,
                            "room_type_id": r.room_type_id,
                            "room_name_it": r.room_name_it,
                            "room_name_en": r.room_name_en,
                            "stay_note": r.stay_note,
                            "cleaning_note": r.cleaning_note,
                            "meal_note": r.meal_note,
                            "pms_room_code": str(getattr(r, "pms_room_code", "") or "").strip().upper(),
                            "daily_prices": [
                                {"day": d, "price": p}
                                for d, p in (getattr(r, "daily_prices", ()) or ())
                            ],
                        }
                        for r in request.rooms
                    ],
                    "meetings": [
                        {
                            "meeting_room_name": m.meeting_room_name,
                            "start_date": m.start_date.isoformat(),
                            "end_date": m.end_date.isoformat(),
                            "start_time": m.start_time,
                            "end_time": m.end_time,
                            "quantity": max(1, int(m.quantity or 1)),
                            "list_total_price": round(float(m.list_total_price), 2),
                            "agreed_total_price": round(float(m.agreed_total_price), 2),
                            "meeting_room_id": m.meeting_room_id,
                            "meeting_room_name_it": m.meeting_room_name_it,
                            "meeting_room_name_en": m.meeting_room_name_en,
                            "duration_slot": m.duration_slot,
                            "layout_name": m.layout_name,
                            "max_occupancy": int(m.max_occupancy or 0),
                            "occupancy_details": m.occupancy_details,
                            "pms_resource_type_id": m.pms_resource_type_id,
                            "pms_resource_id": m.pms_resource_id,
                            "pms_resource_code": m.pms_resource_code,
                            "pms_layout_id": m.pms_layout_id,
                            "charge_category_id": m.charge_category_id,
                            "rate_id": m.rate_id,
                            "master_room_index": m.master_room_index,
                            "master_reserved_resource_id": m.master_reserved_resource_id,
                            "stay_note": m.stay_note,
                            "cleaning_note": m.cleaning_note,
                            "meal_note": m.meal_note,
                        }
                        for m in (getattr(request, "meetings", ()) or ())
                    ],
                    "rate_plan_name": request.rate_plan_name,
                    "reservation_note": request.reservation_note,
                    "disable_auto_messages": request.disable_auto_messages,
                    "is_optioned": request.is_optioned,
                    "option_expiration_date": (
                        request.option_expiration_date.isoformat()
                        if request.option_expiration_date
                        else None
                    ),
                    "option_expiration_time": request.option_expiration_time,
                    "register_deposit": request.register_deposit,
                    "deposit_amount": getattr(request, "deposit_amount", None),
                    "existing_pms_code": request.existing_pms_code,
                    "convert_existing_option": request.convert_existing_option,
                    "payment_card_circuit": request.payment_card_circuit,
                    "payment_verified_amount": request.payment_verified_amount,
                    "payment_link_url": request.payment_link_url,
                    "payment_verified_at": request.payment_verified_at,
                    "payment_gateway_name": request.payment_gateway_name,
                    "auto_confirm_deposit": request.auto_confirm_deposit,
                    "operator_confirmed_fiscal_emission": (
                        bool(operator_confirmed_fiscal_emission)
                        if operator_confirmed_fiscal_emission is not None
                        else bool(getattr(request, "operator_confirmed_fiscal_emission", False))
                    ),
                    "is_group": bool(getattr(request, "is_group", False)),
                    "group_name": getattr(request, "group_name", None),
                    "deposit_payment_method": getattr(request, "deposit_payment_method", None),
                    "deposit_payment_method_id": getattr(request, "deposit_payment_method_id", None),
                    "bill_charges": [
                        {
                            "charge_category_name": c.charge_category_name,
                            "description": c.description,
                            "unit_price_eur": round(float(c.unit_price_eur), 2),
                            "quantity": max(1, int(c.quantity or 1)),
                            "competence_date": c.competence_date.isoformat() if c.competence_date else None,
                            "currency": c.currency or "EUR",
                            "room_number": c.room_number or "",
                            "reservation_id": c.reservation_id or "",
                            "reserved_resource_id": c.reserved_resource_id or "",
                            "reservation_code": c.reservation_code or "",
                            "booker_name": c.booker_name or "",
                            "charge_category_id": getattr(c, "charge_category_id", "") or "",
                            "vat_id": getattr(c, "vat_id", "") or "",
                            "pms_product_id": getattr(c, "pms_product_id", "") or "",
                            "target_room_index": getattr(c, "target_room_index", None),
                            "dedupe_scope": getattr(c, "dedupe_scope", "exact") or "exact",
                        }
                        for c in (getattr(request, "bill_charges", ()) or ())
                    ],
                    "series_group_id": getattr(request, "series_group_id", None),
                    "company_name": getattr(request, "company_name", None),
                    "company_id": getattr(request, "company_id", None),
                    "agency_id": getattr(request, "agency_id", None),
                    "agency_name": getattr(request, "agency_name", None),
                    "agency_iata_code": getattr(request, "agency_iata_code", None),
                    "booker_differs_from_guest": bool(getattr(request, "booker_differs_from_guest", False)),
                    "main_guest_id": getattr(request, "main_guest_id", None),
                    "main_guest_first_name": getattr(request, "main_guest_first_name", None),
                    "main_guest_last_name": getattr(request, "main_guest_last_name", None),
                    "main_guest_email": getattr(request, "main_guest_email", None),
                    "main_guest_phone": getattr(request, "main_guest_phone", None),
                    "billing_info": (
                        request.billing_info.to_dict()
                        if getattr(request, "billing_info", None) is not None
                        else None
                    ),
                    "fiscal_type_for_advances": getattr(request, "fiscal_type_for_advances", None),
                    "market_segment_id": getattr(request, "market_segment_id", None),
                    "tags_ids": list(getattr(request, "tags_ids", ()) or ()),
                    "voucher": getattr(request, "voucher", None),
                    "pa_cig": getattr(request, "pa_cig", None),
                    "pa_cup": getattr(request, "pa_cup", None),
                    "pa_order": getattr(request, "pa_order", None),
                    "pa_id_documento": getattr(request, "pa_id_documento", None),
                    "allow_meeting_overbooking": bool(getattr(request, "allow_meeting_overbooking", False)),
                    "attach_to_existing_reservation": bool(getattr(request, "attach_to_existing_reservation", False)),
                    "headless": headless,
                },
                progress_cb=progress_cb,
                default_total=10,
            )
        except ServiceClientError as exc:
            return PmsInsertionResult(
                success=False,
                message=str(exc),
            )
        return PmsInsertionResult(
            success=bool(res.get("success")),
            message=str(res.get("message") or ""),
            pms_reference=res.get("pms_reference"),
            warnings=tuple(res.get("warnings") or ()),
            steps_completed=tuple(res.get("steps_completed") or ()),
            execution_time_sec=float(res.get("execution_time_sec") or 0.0),
            charges_inserted_count=int(res.get("charges_inserted_count") or 0),
            charges_skipped_count=int(res.get("charges_skipped_count") or 0),
            charges_error_count=int(res.get("charges_error_count") or 0),
        )

    def cancel_expired_options(
        self,
        expired_options: list[dict[str, Any]],
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsOptionExpirationBatchResult:
        """Chiude, arresta o rilascia scadute opzioni (`cancel_expired_options`) di `PmsServiceClient`.

        Args:
            expired_options (list[dict[str, Any]]): Parametro relativo a scadute opzioni (`expired_options`).
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, opera in modalità non presidiata (schedulata) senza aprire finestre interattive su sfida CAPTCHA/2FA.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsOptionExpirationBatchResult: Istanza di `PmsOptionExpirationBatchResult` risultante dall'esecuzione.
        """
        try:
            payload: dict[str, Any] = {"expired_options": expired_options, "headless": headless}
            if unattended:
                payload["unattended"] = True
            res = self._request_with_progress(
                "POST",
                "/api/v1/pms/options/cancel-expired",
                payload=payload,
                progress_cb=progress_cb,
                default_total=max(2, len(expired_options) + 2),
            )
        except ServiceClientError as exc:
            return PmsOptionExpirationBatchResult(
                success=False,
                message=str(exc),
                checked_count=len(expired_options),
                failed_count=len(expired_options),
            )
        return PmsOptionExpirationBatchResult(
            success=bool(res.get("success")),
            message=str(res.get("message") or ""),
            checked_count=int(res.get("checked_count") or 0),
            canceled_count=int(res.get("canceled_count") or 0),
            skipped_count=int(res.get("skipped_count") or 0),
            failed_count=int(res.get("failed_count") or 0),
            execution_time_sec=float(res.get("execution_time_sec") or 0.0),
            items=tuple(
                PmsOptionExpirationItemResult(
                    pms_code=it.get("pms_code", ""),
                    document_hash=it.get("document_hash", ""),
                    previous_status=it.get("previous_status", "Opzionata"),
                    new_status=it.get("new_status", "Cancellata"),
                    success=bool(it.get("success", True)),
                    message=it.get("message", ""),
                    document_id=it.get("document_id"),
                    pms_reservation_id=it.get("pms_reservation_id"),
                    check_in=it.get("check_in"),
                    check_out=it.get("check_out"),
                    expiration_date=it.get("expiration_date"),
                    expiration_time=it.get("expiration_time"),
                )
                for it in (res.get("items") or [])
            ),
        )

    def fetch_cruscotto_occupancy(
        self,
        query_date: date,
        service_date: Optional[date] = None,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawCruscottoOccupancyResult:
        """Recupera e restituisce Cruscotto PMS occupazione (`fetch_cruscotto_occupancy`) di `PmsServiceClient`.

        Args:
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (Optional[date]): Data effettiva di fruizione del servizio (colazione o governante).
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, opera in modalità non presidiata (schedulata) senza aprire finestre interattive su sfida CAPTCHA/2FA.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            RawCruscottoOccupancyResult: Istanza di `RawCruscottoOccupancyResult` risultante dall'esecuzione.
        """
        params: dict[str, Any] = {"query_date": query_date.isoformat()}
        if service_date is not None:
            params["service_date"] = service_date.isoformat()
        if headless is not None:
            params["headless"] = headless
        if unattended:
            params["unattended"] = True
        res = self._request_with_progress(
            "GET",
            "/api/v1/pms/cruscotto",
            params=params,
            progress_cb=progress_cb,
            default_total=6,
        )
        resources: list[RawCruscottoResource] = []
        for r in res.get("resources") or []:
            guests = tuple(
                RawCruscottoGuest(
                    full_name=g.get("full_name", ""),
                    birth_date=g.get("birth_date"),
                    guest_type=g.get("guest_type", ""),
                    raw_guest=dict(g.get("raw_guest") or {}),
                )
                for g in (r.get("guests") or [])
            )
            resources.append(
                RawCruscottoResource(
                    room_number=r.get("room_number", ""),
                    reservation_id=r.get("reservation_id", ""),
                    reservation_code=r.get("reservation_code", ""),
                    check_in_date=_parse_iso_date(r.get("check_in_date")),
                    check_out_date=_parse_iso_date(r.get("check_out_date")),
                    phase=r.get("phase", ""),
                    is_canceled=bool(r.get("is_canceled", False)),
                    is_in_house=bool(r.get("is_in_house", True)),
                    board_name=r.get("board_name", ""),
                    breakfast_included=r.get("breakfast_included"),
                    booker_name=r.get("booker_name", ""),
                    raw_adults=int(r.get("raw_adults") or 0),
                    raw_children=int(r.get("raw_children") or 0),
                    notes=tuple(r.get("notes") or ()),
                    guests=guests,
                    dom_fallback=bool(r.get("dom_fallback", False)),
                    raw_text=r.get("raw_text", ""),
                    raw_resource=dict(r.get("raw_resource") or {}),
                )
            )
        return RawCruscottoOccupancyResult(
            query_date=_parse_iso_date(res.get("query_date")) or query_date,
            service_date=_parse_iso_date(res.get("service_date")) or service_date,
            resources=resources,
            raw_reserved_resources=list(res.get("raw_reserved_resources") or []),
            next_day_raw_reserved_resources=res.get("next_day_raw_reserved_resources"),
            forecast_raw_reserved_resources=res.get("forecast_raw_reserved_resources"),
            source_mode=str(res.get("source_mode") or "graphql"),
        )

    def fetch_cruscotto_range(
        self,
        start_date: date,
        end_date: date,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> list[dict[str, Any]]:
        """Recupera risorse grezze multi-giorno dal PMS via HTTP (`fetch_cruscotto_range`).

        Args:
            start_date (date): Data iniziale inclusa dell'intervallo.
            end_date (date): Data finale inclusa dell'intervallo.
            headless (Optional[bool]): Se eseguire il browser headless lato Server.
            unattended (bool): Flag esecuzione automatica non presidiata.
            progress_cb (Optional[PmsProgressCallback]): Callback avanzamento opzionale.

        Returns:
            list[dict[str, Any]]: Risorse grezze restituite dal PMS nell'intervallo.
        """
        params: dict[str, Any] = {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }
        if headless is not None:
            params["headless"] = headless
        if unattended:
            params["unattended"] = True
        res = self._request_with_progress(
            "GET",
            "/api/v1/pms/cruscotto/range",
            params=params,
            progress_cb=progress_cb,
            default_total=3,
        )
        return list(res.get("raw_reserved_resources") or [])

    def fetch_housekeeping_snapshot(
        self,
        query_date: date,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawHousekeepingSnapshot:
        """Recupera e restituisce Situazione Governante snapshot (`fetch_housekeeping_snapshot`) di `PmsServiceClient`.

        Args:
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, opera in modalità non presidiata (schedulata) senza aprire finestre interattive su sfida CAPTCHA/2FA.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            RawHousekeepingSnapshot: Istanza di `RawHousekeepingSnapshot` risultante dall'esecuzione.
        """
        params: dict[str, Any] = {"target_date": query_date.isoformat()}
        if headless is not None:
            params["headless"] = headless
        if unattended:
            params["unattended"] = True
        try:
            res = self._request_with_progress(
                "GET",
                "/api/v1/pms/housekeeping",
                params=params,
                progress_cb=progress_cb,
                default_total=6,
            )
        except ServiceClientError as exc:
            return RawHousekeepingSnapshot(
                query_date=query_date,
                source="http",
                error_message=str(exc),
            )
        return RawHousekeepingSnapshot(
            query_date=_parse_iso_date(res.get("query_date")) or query_date,
            hotel_name=str(res.get("hotel_name") or ""),
            active_hotel_date=_parse_iso_date(res.get("active_hotel_date")),
            raw_reserved_resources=tuple(res.get("raw_reserved_resources") or ()),
            raw_cleaning_resources=tuple(res.get("raw_cleaning_resources") or ()),
            raw_resource_types=tuple(res.get("raw_resource_types") or ()),
            raw_planning_resources=tuple(res.get("raw_planning_resources") or ()),
            source=str(res.get("source") or "http"),
            execution_time_sec=float(res.get("execution_time_sec") or 0.0),
            error_message=res.get("error_message"),
        )

    @staticmethod
    def _parse_raw_daily_charge(c: dict[str, Any]) -> RawPmsDailyCharge:
        """Converte un dizionario addebito PMS in `RawPmsDailyCharge` (`_parse_raw_daily_charge`).

        Args:
            c (dict[str, Any]): Payload JSON della riga addebito restituito da `pms-service`.

        Returns:
            RawPmsDailyCharge: Istanza immutabile pronta per dominio e UI.
        """
        return RawPmsDailyCharge(
            production_id=str(c.get("production_id") or ""),
            bill_id=str(c.get("bill_id") or ""),
            bill_category=str(c.get("bill_category") or ""),
            bill_description=str(c.get("bill_description") or ""),
            is_bill_open=bool(c.get("is_bill_open", True)),
            bill_document_id=str(c.get("bill_document_id") or ""),
            bill_document_number=str(c.get("bill_document_number") or ""),
            bill_document_fiscal_type=str(c.get("bill_document_fiscal_type") or ""),
            bill_document_label=str(c.get("bill_document_label") or ""),
            bill_owner_name=str(c.get("bill_owner_name") or ""),
            reservation_id=str(c.get("reservation_id") or ""),
            reservation_code=str(c.get("reservation_code") or ""),
            reserved_resource_id=str(c.get("reserved_resource_id") or ""),
            room_number=str(c.get("room_number") or ""),
            guest_name=str(c.get("guest_name") or ""),
            stay_phase=str(c.get("stay_phase") or ""),
            charge_date=str(c.get("charge_date") or ""),
            hotel_date=str(c.get("hotel_date") or ""),
            description=str(c.get("description") or ""),
            quantity=int(c.get("quantity") or 1),
            unit_amount_cents=int(c.get("unit_amount_cents") or 0),
            total_cents=int(c.get("total_cents") or 0),
            currency=str(c.get("currency") or "EUR"),
            manual=bool(c.get("manual", True)),
            charge_category_id=str(c.get("charge_category_id") or ""),
            charge_category_name=str(c.get("charge_category_name") or ""),
            stay_included=bool(c.get("stay_included", False)),
            city_tax=bool(c.get("city_tax", False)),
            vat_id=str(c.get("vat_id") or ""),
            vat_code=str(c.get("vat_code") or ""),
            vat_rate=c.get("vat_rate"),
            point_of_sale_bill_id=str(c.get("point_of_sale_bill_id") or ""),
        )

    def fetch_daily_charges(
        self,
        target_date: Optional[date] = None,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawPmsDailyChargesSnapshot:
        """Recupera in sola lettura gli addebiti non-soggiorno della giornata da `pms-service` (`fetch_daily_charges`).

        Args:
            target_date (Optional[date]): Data di competenza degli addebiti (`None` -> `hotelDate` PMS).
            headless (Optional[bool]): Se eseguire l'eventuale rinnovo sessione headless.
            unattended (bool): Flag esecuzione non presidiata.
            progress_cb (Optional[PmsProgressCallback]): Callback avanzamento opzionale `(step, total, message)`.

        Returns:
            RawPmsDailyChargesSnapshot: Istantanea read-only degli addebiti giornalieri (conti aperti e chiusi).
        """
        params: dict[str, Any] = {}
        if target_date is not None:
            params["target_date"] = target_date.isoformat()
        if headless is not None:
            params["headless"] = headless
        if unattended:
            params["unattended"] = True
        res = self._request_with_progress(
            "GET",
            "/api/v1/pms/daily-charges",
            params=params,
            progress_cb=progress_cb,
            default_total=5,
        )
        charges = tuple(self._parse_raw_daily_charge(c) for c in (res.get("charges") or []))
        return RawPmsDailyChargesSnapshot(
            target_date=_parse_iso_date(res.get("target_date")) or target_date or date.today(),
            hotel_date=_parse_iso_date(res.get("hotel_date")),
            charges=charges,
            source=str(res.get("source") or "http"),
            reservations_scanned=int(res.get("reservations_scanned") or 0),
            bills_scanned=int(res.get("bills_scanned") or 0),
            warnings=tuple(str(w) for w in (res.get("warnings") or []) if w),
        )

    def fetch_daily_charges_range(
        self,
        start_date: date,
        end_date: date,
        *,
        headless: Optional[bool] = True,
        unattended: bool = False,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawPmsDailyChargesRangeSnapshot:
        """Recupera in sola lettura gli addebiti non-soggiorno di un intervallo di date da `pms-service` (`fetch_daily_charges_range`).

        Args:
            start_date (date): Data iniziale inclusa.
            end_date (date): Data finale inclusa.
            headless (Optional[bool]): Modalità headless per eventuale rinnovo sessione.
            unattended (bool): Flag esecuzione non presidiata.
            progress_cb (Optional[PmsProgressCallback]): Callback avanzamento opzionale.

        Returns:
            RawPmsDailyChargesRangeSnapshot: Istantanea multi-giorno indicizzata per data ISO.
        """
        eff_start = min(start_date, end_date)
        eff_end = max(start_date, end_date)
        params: dict[str, Any] = {
            "start_date": eff_start.isoformat(),
            "end_date": eff_end.isoformat(),
        }
        if headless is not None:
            params["headless"] = headless
        if unattended:
            params["unattended"] = True
        res = self._request_with_progress(
            "GET",
            "/api/v1/pms/daily-charges/range",
            params=params,
            progress_cb=progress_cb,
            default_total=5,
        )
        raw_map = res.get("charges_by_date") or {}
        parsed_map: dict[str, tuple[RawPmsDailyCharge, ...]] = {
            str(iso_d): tuple(self._parse_raw_daily_charge(c) for c in (rows or []))
            for iso_d, rows in raw_map.items()
        }
        return RawPmsDailyChargesRangeSnapshot(
            start_date=_parse_iso_date(res.get("start_date")) or eff_start,
            end_date=_parse_iso_date(res.get("end_date")) or eff_end,
            hotel_date=_parse_iso_date(res.get("hotel_date")),
            charges_by_date=parsed_map,
            source=str(res.get("source") or "http"),
            reservations_scanned=int(res.get("reservations_scanned") or 0),
            bills_scanned=int(res.get("bills_scanned") or 0),
            warnings=tuple(str(w) for w in (res.get("warnings") or []) if w),
        )

    def scrape_availability(
        self,
        query: RawBookingSearchQuery,
        *,
        headless: bool = True,
    ) -> RawScrapedAvailabilityResult:
        """Analizza ed estrae disponibilità (`scrape_availability`) di `PmsServiceClient`.

        Args:
            query (RawBookingSearchQuery): Oggetto query contenente i criteri di ricerca, importo o stato pagamento.
            headless (bool): Se `True`, esegue il browser Chromium in modalità invisibile (headless).

        Returns:
            RawScrapedAvailabilityResult: Istanza di `RawScrapedAvailabilityResult` risultante dall'esecuzione.
        """
        try:
            res = self._http().post(
                "/api/v1/pms/availability/scrape",
                json={
                    "check_in": query.check_in.isoformat(),
                    "check_out": query.check_out.isoformat(),
                    "occupancy": [
                        {"adults": p.adults, "children": p.children, "infants": p.infants}
                        for p in query.occupancy
                    ],
                    "language_code": query.language_code,
                    "property_url": query.property_url,
                    "headless": headless,
                },
            )
        except ServiceClientError as exc:
            return RawScrapedAvailabilityResult(
                query=query,
                offers=(),
                error_message=str(exc),
            )
        offers = tuple(
            RawScrapedRoomOffer(
                raw_room_name=o["raw_room_name"],
                raw_rate_plan_name=o["raw_rate_plan_name"],
                raw_board_name=o["raw_board_name"],
                price=float(o["price"]),
                rate_mode=o.get("rate_mode", "PER_STAY"),
                nights=int(o.get("nights", 1)),
                currency=o.get("currency", "EUR"),
                raw_availability_label=o.get("raw_availability_label"),
                cancellation_summary=o.get("cancellation_summary"),
                image_url=o.get("image_url"),
                metadata=dict(o.get("metadata") or {}),
                daily_prices=o.get("daily_prices") or (),
            )
            for o in (res.get("offers") or [])
        )
        return RawScrapedAvailabilityResult(
            query=query,
            offers=offers,
            source_provider=str(res.get("source_provider") or "TeamSystem Hospitality"),
            search_url=str(res.get("search_url") or ""),
            raw_response_info=str(res.get("raw_response_info") or ""),
            error_message=res.get("error_message"),
        )

    def get_capabilities(self, *, provider: Optional[str] = None) -> PmsCapabilities:
        """Interroga l'endpoint HTTP `GET /api/v1/pms/capabilities` sul Server (`get_capabilities`) di `PmsServiceClient`.

        Args:
            provider (Optional[str]): Identificativo opzionale di un provider PMS specifico da interrogare.

        Returns:
            PmsCapabilities: Oggetto strutturato con le funzionalità supportate dal server PMS.
        """
        params = {"provider": provider} if provider else None
        res = self._http().get("/api/v1/pms/capabilities", params=params)
        meta_raw = res.get("metadata") or {}
        meta_tuple = tuple((str(k), str(v)) for k, v in meta_raw.items()) if isinstance(meta_raw, dict) else ()
        return PmsCapabilities(
            provider=str(res.get("provider") or "teamsystem"),
            display_name=str(res.get("display_name") or "PMS"),
            supports_reservation_insert=bool(res.get("supports_reservation_insert", True)),
            supports_option_expiration=bool(res.get("supports_option_expiration", False)),
            supports_cruscotto=bool(res.get("supports_cruscotto", False)),
            supports_housekeeping=bool(res.get("supports_housekeeping", False)),
            supports_availability_scrape=bool(res.get("supports_availability_scrape", False)),
            metadata=meta_tuple,
        )


    def insert_bill_charges(
        self,
        charges: list[PmsBillChargeItem],
        *,
        operator_confirmed: bool = False,
        provider: Optional[str] = None,
        headless: Optional[bool] = None,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsBillChargesBatchResult:
        """Invia via HTTP `POST /api/v1/pms/bills/charges` un lotto di addebiti sui conti PMS (`insert_bill_charges`) di `PmsServiceClient`.

        Args:
            charges (list[PmsBillChargeItem]): Elenco degli addebiti da inserire.
            operator_confirmed (bool): Conferma esplicita dell'operatore (richiesta lato Server).
            provider (Optional[str]): Provider PMS esplicito opzionale.
            headless (Optional[bool]): Sovrascrittura opzionale modalità headless.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per polling live.

        Returns:
            PmsBillChargesBatchResult: Risultato completo del batch con dettaglio riga per riga.
        """
        return self._post_bill_charges_endpoint(
            "/api/v1/pms/bills/charges",
            charges=charges,
            operator_confirmed=operator_confirmed,
            provider=provider,
            headless=headless,
            progress_cb=progress_cb,
        )

    def delete_bill_charges(
        self,
        charges: list[PmsBillChargeItem],
        *,
        operator_confirmed: bool = False,
        provider: Optional[str] = None,
        headless: Optional[bool] = None,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsBillChargesBatchResult:
        """Invia al Server la rimozione di un lotto di addebiti manuali sui conti aperti PMS (`delete_bill_charges`).

        Args:
            charges (list[PmsBillChargeItem]): Elenco addebiti da rimuovere.
            operator_confirmed (bool): Deve essere `True` dopo conferma esplicita dell'operatore.
            provider (Optional[str]): Nome provider opzionale.
            headless (Optional[bool]): Sovrascrittura modalità headless.
            progress_cb (Optional[PmsProgressCallback]): Callback avanzamento opzionale `(step, total, message)`.

        Returns:
            PmsBillChargesBatchResult: Risultato completo del batch con dettaglio riga per riga.
        """
        return self._post_bill_charges_endpoint(
            "/api/v1/pms/bills/charges/delete",
            charges=charges,
            operator_confirmed=operator_confirmed,
            provider=provider,
            headless=headless,
            progress_cb=progress_cb,
        )

    def _post_bill_charges_endpoint(
        self,
        endpoint_path: str,
        *,
        charges: list[PmsBillChargeItem],
        operator_confirmed: bool,
        provider: Optional[str],
        headless: Optional[bool],
        progress_cb: Optional[PmsProgressCallback],
    ) -> PmsBillChargesBatchResult:
        """Esegue la chiamata HTTP a `/api/v1/pms/bills/charges*` serializzando e parsando il lotto (`_post_bill_charges_endpoint`).

        Args:
            endpoint_path (str): Percorso relativo dell'endpoint Server (`'/api/v1/pms/bills/charges'` o `'/delete'`).
            charges (list[PmsBillChargeItem]): Elenco degli addebiti.
            operator_confirmed (bool): Flag conferma operatore.
            provider (Optional[str]): Provider opzionale.
            headless (Optional[bool]): Modalità headless opzionale.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)`.

        Returns:
            PmsBillChargesBatchResult: Esito deserializzato del batch.
        """
        if not charges:
            return PmsBillChargesBatchResult(success=True)

        payload: dict[str, Any] = {
            "charges": [
                {
                    "charge_category_name": c.charge_category_name,
                    "description": c.description,
                    "unit_price_eur": round(float(c.unit_price_eur), 2),
                    "quantity": max(1, int(c.quantity or 1)),
                    "competence_date": c.competence_date.isoformat() if c.competence_date else None,
                    "currency": c.currency or "EUR",
                    "room_number": c.room_number or "",
                    "reservation_id": c.reservation_id or "",
                    "reserved_resource_id": c.reserved_resource_id or "",
                    "reservation_code": c.reservation_code or "",
                    "booker_name": c.booker_name or "",
                    "charge_category_id": getattr(c, "charge_category_id", "") or "",
                    "vat_id": getattr(c, "vat_id", "") or "",
                    "pms_product_id": getattr(c, "pms_product_id", "") or "",
                    "target_room_index": getattr(c, "target_room_index", None),
                    "dedupe_scope": getattr(c, "dedupe_scope", "exact") or "exact",
                }
                for c in charges
            ],
            "operator_confirmed": bool(operator_confirmed),
            "provider": provider,
            "headless": headless,
        }
        try:
            res = self._request_with_progress(
                "POST",
                endpoint_path,
                payload=payload,
                progress_cb=progress_cb,
                default_total=len(charges) + 2,
            )
        except ServiceClientError as exc:
            return PmsBillChargesBatchResult(
                success=False,
                error_count=len(charges),
                error_message=str(exc),
            )
        items = tuple(
            PmsBillChargeOutcome(
                room_number=str(it.get("room_number") or ""),
                description=str(it.get("description") or ""),
                charge_category_name=str(it.get("charge_category_name") or ""),
                quantity=int(it.get("quantity") or 1),
                unit_price_eur=float(it.get("unit_price_eur") or 0.0),
                total_eur=float(it.get("total_eur") or 0.0),
                status=str(it.get("status") or "ERROR"),
                production_id=it.get("production_id"),
                bill_id=it.get("bill_id"),
                source=str(it.get("source") or "error"),
                message=str(it.get("message") or ""),
            )
            for it in (res.get("items") or [])
        )
        return PmsBillChargesBatchResult(
            success=bool(res.get("success", False)),
            inserted_count=int(res.get("inserted_count") or 0),
            deleted_count=int(res.get("deleted_count") or 0),
            skipped_duplicate_count=int(res.get("skipped_duplicate_count") or 0),
            error_count=int(res.get("error_count") or 0),
            items=items,
            error_message=res.get("error_message"),
            execution_time_sec=float(res.get("execution_time_sec") or 0.0),
        )

    def fetch_resource_types(
        self,
        *,
        live: bool = True,
        unattended: bool = True,
    ) -> dict[str, Any]:
        """Recupera dal Server l'elenco delle tipologie camera PMS tramite `GET /api/v1/pms/resource-types` (`fetch_resource_types`).

        Args:
            live (bool): Se `True`, richiede l'interrogazione live di TeamSystem PMS con fallback automatico.
            unattended (bool): Se `True`, evita aperture browser interattive su sfide 2FA/CAPTCHA.

        Returns:
            dict[str, Any]: Payload `{ok, source, items, warning}` restituito dal servizio PMS.
        """
        return self._http().get(
            "/api/v1/pms/resource-types",
            params={
                "live": "true" if live else "false",
                "unattended": "true" if unattended else "false",
            },
        )

    def get_payment_methods(
        self,
        *,
        force_refresh: bool = False,
        unattended: bool = True,
        layer1_only: bool = True,
    ) -> list[dict[str, Any]]:
        """Recupera dal Server le modalità di pagamento attive del PMS tramite `GET /api/v1/pms/payment-methods` (`get_payment_methods`).

        Args:
            force_refresh (bool): Se `True`, ignora la cache in memoria lato Server.
            unattended (bool): Se `True`, opera in modalità non presidiata.
            layer1_only (bool): Se `True`, usa esclusivamente Layer 1 HTTP diretto senza avviare Chromium.

        Returns:
            list[dict[str, Any]]: Elenco di dizionari `{id, name, payment_type_code, sign}` oppure lista vuota su fallback.
        """
        try:
            res = self._http().get(
                "/api/v1/pms/payment-methods",
                params={
                    "force_refresh": "true" if force_refresh else "false",
                    "unattended": "true" if unattended else "false",
                    "layer1_only": "true" if layer1_only else "false",
                },
            )
        except ServiceClientError:
            return []
        raw_methods = res.get("payment_methods") if isinstance(res, dict) else []
        out: list[dict[str, Any]] = []
        for it in (raw_methods or []):
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            out.append(
                {
                    "id": str(it.get("id") or "").strip(),
                    "name": name,
                    "payment_type_code": str(it.get("payment_type_code") or "").strip().upper(),
                    "sign": int(it.get("sign") if it.get("sign") is not None else 1),
                }
            )
        return out

    @staticmethod
    def _parse_pos_catalog_payload(payload: Any) -> PmsPosCatalog:
        """Converte la risposta JSON REST del catalogo POS nel DTO `PmsPosCatalog` (`_parse_pos_catalog_payload`).

        Args:
            payload (Any): Payload JSON ricevuto da `GET /api/v1/pms/pos-catalog` o `POST /api/v1/pms/pos-catalog/sync`.

        Returns:
            PmsPosCatalog: Oggetto catalogo POS strutturato.
        """
        if not isinstance(payload, dict):
            return PmsPosCatalog()
        depts = tuple(
            PmsPosDepartment(
                id=str(d.get("id") or "").strip(),
                name=str(d.get("name") or "").strip(),
                code=str(d.get("code") or "").strip(),
                default_vat_id=str(d.get("default_vat_id") or "").strip(),
                default_vat_code=str(d.get("default_vat_code") or "").strip(),
                default_vat_rate=normalize_vat_rate_percent(d.get("default_vat_rate")),
                stay_included=bool(d.get("stay_included", False)),
                city_tax=bool(d.get("city_tax", False)),
            )
            for d in (payload.get("departments") or [])
            if isinstance(d, dict) and str(d.get("id") or "").strip()
        )
        prods = tuple(
            PmsPosProduct(
                id=str(p.get("id") or "").strip(),
                description=str(p.get("description") or "").strip(),
                unit_price_eur=float(p.get("unit_price_eur") or 0.0),
                unit_price_cents=int(p.get("unit_price_cents") or 0),
                charge_category_id=str(p.get("charge_category_id") or "").strip(),
                charge_category_name=str(p.get("charge_category_name") or "").strip(),
                vat_id=str(p.get("vat_id") or "").strip(),
                vat_code=str(p.get("vat_code") or "").strip(),
                vat_rate=normalize_vat_rate_percent(p.get("vat_rate")),
                active=bool(p.get("active", True)),
            )
            for p in (payload.get("products") or [])
            if isinstance(p, dict) and str(p.get("id") or "").strip()
        )
        raw_msg = str(payload.get("message") or "").strip()
        sync_warning = raw_msg if raw_msg.startswith("⚠️") else ""
        return PmsPosCatalog(
            departments=depts,
            products=prods,
            synced_at=str(payload["synced_at"]) if payload.get("synced_at") else None,
            source=str(payload.get("source") or "cache"),
            products_sync_failed=bool(sync_warning),
            sync_warning=sync_warning,
        )

    def get_pos_catalog(
        self,
        *,
        auto_sync_if_empty: bool = True,
        layer1_only: bool = True,
    ) -> PmsPosCatalog:
        """Recupera dalla cache Server il catalogo reparti e articoli POS PMS (`get_pos_catalog`).

        Args:
            auto_sync_if_empty (bool): Se `True`, tenta un auto-sync Layer 1 se la cache Firebird è vuota.
            layer1_only (bool): Se `True`, evita l'avvio di Chromium durante l'auto-sync.

        Returns:
            PmsPosCatalog: Catalogo POS letto dal Server (vuoto su errore di rete non bloccante).
        """
        try:
            res = self._http().get(
                "/api/v1/pms/pos-catalog",
                params={
                    "auto_sync_if_empty": "true" if auto_sync_if_empty else "false",
                    "layer1_only": "true" if layer1_only else "false",
                },
            )
            return self._parse_pos_catalog_payload(res)
        except ServiceClientError:
            return PmsPosCatalog()

    def sync_pos_catalog(
        self,
        *,
        unattended: bool = False,
        headless: Optional[bool] = None,
        allow_browser_refresh: bool = True,
    ) -> PmsPosCatalog:
        """Forza sul Server la sincronizzazione live del catalogo POS da TeamSystem PMS (`sync_pos_catalog`).

        Args:
            unattended (bool): Se `True`, non apre browser interattivo su sfida 2FA/CAPTCHA.
            headless (Optional[bool]): Sovrascrittura opzionale modalità headless Playwright.
            allow_browser_refresh (bool): Se `False`, tenta esclusivamente Layer 1 HTTP diretto.

        Returns:
            PmsPosCatalog: Catalogo POS aggiornato dal PMS e persistito sul Server.
        """
        params: dict[str, Any] = {
            "unattended": "true" if unattended else "false",
            "allow_browser_refresh": "true" if allow_browser_refresh else "false",
        }
        if headless is not None:
            params["headless"] = "true" if headless else "false"
        res = self._http().post("/api/v1/pms/pos-catalog/sync", params=params)
        return self._parse_pos_catalog_payload(res)

    def get_time_resources(
        self,
        *,
        force_refresh: bool = False,
        unattended: bool = True,
        layer1_only: bool = True,
    ) -> dict[str, Any]:
        """Recupera dal Server il catalogo sale meeting (risorse orarie), layout e segmenti mercato PMS (`get_time_resources`).

        Args:
            force_refresh (bool): Se `True`, forza l'aggiornamento live ignorando la cache lato Server.
            unattended (bool): Se `True`, opera senza interazioni browser bloccanti.
            layer1_only (bool): Se `True`, limita la chiamata al solo Layer 1 HTTP diretto.

        Returns:
            dict[str, Any]: Dizionario con `time_resource_types`, `meeting_rooms`, `layouts`, `market_segments` e `warning`.
        """
        try:
            res = self._http().get(
                "/api/v1/pms/time-resources",
                params={
                    "force_refresh": "true" if force_refresh else "false",
                    "unattended": "true" if unattended else "false",
                    "layer1_only": "true" if layer1_only else "false",
                },
            )
            if isinstance(res, dict):
                return res
        except ServiceClientError as exc:
            return {
                "ok": False,
                "source": "fallback",
                "time_resource_types": [],
                "meeting_rooms": [],
                "layouts": [],
                "market_segments": [],
                "warning": str(exc),
            }
        return {
            "ok": False,
            "source": "fallback",
            "time_resource_types": [],
            "meeting_rooms": [],
            "layouts": [],
            "market_segments": [],
            "warning": "Risposta risorse orarie PMS non valida.",
        }

    def check_time_resource_availability(
        self,
        *,
        start_date: date | str,
        end_date: date | str,
        start_time: str = "09:00",
        end_time: str = "18:00",
        resource_type_id: str = "",
        resource_id: str = "",
        exclude_reserved_resource_id: Optional[str] = None,
        unattended: bool = True,
        layer1_only: bool = True,
    ) -> dict[str, Any]:
        """Verifica dal Server la disponibilità oraria in tempo reale di una sala meeting su TeamSystem (`check_time_resource_availability`).

        Args:
            start_date (date | str): Data inizio evento.
            end_date (date | str): Data fine evento.
            start_time (str): Orario inizio `HH:MM`.
            end_time (str): Orario fine `HH:MM`.
            resource_type_id (str): ID opzionale tipologia risorsa oraria.
            resource_id (str): ID opzionale della singola sala fisica.
            exclude_reserved_resource_id (Optional[str]): Eventuale `ReservedResource.id` da escludere.
            unattended (bool): Se `True`, evita aperture browser interattive.
            layer1_only (bool): Se `True`, utilizza solo Layer 1 HTTP diretto.

        Returns:
            dict[str, Any]: Dizionario con `checked`, `available`, `available_resource_ids` e `available_resources`.
        """
        s_iso = start_date.isoformat() if hasattr(start_date, "isoformat") else str(start_date)[:10]
        e_iso = end_date.isoformat() if hasattr(end_date, "isoformat") else str(end_date)[:10]
        try:
            res = self._http().post(
                "/api/v1/pms/time-resources/availability",
                json={
                    "start_date": s_iso,
                    "end_date": e_iso,
                    "start_time": str(start_time or "09:00").strip()[:5],
                    "end_time": str(end_time or "18:00").strip()[:5],
                    "resource_type_id": str(resource_type_id or "").strip(),
                    "resource_id": str(resource_id or "").strip(),
                    "exclude_reserved_resource_id": exclude_reserved_resource_id,
                    "unattended": bool(unattended),
                    "layer1_only": bool(layer1_only),
                },
            )
            if isinstance(res, dict):
                return res
        except ServiceClientError as exc:
            return {
                "ok": False,
                "checked": False,
                "available": None,
                "available_resource_ids": [],
                "available_resources": [],
                "warning": str(exc),
            }
        return {
            "ok": False,
            "checked": False,
            "available": None,
            "available_resource_ids": [],
            "available_resources": [],
            "warning": "Risposta disponibilità sala meeting non valida.",
        }

    def get_reservation_metadata(
        self,
        *,
        force_refresh: bool = False,
        unattended: bool = True,
        layer1_only: bool = True,
    ) -> dict[str, Any]:
        """Recupera dal Server segmenti di mercato (`MarketSegments`) e tag (`Tags`) TeamSystem (`get_reservation_metadata`).

        Args:
            force_refresh (bool): Se `True`, ignora eventuali cache lato Server.
            unattended (bool): Se `True`, evita aperture browser interattive.
            layer1_only (bool): Se `True`, utilizza solo Layer 1 HTTP diretto.

        Returns:
            dict[str, Any]: Dizionario con `market_segments`, `tags` e `warning`.
        """
        try:
            res = self._http().get(
                "/api/v1/pms/reservation-metadata",
                params={
                    "force_refresh": "true" if force_refresh else "false",
                    "unattended": "true" if unattended else "false",
                    "layer1_only": "true" if layer1_only else "false",
                },
            )
            if isinstance(res, dict):
                return res
        except ServiceClientError as exc:
            return {
                "ok": False,
                "source": "fallback",
                "market_segments": [],
                "tags": [],
                "warning": str(exc),
            }
        return {
            "ok": False,
            "source": "fallback",
            "market_segments": [],
            "tags": [],
            "warning": "Risposta metadati prenotazione PMS non valida.",
        }

    def search_customers(
        self,
        query_text: str,
        *,
        customer_type: Optional[str] = None,
        limit: int = 15,
        unattended: bool = True,
        layer1_only: bool = True,
    ) -> dict[str, Any]:
        """Cerca anagrafiche clienti, aziende o agenzie su TeamSystem dal Server HTTP (`search_customers`).

        Args:
            query_text (str): Testo di ricerca (ragione sociale, nominativo, P.IVA o Codice Fiscale).
            customer_type (Optional[str]): Filtro opzionale `'COMPANY'` o `'PERSON'`.
            limit (int): Numero massimo risultati (`1..50`).
            unattended (bool): Se `True`, evita aperture browser interattive.
            layer1_only (bool): Se `True`, utilizza solo Layer 1 HTTP diretto.

        Returns:
            dict[str, Any]: Dizionario con `customers` e `warning`.
        """
        q_clean = str(query_text or "").strip()
        if len(q_clean) < 2:
            return {"ok": True, "source": "live", "customers": [], "warning": None}
        params: dict[str, Any] = {
            "q": q_clean,
            "limit": str(max(1, min(50, int(limit or 15)))),
            "unattended": "true" if unattended else "false",
            "layer1_only": "true" if layer1_only else "false",
        }
        if customer_type and str(customer_type).strip().upper() in ("COMPANY", "PERSON"):
            params["customer_type"] = str(customer_type).strip().upper()
        try:
            res = self._http().get("/api/v1/pms/customers/search", params=params)
            if isinstance(res, dict):
                return res
        except ServiceClientError as exc:
            return {
                "ok": False,
                "source": "fallback",
                "customers": [],
                "warning": str(exc),
            }
        return {
            "ok": False,
            "source": "fallback",
            "customers": [],
            "warning": "Risposta ricerca anagrafiche PMS non valida.",
        }
