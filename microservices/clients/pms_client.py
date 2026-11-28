"""Modulo `microservices/clients/pms_client.py` dedicato a PMS TeamSystem client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import ServiceClientError
from services.contracts.pms import (
    BasePmsClient,
    PmsCapabilities,
    PmsDepositCashDeskOption,
    PmsDepositEmitRequest,
    PmsDepositEmitResult,
    PmsDepositPaymentOption,
    PmsDepositPrepareRequest,
    PmsDepositPrepareResult,
    PmsInsertionResult,
    PmsOptionExpirationBatchResult,
    PmsOptionExpirationItemResult,
    PmsProgressCallback,
    PmsReservationRequest,
    RawBookingSearchQuery,
    RawCruscottoGuest,
    RawCruscottoOccupancyResult,
    RawCruscottoResource,
    RawHousekeepingSnapshot,
    RawScrapedAvailabilityResult,
    RawScrapedRoomOffer,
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

    def get_capabilities(self) -> PmsCapabilities:
        """Recupera dal Server HTTP le capacità del provider PMS attivo (`get_capabilities`) di `HttpPmsClientAdapter`.

        Returns:
            PmsCapabilities: Descrittore delle funzionalità supportate dal PMS configurato sul server.
        """
        return self._client.get_capabilities()

    def prepare_deposit(
        self,
        request: PmsDepositPrepareRequest,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsDepositPrepareResult:
        """Delega al Server HTTP la preparazione caparra e il controllo duplicati (`prepare_deposit`) di `HttpPmsClientAdapter`.

        Args:
            request (PmsDepositPrepareRequest): Parametri della prenotazione e importo previsto.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale per aggiornamenti progressivi.

        Returns:
            PmsDepositPrepareResult: Dati completi per la conferma operatore in PaoloSoft.
        """
        return self._client.prepare_deposit(request, progress_cb=progress_cb)

    def emit_deposit(
        self,
        request: PmsDepositEmitRequest,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsDepositEmitResult:
        """Delega al Server HTTP l'emissione della caparra o documento fiscale (`emit_deposit`) di `HttpPmsClientAdapter`.

        Args:
            request (PmsDepositEmitRequest): Dati confermati dell'emissione caparra/fiscale.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale per aggiornamenti progressivi.

        Returns:
            PmsDepositEmitResult: Esito dettagliato dell'operazione sul PMS.
        """
        return self._client.emit_deposit(request, progress_cb=progress_cb)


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
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> tuple[bool, str]:
        """Verifica e valida sessione (`verify_session`) di `PmsServiceClient`.

        Args:
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, opera in modalità non presidiata (schedulata) senza aprire finestre interattive su sfida CAPTCHA/2FA.
            config (Optional[Any]): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        try:
            payload = None
            if config is not None:
                payload = {
                    "provider": getattr(config, "provider", None),
                    "login_url": getattr(config, "login_url", None),
                    "username": getattr(config, "username", None),
                    "password": getattr(config, "password", None) or None,
                    "headless": getattr(config, "headless", headless),
                    "unattended": bool(unattended),
                }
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
                        }
                        for r in request.rooms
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
                    "existing_pms_code": request.existing_pms_code,
                    "convert_existing_option": request.convert_existing_option,
                    "payment_card_circuit": request.payment_card_circuit,
                    "payment_verified_amount": request.payment_verified_amount,
                    "payment_link_url": request.payment_link_url,
                    "payment_verified_at": request.payment_verified_at,
                    "payment_gateway_name": request.payment_gateway_name,
                    "caparra_amount": getattr(request, "caparra_amount", None),
                    "auto_confirm_deposit": request.auto_confirm_deposit,
                    "operator_confirmed_fiscal_emission": (
                        bool(operator_confirmed_fiscal_emission)
                        if operator_confirmed_fiscal_emission is not None
                        else bool(getattr(request, "operator_confirmed_fiscal_emission", False))
                    ),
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
            source_mode=str(res.get("source_mode") or "graphql"),
        )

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
            supports_direct_deposit_prepare=bool(res.get("supports_direct_deposit_prepare", False)),
            supports_direct_deposit_emit=bool(res.get("supports_direct_deposit_emit", False)),
            supported_fiscal_types=tuple(res.get("supported_fiscal_types") or ("NON_FISCAL",)),
            requires_cash_desk=bool(res.get("requires_cash_desk", True)),
            requires_payment_method=bool(res.get("requires_payment_method", True)),
            metadata=meta_tuple,
        )

    def prepare_deposit(
        self,
        request: PmsDepositPrepareRequest,
        *,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsDepositPrepareResult:
        """Invoca `POST /api/v1/pms/deposits/prepare` preparando casse, pagamenti e controllo duplicati (`prepare_deposit`) di `PmsServiceClient`.

        Args:
            request (PmsDepositPrepareRequest): Richiesta di preparazione caparra/documento fiscale.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale di avanzamento HTTP.

        Returns:
            PmsDepositPrepareResult: Riepilogo pronto per la conferma operatore in PaoloSoft.
        """
        res = self._request_with_progress(
            "POST",
            "/api/v1/pms/deposits/prepare",
            payload={
                "reservation_id": request.reservation_id,
                "reservation_code": request.reservation_code,
                "expected_amount": request.expected_amount,
                "payment_card_circuit": request.payment_card_circuit,
                "currency": request.currency,
            },
            progress_cb=progress_cb,
            default_total=3,
        )
        return PmsDepositPrepareResult(
            ok=bool(res.get("ok")),
            provider=str(res.get("provider") or "teamsystem"),
            reservation_id=str(res.get("reservation_id") or ""),
            reservation_code=str(res.get("reservation_code") or ""),
            main_guest_name=str(res.get("main_guest_name") or ""),
            customer_id=str(res.get("customer_id") or ""),
            customer_name=str(res.get("customer_name") or ""),
            amount=float(res["amount"]) if res.get("amount") is not None else None,
            amount_cents=int(res["amount_cents"]) if res.get("amount_cents") is not None else None,
            currency=str(res.get("currency") or "EUR"),
            equivalent_exists=bool(res.get("equivalent_exists")),
            existing_deposits=tuple(res.get("existing_deposits") or ()),
            cash_desks=tuple(
                PmsDepositCashDeskOption(
                    cash_desk_id=str(d.get("cash_desk_id") or ""),
                    code=str(d.get("code") or ""),
                    name=str(d.get("name") or ""),
                    hotel_date=d.get("hotel_date"),
                    supported_fiscal_types=tuple(d.get("supported_fiscal_types") or ()),
                )
                for d in (res.get("cash_desks") or [])
            ),
            recommended_cash_desk_id=res.get("recommended_cash_desk_id"),
            payment_methods=tuple(
                PmsDepositPaymentOption(
                    payment_id=str(p.get("payment_id") or ""),
                    name=str(p.get("name") or ""),
                    code=str(p.get("code") or ""),
                    sign=p.get("sign"),
                    is_recommended=bool(p.get("is_recommended")),
                )
                for p in (res.get("payment_methods") or [])
            ),
            recommended_payment_method_id=res.get("recommended_payment_method_id"),
            supported_fiscal_types=tuple(res.get("supported_fiscal_types") or ("NON_FISCAL",)),
            idempotency_key=str(res.get("idempotency_key") or ""),
            warnings=tuple(res.get("warnings") or ()),
            message=str(res.get("message") or ""),
            error_code=res.get("error_code"),
        )

    def emit_deposit(
        self,
        request: PmsDepositEmitRequest,
        *,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsDepositEmitResult:
        """Invoca `POST /api/v1/pms/deposits/emit` per creare bozza o emettere documento fiscale sul Server (`emit_deposit`) di `PmsServiceClient`.

        Args:
            request (PmsDepositEmitRequest): Dati confermati per l'emissione del documento PMS.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale di avanzamento HTTP.

        Returns:
            PmsDepositEmitResult: Risultato della creazione o emissione con numero documento.
        """
        res = self._request_with_progress(
            "POST",
            "/api/v1/pms/deposits/emit",
            payload={
                "amount": request.amount,
                "reservation_id": request.reservation_id,
                "reservation_code": request.reservation_code,
                "currency": request.currency,
                "fiscal_type": request.fiscal_type,
                "draft": bool(request.draft),
                "operator_confirmed_fiscal_emission": bool(request.operator_confirmed_fiscal_emission),
                "idempotency_key": request.idempotency_key,
                "cash_desk_id": request.cash_desk_id,
                "customer_id": request.customer_id,
                "payment_active_id": request.payment_active_id,
                "payment_card_circuit": request.payment_card_circuit,
                "note": request.note,
                "vat_id": request.vat_id,
                "scel_note": request.scel_note,
                "send_receipt_by_mail": request.send_receipt_by_mail,
                "allow_duplicate_override": bool(request.allow_duplicate_override),
            },
            progress_cb=progress_cb,
            default_total=3,
        )
        return PmsDepositEmitResult(
            ok=bool(res.get("ok")),
            provider=str(res.get("provider") or "teamsystem"),
            reservation_id=str(res.get("reservation_id") or ""),
            reservation_code=str(res.get("reservation_code") or ""),
            deposit_document_id=res.get("deposit_document_id"),
            document_number=res.get("document_number"),
            fiscal_type=str(res.get("fiscal_type") or "NON_FISCAL"),
            draft=bool(res.get("draft", True)),
            amount=float(res.get("amount") or 0.0),
            currency=str(res.get("currency") or "EUR"),
            idempotency_key=str(res.get("idempotency_key") or ""),
            idempotent_replay=bool(res.get("idempotent_replay", False)),
            duplicate_blocked=bool(res.get("duplicate_blocked", False)),
            message=str(res.get("message") or ""),
            error_code=res.get("error_code"),
            warnings=tuple(res.get("warnings") or ()),
        )
