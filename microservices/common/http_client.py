"""Modulo `microservices/common/http_client.py` dedicato a HTTP client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import asyncio
import atexit
from concurrent.futures import ThreadPoolExecutor
import logging
import threading
import time
import uuid
import weakref
from typing import Any, Optional

import httpx

from core.config import LAN_API_TOKEN_HEADER, get_lan_api_token
from core.error_location import SourceLocation, append_source_location, parse_source_location_tag
from core.exceptions import (
    ServiceApiError,
    ServiceClientError,
    ServiceUnavailableError,
)

logger = logging.getLogger(__name__)


class _SyncAsgiTransportAdapter(httpx.BaseTransport):
    """Modello ORM SQLAlchemy `_SyncAsgiTransportAdapter` per la persistenza di sincronizzazione ASGI trasporto adattatore (dell'architettura Microservizi FastAPI).

    Attributes:
        _async_transport: Parametro relativo a asincrono trasporto (`_async_transport`).
    """

    def __init__(self, async_transport: httpx.AsyncBaseTransport) -> None:
        """Inizializza una nuova istanza di `_SyncAsgiTransportAdapter` configurando lo stato interno e le dipendenze.

        Args:
            async_transport (httpx.AsyncBaseTransport): Parametro relativo a asincrono trasporto (`async_transport`).
        """
        self._async_transport = async_transport

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        """Gestisce l'evento o il callback relativo a richiesta (`handle_request`) di `_SyncAsgiTransportAdapter`.

        Args:
            request (httpx.Request): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).

        Returns:
            httpx.Response: Istanza di `httpx.Response` risultante dall'esecuzione.
        """
        async def _invoke() -> httpx.Response:
            """Esegue l'operazione di invocazione (`_invoke`) di `_SyncAsgiTransportAdapter`.

            Returns:
                httpx.Response: Istanza di `httpx.Response` risultante dall'esecuzione.
            """
            async_resp = await self._async_transport.handle_async_request(request)
            try:
                content = await async_resp.aread()
            finally:
                await async_resp.aclose()
            return httpx.Response(
                status_code=async_resp.status_code,
                headers=async_resp.headers,
                content=content,
                extensions=async_resp.extensions,
            )

        try:
            asyncio.get_running_loop()
            with ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(asyncio.run, _invoke()).result()
        except RuntimeError:
            return asyncio.run(_invoke())


_ACTIVE_HTTP_CLIENTS: "weakref.WeakSet[ServiceHttpClient]" = weakref.WeakSet()


def _close_all_active_http_clients() -> None:
    """Chiude, arresta o rilascia tutti gli elementi attivo HTTP client (`_close_all_active_http_clients`) (dell'architettura Microservizi FastAPI).
    """
    for client_wrapper in list(_ACTIVE_HTTP_CLIENTS):
        try:
            client_wrapper.close()
        except Exception:
            pass


atexit.register(_close_all_active_http_clients)


def _resolve_default_lan_api_token(explicit_token: Optional[str]) -> Optional[str]:
    """Risolve il token API LAN per le richieste HTTP dando priorità a `explicit_token` e al profilo Thin Client (`_resolve_default_lan_api_token`).

    Args:
        explicit_token (Optional[str]): Token esplicito passato al client HTTP, oppure `None`.

    Returns:
        Optional[str]: Token di autenticazione LAN risolto, oppure `None` se assente.
    """
    clean_explicit = explicit_token.strip() if isinstance(explicit_token, str) and explicit_token.strip() else None
    if clean_explicit:
        return clean_explicit
    try:
        from api_sdk.client_config import get_active_server_profile, is_http_thin_client

        if is_http_thin_client():
            prof_tok = (get_active_server_profile().api_token or "").strip()
            if prof_tok:
                return prof_tok
    except ImportError:
        pass
    return get_lan_api_token()


class ServiceHttpClient:
    """Adattatore e client di integrazione `ServiceHttpClient` per servizio HTTP client (dell'architettura Microservizi FastAPI).

    Attributes:
        service_name: Stringa o testo per servizio nome (`service_name`).
        base_url: Indirizzo URL/URI per base URL (`base_url`).
        timeout: Tempo massimo di attesa espresso in secondi.
        max_retries: Parametro relativo a massimo nuovi tentativi (`max_retries`).
        retry_backoff_sec: Parametro relativo a nuovo tentativo backoff secondi / sezione (`retry_backoff_sec`).
        api_token (Optional[str]): Token API LAN esplicito configurato per il client.
        verify_tls (bool): Indica se verificare il certificato TLS HTTPS del Server.
        _pool_lock: Parametro relativo a pool lock di concorrenza (`_pool_lock`).
        _pooled_clients (dict[float, httpx.Client]): Parametro relativo a pooled client (`_pooled_clients`).
        _transport (Optional[httpx.BaseTransport]): Parametro relativo a trasporto (`_transport`).
    """

    def __init__(
        self,
        service_name: str,
        base_url: str,
        *,
        timeout: float = 60.0,
        max_retries: int = 2,
        retry_backoff_sec: float = 0.25,
        transport: Optional[httpx.BaseTransport | httpx.AsyncBaseTransport] = None,
        api_token: Optional[str] = None,
        verify_tls: bool = True,
    ) -> None:
        """Inizializza una nuova istanza di `ServiceHttpClient` configurando lo stato interno e le dipendenze.

        Args:
            service_name (str): Stringa o testo per servizio nome (`service_name`).
            base_url (str): Indirizzo URL/URI per base URL (`base_url`).
            timeout (float): Tempo massimo di attesa espresso in secondi.
            max_retries (int): Parametro relativo a massimo nuovi tentativi (`max_retries`).
            retry_backoff_sec (float): Parametro relativo a nuovo tentativo backoff secondi / sezione (`retry_backoff_sec`).
            transport (Optional[httpx.BaseTransport | httpx.AsyncBaseTransport]): Parametro relativo a trasporto (`transport`).
            api_token (Optional[str]): Token API LAN esplicito opzionale per richieste client-server.
            verify_tls (bool): Se `False`, disattiva la verifica dei certificati TLS self-signed in LAN.
        """
        self.service_name = service_name
        self.base_url = (base_url or "").strip().rstrip("/")
        self.timeout = max(1.0, float(timeout))
        self.max_retries = max(0, int(max_retries))
        self.retry_backoff_sec = max(0.0, float(retry_backoff_sec))
        self.api_token = api_token.strip() if isinstance(api_token, str) and api_token.strip() else None
        self.verify_tls = bool(verify_tls)
        if isinstance(transport, httpx.AsyncBaseTransport) and not isinstance(transport, httpx.BaseTransport):
            self._transport: Optional[httpx.BaseTransport] = _SyncAsgiTransportAdapter(transport)
        else:
            self._transport = transport
        self._pool_lock = threading.Lock()
        self._pooled_clients: dict[float, httpx.Client] = {}
        _ACTIVE_HTTP_CLIENTS.add(self)

    def _build_request_headers(self, headers: Optional[dict[str, str]] = None) -> dict[str, str]:
        """Costruisce gli header HTTP comuni includendo `X-Request-ID` e l'eventuale token LAN (`_build_request_headers`).

        Args:
            headers (Optional[dict[str, str]]): Header aggiuntivi del chiamante.

        Returns:
            dict[str, str]: Mappa completa degli header da inviare nella richiesta HTTP.
        """
        req_headers = {"X-Request-ID": uuid.uuid4().hex[:12]}
        lan_token = _resolve_default_lan_api_token(self.api_token)
        if lan_token:
            req_headers[LAN_API_TOKEN_HEADER] = lan_token
        if headers:
            req_headers.update(headers)
        return req_headers

    def _build_client(self, timeout_override: Optional[float] = None) -> httpx.Client:
        """Costruisce e restituisce client (`_build_client`) di `ServiceHttpClient`.

        Args:
            timeout_override (Optional[float]): Parametro relativo a timeout sovrascrittura (`timeout_override`).

        Returns:
            httpx.Client: Istanza di `httpx.Client` risultante dall'esecuzione.
        """
        kwargs: dict[str, Any] = {
            "base_url": self.base_url,
            "timeout": timeout_override or self.timeout,
            "trust_env": False,
            "verify": self.verify_tls,
        }
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.Client(**kwargs)

    def _get_pooled_client(self, timeout_override: Optional[float] = None) -> httpx.Client:
        """Recupera e restituisce pooled client (`_get_pooled_client`) di `ServiceHttpClient`.

        Args:
            timeout_override (Optional[float]): Parametro relativo a timeout sovrascrittura (`timeout_override`).

        Returns:
            httpx.Client: Istanza di `httpx.Client` risultante dall'esecuzione.
        """
        eff_timeout = float(timeout_override or self.timeout)
        with self._pool_lock:
            existing = self._pooled_clients.get(eff_timeout)
            if existing is not None and not existing.is_closed:
                return existing
            created = self._build_client(timeout_override=eff_timeout)
            self._pooled_clients[eff_timeout] = created
            return created

    def close(self) -> None:
        """Esegue l'operazione di chiusura (`close`) di `ServiceHttpClient`."""
        with self._pool_lock:
            clients = list(self._pooled_clients.values())
            self._pooled_clients.clear()
        for client in clients:
            try:
                client.close()
            except Exception:
                pass

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
        retry_on_post: bool = False,
        allow_retries: bool = True,
        headers: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        """Esegue l'operazione di richiesta (`request`) di `ServiceHttpClient`.

        Args:
            method (str): Parametro relativo a metodo (`method`).
            path (str): Percorso del file o della directory sul filesystem.
            json (Any): Parametro relativo a JSON (`json`).
            params (Optional[dict[str, Any]]): Parametro relativo a parametri (`params`).
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.
            retry_on_post (bool): Parametro relativo a nuovo tentativo su post-elaborazione (`retry_on_post`).
            allow_retries (bool): Se `False`, disabilita i retry automatici (utile per health check rapidi).
            headers (Optional[dict[str, str]]): Parametro relativo a intestazioni (`headers`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.

        Raises:
            ServiceApiError: Se si verifica una condizione di errore gestita da `ServiceApiError`.
            ServiceUnavailableError: Se si verifica una condizione di errore gestita da `ServiceUnavailableError`.
        """
        req_headers = self._build_request_headers(headers)

        upper_method = method.strip().upper()
        attempts = 1 + (
            self.max_retries
            if (allow_retries and (upper_method in ("GET", "HEAD", "OPTIONS") or retry_on_post))
            else 0
        )
        last_exc: Optional[Exception] = None

        client = self._get_pooled_client(timeout_override=timeout)
        if True:
            for attempt in range(attempts):
                try:
                    resp = client.request(
                        upper_method,
                        path,
                        json=json,
                        params=params,
                        headers=req_headers,
                    )
                except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as exc:
                    last_exc = exc
                    if attempt + 1 < attempts:
                        time.sleep(self.retry_backoff_sec * (2**attempt))
                        continue
                    raise ServiceUnavailableError(
                        f"Servizio '{self.service_name}' non raggiungibile su {self.base_url}: {exc}",
                        service=self.service_name,
                        error_code="SERVICE_UNAVAILABLE",
                    ) from exc

                if resp.status_code in (502, 503, 504) and attempt + 1 < attempts:
                    time.sleep(self.retry_backoff_sec * (2**attempt))
                    continue

                if resp.status_code >= 400:
                    err_code = f"HTTP_{resp.status_code}"
                    err_msg = resp.text
                    details: dict[str, Any] = {}
                    try:
                        body = resp.json()
                        if isinstance(body, dict):
                            err_code = str(body.get("error_code") or err_code)
                            err_msg = str(body.get("message") or body.get("detail") or err_msg)
                            details = dict(body.get("details") or {})
                            remote_src = body.get("source_location") or details.get("source_location")
                            remote_loc = SourceLocation.from_dict(remote_src) or parse_source_location_tag(err_msg)
                            if remote_loc is not None:
                                details["source_location"] = remote_loc.to_dict()
                                details["source_location_remote"] = True
                                err_msg = append_source_location(err_msg, remote_loc)
                    except Exception:
                        pass
                    if resp.status_code in (502, 503, 504):
                        raise ServiceUnavailableError(
                            err_msg,
                            service=self.service_name,
                            status_code=resp.status_code,
                            error_code=err_code,
                            details=details,
                        )
                    raise ServiceApiError(
                        err_msg,
                        service=self.service_name,
                        status_code=resp.status_code,
                        error_code=err_code,
                        details=details,
                    )

                if not resp.content:
                    return {}
                try:
                    parsed = resp.json()
                    return parsed if isinstance(parsed, dict) else {"data": parsed}
                except Exception as exc:
                    raise ServiceApiError(
                        f"Risposta non JSON da '{self.service_name}': {exc}",
                        service=self.service_name,
                        status_code=resp.status_code,
                        error_code="INVALID_JSON",
                    ) from exc

        raise ServiceUnavailableError(
            f"Servizio '{self.service_name}' non raggiungibile: {last_exc}",
            service=self.service_name,
            error_code="SERVICE_UNAVAILABLE",
        )

    def get(self, path: str, *, params: Optional[dict[str, Any]] = None, timeout: Optional[float] = None) -> dict[str, Any]:
        """Esegue l'operazione di recupero (`get`) di `ServiceHttpClient`.

        Args:
            path (str): Percorso del file o della directory sul filesystem.
            params (Optional[dict[str, Any]]): Parametro relativo a parametri (`params`).
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self.request("GET", path, params=params, timeout=timeout)

    def post(
        self,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
        retry: bool = False,
    ) -> dict[str, Any]:
        """Esegue l'operazione di post-elaborazione (`post`) di `ServiceHttpClient`.

        Args:
            path (str): Percorso del file o della directory sul filesystem.
            json (Any): Parametro relativo a JSON (`json`).
            params (Optional[dict[str, Any]]): Parametro relativo a parametri (`params`).
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.
            retry (bool): Parametro relativo a nuovo tentativo (`retry`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self.request("POST", path, json=json, params=params, timeout=timeout, retry_on_post=retry)

    def put(self, path: str, *, json: Any = None, timeout: Optional[float] = None) -> dict[str, Any]:
        """Esegue l'operazione di aggiornamento (`put`) di `ServiceHttpClient`.

        Args:
            path (str): Percorso del file o della directory sul filesystem.
            json (Any): Parametro relativo a JSON (`json`).
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self.request("PUT", path, json=json, timeout=timeout)

    def patch(
        self,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        """Esegue l'operazione di aggiornamento parziale HTTP (`patch`) di `ServiceHttpClient`.

        Args:
            path (str): Percorso relativo dell'endpoint HTTP.
            json (Any): Body JSON opzionale della richiesta.
            params (Optional[dict[str, Any]]): Parametri query HTTP opzionali.
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario JSON restituito dal servizio.
        """
        return self.request("PATCH", path, json=json, params=params, timeout=timeout)

    def delete(
        self,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        """Esegue l'operazione di eliminazione (`delete`) di `ServiceHttpClient`.

        Args:
            path (str): Percorso del file o della directory sul filesystem.
            json (Any): Body JSON opzionale della richiesta.
            params (Optional[dict[str, Any]]): Parametri query HTTP opzionali.
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self.request("DELETE", path, json=json, params=params, timeout=timeout)

    def request_bytes(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> bytes:
        """Esegue una richiesta HTTP restituendo i byte binari grezzi della risposta (`request_bytes`).

        Args:
            method (str): Metodo HTTP (es. `'GET'`).
            path (str): Percorso relativo dell'endpoint HTTP.
            params (Optional[dict[str, Any]]): Parametri query opzionali.
            timeout (Optional[float]): Timeout massimo in secondi.
            headers (Optional[dict[str, str]]): Eventuali header aggiuntivi.

        Returns:
            bytes: Contenuto binario grezzo della risposta HTTP 2xx.

        Raises:
            ServiceApiError: Se il server risponde con HTTP 4xx/5xx.
            ServiceUnavailableError: Se la connessione o il servizio non sono raggiungibili.
        """
        req_headers = self._build_request_headers(headers)

        upper_method = method.strip().upper()
        attempts = 1 + (self.max_retries if upper_method in ("GET", "HEAD", "OPTIONS") else 0)
        client = self._get_pooled_client(timeout_override=timeout)
        last_exc: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                resp = client.request(
                    upper_method,
                    path,
                    params=params,
                    headers=req_headers,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.RemoteProtocolError) as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    time.sleep(self.retry_backoff_sec * (2**attempt))
                    continue
                raise ServiceUnavailableError(
                    f"Servizio '{self.service_name}' non raggiungibile su {self.base_url}: {exc}",
                    service=self.service_name,
                    error_code="SERVICE_UNAVAILABLE",
                ) from exc

            if resp.status_code in (502, 503, 504) and attempt + 1 < attempts:
                time.sleep(self.retry_backoff_sec * (2**attempt))
                continue

            if resp.status_code >= 400:
                err_code = f"HTTP_{resp.status_code}"
                err_msg = resp.text
                details: dict[str, Any] = {}
                try:
                    body = resp.json()
                    if isinstance(body, dict):
                        err_code = str(body.get("error_code") or err_code)
                        err_msg = str(body.get("message") or body.get("detail") or err_msg)
                        details = dict(body.get("details") or {})
                        remote_src = body.get("source_location") or details.get("source_location")
                        remote_loc = SourceLocation.from_dict(remote_src) or parse_source_location_tag(err_msg)
                        if remote_loc is not None:
                            details["source_location"] = remote_loc.to_dict()
                            details["source_location_remote"] = True
                            err_msg = append_source_location(err_msg, remote_loc)
                except Exception:
                    pass
                if resp.status_code in (502, 503, 504):
                    raise ServiceUnavailableError(
                        f"Servizio '{self.service_name}' temporaneamente non disponibile (HTTP {resp.status_code}): {err_msg}",
                        service=self.service_name,
                        status_code=resp.status_code,
                        error_code=err_code,
                        details=details,
                    )
                raise ServiceApiError(
                    err_msg,
                    service=self.service_name,
                    status_code=resp.status_code,
                    error_code=err_code,
                    details=details,
                )
            return bytes(resp.content)

        raise ServiceUnavailableError(
            f"Servizio '{self.service_name}' non raggiungibile: {last_exc}",
            service=self.service_name,
            error_code="SERVICE_UNAVAILABLE",
        )

    def health(self, *, timeout: float = 3.0) -> dict[str, Any]:
        """Esegue l'operazione di stato di salute (/health) (`health`) di `ServiceHttpClient`.

        Args:
            timeout (float): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self.request("GET", "/health", timeout=timeout, allow_retries=False)
