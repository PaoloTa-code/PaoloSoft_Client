"""Modulo `microservices/clients/base.py` dedicato a base (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import os
import threading
from typing import Any, Callable, Optional
import uuid

import httpx

from core.config import (
    get_service_endpoint,
    get_service_timeout_seconds,
)
from microservices.common.http_client import ServiceHttpClient


def _resolve_thin_client_profile_settings(
    service_key: str,
) -> tuple[Optional[str], Optional[str], Optional[bool]]:
    """Risolve URL, token API e verifica TLS dal profilo Thin Client se attivo (`_resolve_thin_client_profile_settings`).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'email'`).

    Returns:
        tuple[Optional[str], Optional[str], Optional[bool]]: Tupla `(server_url_override, api_token, verify_tls)` o `(None, None, None)` se non in modalità Thin Client.
    """
    try:
        from api_sdk.client_config import (
            _has_module_spec,
            _is_local_http_url,
            get_active_server_profile,
            get_client_config_path,
            is_http_thin_client,
        )
    except ImportError:
        return None, None, None

    if not is_http_thin_client():
        return None, None, None

    profile = get_active_server_profile()
    env_url = (os.environ.get(f"PAOLOSOFT_{service_key.upper()}_URL") or "").strip().rstrip("/")
    cfg_exists = os.path.isfile(get_client_config_path())
    has_local_runtime = _has_module_spec("sqlalchemy") and _has_module_spec("core.db.engine")
    url_override: Optional[str] = None
    if not env_url and profile.server_url:
        if cfg_exists or (not has_local_runtime) or (not _is_local_http_url(profile.server_url)):
            url_override = profile.server_url.strip().rstrip("/")
    tok_override: Optional[str] = (profile.api_token or "").strip() or None
    return url_override, tok_override, bool(profile.verify_tls)

_OVERRIDE_LOCK = threading.RLock()
_TRANSPORT_OVERRIDES: dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport] = {}
_ASGI_IN_MEMORY_ENABLED: bool = False
_LAZY_ASGI_TRANSPORTS: dict[str, httpx.AsyncBaseTransport] = {}
_LAZY_TRANSPORT_FACTORY: Optional[Callable[[str], Optional[httpx.AsyncBaseTransport]]] = None


def register_lazy_asgi_transport_factory(
    factory: Optional[Callable[[str], Optional[httpx.AsyncBaseTransport]]],
) -> None:
    """Avvia, configura o prepara caricamento lazy ASGI trasporto factory (`register_lazy_asgi_transport_factory`) (dell'architettura Microservizi FastAPI).

    Args:
        factory (Optional[Callable[[str], Optional[httpx.AsyncBaseTransport]]]): Parametro relativo a factory (`factory`).
    """
    global _LAZY_TRANSPORT_FACTORY
    with _OVERRIDE_LOCK:
        _LAZY_TRANSPORT_FACTORY = factory
        _LAZY_ASGI_TRANSPORTS.clear()


def enable_in_memory_asgi_transports(enabled: bool = True) -> None:
    """Avvia, configura o prepara in memory ASGI trasporti (`enable_in_memory_asgi_transports`) (dell'architettura Microservizi FastAPI).

    Args:
        enabled (bool): Parametro relativo a abilitato (`enabled`).
    """
    global _ASGI_IN_MEMORY_ENABLED
    with _OVERRIDE_LOCK:
        _ASGI_IN_MEMORY_ENABLED = bool(enabled)
        if not _ASGI_IN_MEMORY_ENABLED:
            _LAZY_ASGI_TRANSPORTS.clear()


def is_in_memory_asgi_transports_enabled() -> bool:
    """Verifica la condizione relativa a in memory ASGI trasporti abilitato (`is_in_memory_asgi_transports_enabled`) (dell'architettura Microservizi FastAPI).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    with _OVERRIDE_LOCK:
        return _ASGI_IN_MEMORY_ENABLED


def _get_lazy_asgi_transport(service_key: str) -> Optional[httpx.AsyncBaseTransport]:
    """Recupera e restituisce caricamento lazy ASGI trasporto (`_get_lazy_asgi_transport`) (dell'architettura Microservizi FastAPI).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).

    Returns:
        Optional[httpx.AsyncBaseTransport]: Istanza di `Optional[httpx.AsyncBaseTransport]` risultante dall'esecuzione.
    """
    key = (service_key or "").strip().lower()
    with _OVERRIDE_LOCK:
        cached = _LAZY_ASGI_TRANSPORTS.get(key)
        factory = _LAZY_TRANSPORT_FACTORY
    if cached is not None:
        return cached
    if factory is None:
        return None
    tr = factory(key)
    if tr is not None:
        with _OVERRIDE_LOCK:
            _LAZY_ASGI_TRANSPORTS[key] = tr
    return tr


def set_service_transport_override(
    service_key: str,
    transport: Optional[httpx.BaseTransport | httpx.AsyncBaseTransport],
) -> None:
    """Imposta e aggiorna servizio trasporto sovrascrittura (`set_service_transport_override`) (dell'architettura Microservizi FastAPI).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).
        transport (Optional[httpx.BaseTransport | httpx.AsyncBaseTransport]): Parametro relativo a trasporto (`transport`).
    """
    key = (service_key or "").strip().lower()
    with _OVERRIDE_LOCK:
        if transport is None:
            _TRANSPORT_OVERRIDES.pop(key, None)
        else:
            _TRANSPORT_OVERRIDES[key] = transport


def has_service_transport_override(service_key: str) -> bool:
    """Verifica la condizione relativa a servizio trasporto sovrascrittura (`has_service_transport_override`) (dell'architettura Microservizi FastAPI).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    key = (service_key or "").strip().lower()
    with _OVERRIDE_LOCK:
        return key in _TRANSPORT_OVERRIDES


def clear_client_overrides() -> None:
    """Rimuove o azzera client sovrascritture (`clear_client_overrides`) (dell'architettura Microservizi FastAPI).
    """
    with _OVERRIDE_LOCK:
        _TRANSPORT_OVERRIDES.clear()


class BaseServiceClient:
    """Adattatore e client di integrazione `BaseServiceClient` per base servizio client (dell'architettura Microservizi FastAPI).

    Attributes:
        service_key: Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).
        _explicit_base_url: Indirizzo URL/URI per esplicito base URL (`_explicit_base_url`).
        _explicit_timeout: Parametro relativo a esplicito timeout (`_explicit_timeout`).
        _explicit_transport: Parametro relativo a esplicito trasporto (`_explicit_transport`).
        _explicit_api_token: Token API LAN esplicito assegnato al client (`_explicit_api_token`).
        _explicit_max_retries: Numero massimo di tentativi HTTP esplicito (`_explicit_max_retries`).
        _http_lock: Parametro relativo a HTTP lock di concorrenza (`_http_lock`).
        _cached_http_key (Optional[tuple[str, float, Any, Optional[str], bool, Optional[int]]]): Parametro relativo a in cache HTTP chiave (`_cached_http_key`).
        _cached_http_client (Optional[ServiceHttpClient]): Parametro relativo a in cache HTTP client (`_cached_http_client`).
    """

    def __init__(
        self,
        service_key: str,
        *,
        base_url: Optional[str] = None,
        timeout: Optional[float] = None,
        transport: Optional[httpx.BaseTransport | httpx.AsyncBaseTransport] = None,
        api_token: Optional[str] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        """Inizializza una nuova istanza di `BaseServiceClient` configurando lo stato interno e le dipendenze.

        Args:
            service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).
            base_url (Optional[str]): Indirizzo URL/URI per base URL (`base_url`).
            timeout (Optional[float]): Tempo massimo di attesa espresso in secondi.
            transport (Optional[httpx.BaseTransport | httpx.AsyncBaseTransport]): Parametro relativo a trasporto (`transport`).
            api_token (Optional[str]): Token API LAN esplicito opzionale per l'autenticazione verso il Server.
            max_retries (Optional[int]): Numero massimo di retry HTTP (es. `0` per health check rapidi).
        """
        self.service_key = (service_key or "").strip().lower()
        self._explicit_base_url = base_url.strip().rstrip("/") if base_url else None
        self._explicit_timeout = float(timeout) if timeout is not None else None
        self._explicit_transport = transport
        self._explicit_api_token = api_token.strip() if isinstance(api_token, str) and api_token.strip() else None
        self._explicit_max_retries = max(0, int(max_retries)) if max_retries is not None else None
        self._http_lock = threading.Lock()
        self._cached_http_key: Optional[tuple[str, float, Any, Optional[str], bool, Optional[int]]] = None
        self._cached_http_client: Optional[ServiceHttpClient] = None

    @property
    def base_url(self) -> str:
        """Esegue l'operazione di base URL (`base_url`) di `BaseServiceClient`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if self._explicit_base_url:
            return self._explicit_base_url
        thin_url, _, _ = _resolve_thin_client_profile_settings(self.service_key)
        return thin_url or get_service_endpoint(self.service_key)

    @property
    def timeout(self) -> float:
        """Esegue l'operazione di timeout (`timeout`) di `BaseServiceClient`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return self._explicit_timeout or get_service_timeout_seconds(self.service_key)

    def _http(self) -> ServiceHttpClient:
        """Esegue l'operazione di HTTP (`_http`) di `BaseServiceClient`.

        Returns:
            ServiceHttpClient: Istanza di `ServiceHttpClient` risultante dall'esecuzione.
        """
        thin_url, thin_token, thin_verify_tls = _resolve_thin_client_profile_settings(self.service_key)
        with _OVERRIDE_LOCK:
            transport = self._explicit_transport or _TRANSPORT_OVERRIDES.get(self.service_key)
            use_lazy_asgi = (
                transport is None
                and _ASGI_IN_MEMORY_ENABLED
                and self._explicit_base_url is None
                and thin_url is None
            )
        if use_lazy_asgi:
            transport = _get_lazy_asgi_transport(self.service_key)
        eff_url = self._explicit_base_url or thin_url or get_service_endpoint(self.service_key)
        eff_timeout = self.timeout
        eff_token = self._explicit_api_token or thin_token
        eff_verify_tls = True if thin_verify_tls is None else bool(thin_verify_tls)
        eff_max_retries = 2 if self._explicit_max_retries is None else self._explicit_max_retries
        cache_key = (eff_url, eff_timeout, transport, eff_token, eff_verify_tls, eff_max_retries)
        with self._http_lock:
            if self._cached_http_client is not None and self._cached_http_key == cache_key:
                return self._cached_http_client
            old_client = self._cached_http_client
            new_client = ServiceHttpClient(
                service_name=self.service_key,
                base_url=eff_url,
                timeout=eff_timeout,
                max_retries=eff_max_retries,
                transport=transport,
                api_token=eff_token,
                verify_tls=eff_verify_tls,
            )
            self._cached_http_key = cache_key
            self._cached_http_client = new_client
        if old_client is not None:
            old_client.close()
        return new_client

    def close(self) -> None:
        """Esegue l'operazione di chiusura (`close`) di `BaseServiceClient`."""
        with self._http_lock:
            old_client = self._cached_http_client
            self._cached_http_client = None
            self._cached_http_key = None
        if old_client is not None:
            old_client.close()

    def _request_with_progress_polling(
        self,
        method: str,
        path: str,
        *,
        progress_base_path: str,
        payload: Optional[dict[str, Any]] = None,
        params: Optional[dict[str, Any]] = None,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        default_total: int = 10,
        poll_interval_sec: float = 0.35,
        thread_name_prefix: str = "ServiceProgressPoller",
    ) -> dict[str, Any]:
        """Esegue l'operazione di richiesta con avanzamento polling (`_request_with_progress_polling`) di `BaseServiceClient`.

        Args:
            method (str): Parametro relativo a metodo (`method`).
            path (str): Percorso del file o della directory sul filesystem.
            progress_base_path (str): Percorso sul filesystem per avanzamento base percorso (`progress_base_path`).
            payload (Optional[dict[str, Any]]): Parametro relativo a payload (`payload`).
            params (Optional[dict[str, Any]]): Parametro relativo a parametri (`params`).
            progress_cb (Optional[Callable[[int, int, str], None]]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.
            default_total (int): Importo o valore economico per predefinito totale (`default_total`).
            poll_interval_sec (float): Parametro relativo a interrogazione periodica intervallo secondi / sezione (`poll_interval_sec`).
            thread_name_prefix (str): Parametro relativo a thread nome prefisso (`thread_name_prefix`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        upper = method.strip().upper()
        if progress_cb is None:
            if upper == "GET":
                return self._http().get(path, params=params)
            return self._http().post(path, json=payload, params=params)

        op_id = uuid.uuid4().hex
        req_payload = dict(payload) if isinstance(payload, dict) else payload
        req_params = dict(params) if isinstance(params, dict) else {}
        if upper == "POST" and isinstance(req_payload, dict):
            req_payload["operation_id"] = op_id
        else:
            req_params["operation_id"] = op_id

        stop_ev = threading.Event()
        drain_lock = threading.Lock()
        next_index = [0]

        def _drain_once() -> None:
            """Esegue l'operazione di svuotamento singola esecuzione (`_drain_once`) di `BaseServiceClient`."""
            with drain_lock:
                try:
                    data = self._http().get(
                        f"{progress_base_path.rstrip('/')}/{op_id}/progress",
                        params={"since": next_index[0]},
                        timeout=2.5,
                    )
                    if not isinstance(data, dict):
                        return
                    events = data.get("events")
                    if isinstance(events, list) and events:
                        for ev in events:
                            try:
                                progress_cb(
                                    int(ev.get("step", 0)),
                                    int(ev.get("total", default_total)),
                                    str(ev.get("message") or ""),
                                )
                            except Exception:
                                pass
                    raw_next = data.get("next_index")
                    if isinstance(raw_next, int) and raw_next >= next_index[0]:
                        next_index[0] = raw_next
                    elif isinstance(events, list):
                        next_index[0] += len(events)
                except Exception:
                    pass

        def _poll_loop() -> None:
            """Esegue l'operazione di interrogazione periodica ciclo di esecuzione (`_poll_loop`) di `BaseServiceClient`.
            """
            while not stop_ev.wait(poll_interval_sec):
                _drain_once()

        poller = threading.Thread(
            target=_poll_loop,
            daemon=True,
            name=f"{thread_name_prefix}-{op_id[:8]}",
        )
        poller.start()
        try:
            if upper == "GET":
                return self._http().get(path, params=req_params or None)
            return self._http().post(path, json=req_payload, params=req_params or None)
        finally:
            stop_ev.set()
            poller.join(timeout=1.0)
            _drain_once()

    def check_health(self, *, timeout: float = 3.0) -> dict[str, Any]:
        """Verifica e valida stato di salute (/health) (`check_health`) di `BaseServiceClient`.

        Args:
            timeout (float): Tempo massimo di attesa espresso in secondi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().health(timeout=timeout)
