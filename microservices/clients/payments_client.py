"""Modulo `microservices/clients/payments_client.py` dedicato a pagamenti client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Optional

from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import ServiceClientError
from services.contracts.payments import (
    PaymentLinkResult,
    PaymentStatus,
    PaymentStatusResult,
)


class PaymentsServiceClient(BaseServiceClient):
    """Modello ORM SQLAlchemy `PaymentsServiceClient` per la persistenza di pagamenti servizio client (dell'architettura Microservizi FastAPI).
    """

    def __init__(self, **kwargs: Any) -> None:
        """Inizializza una nuova istanza di `PaymentsServiceClient` configurando lo stato interno e le dipendenze.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__("payments", **kwargs)

    def get_session_status(self) -> dict[str, Any]:
        """Recupera dal Server lo stato corrente di sessione e token Teya (`get_session_status`) di `PaymentsServiceClient`.

        Returns:
            dict[str, Any]: Stato completo comprensivo di `has_cached_token`, `has_sso_session` e `needs_renewal`.
        """
        return self._http().get("/api/v1/payments/session/status")

    def upload_session(
        self,
        *,
        provider_id: Optional[str] = "teya",
        auth_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        store_id: Optional[str] = None,
        company_id: Optional[str] = None,
        cookies: Optional[list[dict[str, Any]]] = None,
        origins: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        """Carica sul Server cookie SSO e/o token catturati dal client dopo CAPTCHA (`upload_session`) di `PaymentsServiceClient`.

        Args:
            provider_id (Optional[str]): Identificativo provider pagamenti.
            auth_token (Optional[str]): Token Bearer catturato dal profilo browser client.
            refresh_token (Optional[str]): Refresh token OAuth2 catturato.
            store_id (Optional[str]): Eventuale ID punto vendita Teya.
            company_id (Optional[str]): Eventuale ID azienda Teya.
            cookies (Optional[list[dict[str, Any]]]): Cookie catturati dal browser client (`id.teya.com` / `business.teya.com`).
            origins (Optional[list[dict[str, Any]]]): Storage locale associato per origine.

        Returns:
            dict[str, Any]: Esito della sincronizzazione sul server.
        """
        return self._http().post(
            "/api/v1/payments/session/upload",
            json={
                "provider_id": provider_id or "teya",
                "auth_token": auth_token,
                "refresh_token": refresh_token,
                "store_id": store_id,
                "company_id": company_id,
                "cookies": list(cookies or []),
                "origins": list(origins or []),
            },
        )

    def get_request_headers(self) -> dict[str, Any]:
        """Recupera dal Server gli header HTTP personalizzati di Teya Business (`get_request_headers`) di `PaymentsServiceClient`.

        Returns:
            dict[str, Any]: Risposta strutturata con `headers`, `fingerprint`, `count` e `headers_changed_since_session`.
        """
        return self._http().get("/api/v1/payments/headers")

    def save_request_headers(self, headers: dict[str, str]) -> dict[str, Any]:
        """Salva sul Server gli header HTTP personalizzati di Teya Business (`save_request_headers`) di `PaymentsServiceClient`.

        Args:
            headers (dict[str, str]): Mappa chiave-valore degli header HTTP personalizzati.

        Returns:
            dict[str, Any]: Risposta strutturata con gli header salvati e normalizzati.
        """
        return self._http().put("/api/v1/payments/headers", json={"headers": dict(headers or {})})

    def verify_session(
        self,
        *,
        headless: bool = True,
        unattended: bool = False,
        silent_only: bool = False,
        portal_url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        provider_id: Optional[str] = None,
        request_headers: Optional[dict[str, str]] = None,
    ) -> tuple[bool, str]:
        """Verifica o rinnova silenziosamente la sessione del gateway pagamenti (`verify_session`) di `PaymentsServiceClient`.

        Args:
            headless (bool): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, restituisce errore `TEYA_INTERACTIVE_LOGIN_REQUIRED` in caso di CAPTCHA.
            silent_only (bool): Se `True`, esegue solo rinnovo HTTP Layer 1 senza avviare Chromium.
            portal_url (Optional[str]): Indirizzo URL/URI per portale web URL (`portal_url`).
            username (Optional[str]): Parametro relativo a nome utente (`username`).
            password (Optional[str]): Parametro relativo a password (`password`).
            provider_id (Optional[str]): Identificativo univoco relativo a provider (`provider_id`).
            request_headers (Optional[dict[str, str]]): Eventuali header HTTP personalizzati in anteprima da usare durante la verifica.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        try:
            payload: Optional[dict[str, Any]] = None
            if (
                portal_url
                or username
                or password
                or provider_id
                or unattended
                or silent_only
                or request_headers is not None
            ):
                payload = {
                    "provider_id": provider_id,
                    "portal_url": portal_url,
                    "username": username,
                    "password": password,
                    "headless": headless,
                    "unattended": bool(unattended),
                    "silent_only": bool(silent_only),
                }
                if request_headers is not None:
                    payload["request_headers"] = dict(request_headers)
            res = self._http().post(
                "/api/v1/payments/session/verify",
                params={
                    "headless": headless,
                    "unattended": bool(unattended),
                    "silent_only": bool(silent_only),
                },
                json=payload,
            )
            return bool(res.get("ok")), str(res.get("message") or "")
        except ServiceClientError as exc:
            if getattr(exc, "error_code", "") == "TEYA_INTERACTIVE_LOGIN_REQUIRED":
                return False, f"TEYA_INTERACTIVE_LOGIN_REQUIRED: {exc}"
            return False, str(exc)

    def _post_with_progress(
        self,
        path: str,
        payload: dict[str, Any],
        progress_cb: Optional[Callable[[int, int, str], None]],
    ) -> dict[str, Any]:
        """Esegue l'operazione di post-elaborazione con avanzamento (`_post_with_progress`) di `PaymentsServiceClient`.

        Args:
            path (str): Percorso del file o della directory sul filesystem.
            payload (dict[str, Any]): Parametro relativo a payload (`payload`).
            progress_cb (Optional[Callable[[int, int, str], None]]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._request_with_progress_polling(
            "POST",
            path,
            progress_base_path="/api/v1/payments/operations",
            payload=payload,
            progress_cb=progress_cb,
            default_total=6,
            poll_interval_sec=0.35,
            thread_name_prefix="PaymentsProgressPoller",
        )

    def create_payment_link(
        self,
        *,
        amount: float,
        reference_text: str,
        expires_at: Optional[datetime] = None,
        quote_ref: str = "",
        guest_name: str = "",
        customer_email: Optional[str] = None,
        customer_phone: Optional[str] = None,
        headless: bool = True,
        unattended: bool = False,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> PaymentLinkResult:
        """Costruisce e restituisce pagamento link (`create_payment_link`) di `PaymentsServiceClient`.

        Args:
            amount (float): Importo monetario espresso in Euro.
            reference_text (str): Stringa o testo per riferimento testo (`reference_text`).
            expires_at (Optional[datetime]): Data o timestamp di riferimento per scadenza at (`expires_at`).
            quote_ref (str): Parametro relativo a preventivo riferimento (`quote_ref`).
            guest_name (str): Stringa o testo per ospite nome (`guest_name`).
            customer_email (Optional[str]): Parametro relativo a cliente email (`customer_email`).
            customer_phone (Optional[str]): Parametro relativo a cliente telefono (`customer_phone`).
            headless (bool): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, segnala `TEYA_INTERACTIVE_LOGIN_REQUIRED` in caso di CAPTCHA invece di aprire browser server.
            progress_cb (Optional[Callable[[int, int, str], None]]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PaymentLinkResult: Istanza di `PaymentLinkResult` risultante dall'esecuzione.
        """
        try:
            res = self._post_with_progress(
                "/api/v1/payments/links",
                {
                    "amount": amount,
                    "reference_text": reference_text,
                    "expires_at": expires_at.isoformat() if expires_at else None,
                    "quote_ref": quote_ref,
                    "guest_name": guest_name,
                    "customer_email": customer_email,
                    "customer_phone": customer_phone,
                    "headless": headless,
                    "unattended": bool(unattended),
                },
                progress_cb=progress_cb,
            )
        except ServiceClientError as exc:
            msg = (
                f"TEYA_INTERACTIVE_LOGIN_REQUIRED: {exc}"
                if getattr(exc, "error_code", "") == "TEYA_INTERACTIVE_LOGIN_REQUIRED"
                else str(exc)
            )
            return PaymentLinkResult(
                success=False,
                error_message=msg,
            )
        return PaymentLinkResult(
            success=bool(res.get("success")),
            payment_url=res.get("payment_url"),
            qr_code_url=res.get("qr_code_url"),
            error_message=res.get("error_message"),
            execution_time_sec=float(res.get("execution_time_sec") or 0.0),
        )

    def check_payment_status(
        self,
        *,
        payment_url: str,
        reference_text: str = "",
        amount: Optional[float] = None,
        guest_name: str = "",
        quote_ref: str = "",
        document_hash: Optional[str] = None,
        save_verification: bool = True,
        headless: bool = True,
        unattended: bool = False,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> PaymentStatusResult:
        """Verifica e valida pagamento stato (`check_payment_status`) di `PaymentsServiceClient`.

        Args:
            payment_url (str): URL completo del link di pagamento generato dal gateway.
            reference_text (str): Stringa o testo per riferimento testo (`reference_text`).
            amount (Optional[float]): Importo monetario espresso in Euro.
            guest_name (str): Stringa o testo per ospite nome (`guest_name`).
            quote_ref (str): Parametro relativo a preventivo riferimento (`quote_ref`).
            document_hash (Optional[str]): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
            save_verification (bool): Parametro relativo a salvataggio verifica pagamento (`save_verification`).
            headless (bool): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            unattended (bool): Se `True`, segnala `TEYA_INTERACTIVE_LOGIN_REQUIRED` in caso di CAPTCHA invece di aprire browser server.
            progress_cb (Optional[Callable[[int, int, str], None]]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PaymentStatusResult: Istanza di `PaymentStatusResult` risultante dall'esecuzione.
        """
        try:
            res = self._post_with_progress(
                "/api/v1/payments/status",
                {
                    "payment_url": payment_url,
                    "reference_text": reference_text,
                    "amount": amount,
                    "guest_name": guest_name,
                    "quote_ref": quote_ref,
                    "document_hash": document_hash,
                    "save_verification": save_verification,
                    "headless": headless,
                    "unattended": bool(unattended),
                },
                progress_cb=progress_cb,
            )
        except ServiceClientError as exc:
            msg = (
                f"TEYA_INTERACTIVE_LOGIN_REQUIRED: {exc}"
                if getattr(exc, "error_code", "") == "TEYA_INTERACTIVE_LOGIN_REQUIRED"
                else str(exc)
            )
            return PaymentStatusResult(
                status=PaymentStatus.UNKNOWN,
                is_paid=False,
                status_label="Errore verifica",
                error_message=msg,
            )
        try:
            status_enum = PaymentStatus(str(res.get("status") or "UNKNOWN"))
        except ValueError:
            status_enum = PaymentStatus.UNKNOWN
        return PaymentStatusResult(
            status=status_enum,
            is_paid=bool(res.get("is_paid")),
            status_label=str(res.get("status_label") or ""),
            transaction_id=res.get("transaction_id"),
            paid_at=res.get("paid_at"),
            paid_amount=res.get("paid_amount"),
            card_circuit=res.get("card_circuit"),
            card_last4=res.get("card_last4"),
            error_message=res.get("error_message"),
            execution_time_sec=float(res.get("execution_time_sec") or 0.0),
        )

    def get_verification(
        self,
        *,
        document_hash: Optional[str] = None,
        payment_url: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        """Recupera e restituisce verifica pagamento (`get_verification`) di `PaymentsServiceClient`.

        Args:
            document_hash (Optional[str]): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
            payment_url (Optional[str]): URL completo del link di pagamento generato dal gateway.

        Returns:
            Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        res = self._http().get(
            "/api/v1/payments/verifications",
            params={"document_hash": document_hash, "payment_url": payment_url},
        )
        return res.get("verification") if res.get("found") else None

    def save_verification(
        self,
        *,
        document_hash: str,
        payment_url: str,
        status: str,
        card_circuit: Optional[str] = None,
        card_last4: Optional[str] = None,
        paid_amount: Optional[float] = None,
        transaction_id: Optional[str] = None,
        paid_at: Optional[str] = None,
        verified_at_str: Optional[str] = None,
        gateway_name: Optional[str] = None,
    ) -> None:
        """Salva in modo persistente verifica pagamento (`save_verification`) di `PaymentsServiceClient`.

        Args:
            document_hash (str): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
            payment_url (str): URL completo del link di pagamento generato dal gateway.
            status (str): Stato contabile, operativo o del documento.
            card_circuit (Optional[str]): Parametro relativo a carta circuito (`card_circuit`).
            card_last4 (Optional[str]): Parametro relativo a carta ultime 4 cifre carta (`card_last4`).
            paid_amount (Optional[float]): Importo o valore economico per pagato importo (`paid_amount`).
            transaction_id (Optional[str]): Identificativo univoco relativo a transazione (`transaction_id`).
            paid_at (Optional[str]): Data o timestamp di riferimento per pagato at (`paid_at`).
            verified_at_str (Optional[str]): Stringa o testo per verificato at stringa (`verified_at_str`).
            gateway_name (Optional[str]): Stringa o testo per gateway di pagamento nome (`gateway_name`).
        """
        self._http().post(
            "/api/v1/payments/verifications",
            json={
                "document_hash": document_hash,
                "payment_url": payment_url,
                "status": status,
                "card_circuit": card_circuit,
                "card_last4": card_last4,
                "paid_amount": paid_amount,
                "transaction_id": transaction_id,
                "paid_at": paid_at,
                "verified_at_str": verified_at_str,
                "gateway_name": gateway_name,
            },
        )

    def get_config(self) -> dict[str, Any]:
        """Recupera e restituisce configurazione (`get_config`) di `PaymentsServiceClient`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().get("/api/v1/payments/config")

    def save_config(
        self,
        *,
        payment_gateway_provider: str = "teya",
        teya_url: str = "https://business.teya.com",
        teya_username: str = "",
        teya_password: Optional[str] = None,
        teya_default_description_template: str = "",
        payment_link_default_target: str = "total",
        payment_link_enabled_by_default: bool = False,
        teya_request_headers: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        """Salva in modo persistente configurazione (`save_config`) di `PaymentsServiceClient`.

        Args:
            payment_gateway_provider (str): Parametro relativo a pagamento gateway di pagamento provider (`payment_gateway_provider`).
            teya_url (str): Indirizzo URL/URI per Teya Business URL (`teya_url`).
            teya_username (str): Parametro relativo a Teya Business nome utente (`teya_username`).
            teya_password (Optional[str]): Parametro relativo a Teya Business password (`teya_password`).
            teya_default_description_template (str): Parametro relativo a Teya Business predefinito descrizione modello (template) (`teya_default_description_template`).
            payment_link_default_target (str): Parametro relativo a pagamento link predefinito destinazione / target (`payment_link_default_target`).
            payment_link_enabled_by_default (bool): Parametro relativo a pagamento link abilitato per predefinito (`payment_link_enabled_by_default`).
            teya_request_headers (Optional[dict[str, str]]): Eventuali header HTTP personalizzati per Teya Business.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        body: dict[str, Any] = {
            "payment_gateway_provider": payment_gateway_provider or "teya",
            "teya_url": teya_url or "https://business.teya.com",
            "teya_username": teya_username or "",
            "teya_password": teya_password if teya_password else None,
            "teya_default_description_template": (
                teya_default_description_template
                or "Soggiorno in {room_name} dal {check_in} al {check_out}, {guest_name}"
            ),
            "payment_link_default_target": payment_link_default_target or "total",
            "payment_link_enabled_by_default": bool(payment_link_enabled_by_default),
        }
        if teya_request_headers is not None:
            body["teya_request_headers"] = dict(teya_request_headers)
        return self._http().put("/api/v1/payments/config", json=body)

    def get_active_provider_display_name(self, session: Any = None) -> str:
        """Recupera e restituisce attivo provider visualizzazione nome (`get_active_provider_display_name`) di `PaymentsServiceClient`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        try:
            cfg = self.get_config()
            return str(cfg.get("active_provider_display_name") or "Online")
        except Exception:
            return "Online"
