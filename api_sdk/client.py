"""SDK HTTP puro e disaccoppiato per il Thin Client PaoloSoft (`api_sdk.client`)."""
from __future__ import annotations

import asyncio
import atexit
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import threading
import time
from typing import Any, Optional
import uuid
import weakref

import httpx

from api_sdk.client_config import ServerProfile, get_active_server_profile
from core.error_location import SourceLocation, append_source_location, parse_source_location_tag
from core.exceptions import ServiceApiError, ServiceUnavailableError

_LAN_TOKEN_HEADER = "X-PaoloSoft-Token"
_ACTIVE_SDK_SESSIONS: "weakref.WeakSet[_SdkHttpSession]" = weakref.WeakSet()
_SHARED_CLIENT_LOCK = threading.Lock()
_SHARED_API_CLIENT: Optional["PaoloSoftApiClient"] = None
_SHARED_API_SIGNATURE: Optional[tuple[str, str, bool]] = None


def _close_all_active_sdk_sessions() -> None:
    """Chiude tutte le sessioni HTTP SDK attive all'uscita del processo (`_close_all_active_sdk_sessions`)."""
    for sess in list(_ACTIVE_SDK_SESSIONS):
        try:
            sess.close()
        except Exception:
            pass


atexit.register(_close_all_active_sdk_sessions)


class _SdkSyncAsgiAdapter(httpx.BaseTransport):
    """Adattatore sincrono per trasporti `httpx.AsyncBaseTransport` nei test SDK (`_SdkSyncAsgiAdapter`).

    Attributes:
        _async_transport (httpx.AsyncBaseTransport): Trasporto ASGI asincrono da adattare.
    """

    def __init__(self, async_transport: httpx.AsyncBaseTransport) -> None:
        """Inizializza l'adattatore sincrono attorno a un trasporto ASGI asincrono (`_SdkSyncAsgiAdapter`).

        Args:
            async_transport (httpx.AsyncBaseTransport): Istanza trasporto asincrona.
        """
        self._async_transport = async_transport

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        """Esegue in modo sincrono una richiesta HTTP verso il trasporto ASGI (`handle_request`).

        Args:
            request (httpx.Request): Richiesta `httpx` in uscita.

        Returns:
            httpx.Response: Risposta HTTP completa letta in memoria.
        """
        async def _invoke() -> httpx.Response:
            """Invoca il trasporto ASGI in event loop dedicato (`_invoke`).

            Returns:
                httpx.Response: Risposta HTTP serializzata.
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


class _SdkHttpSession:
    """Client HTTP `httpx` puro con retry, autenticazione LAN token ed envelope errori (`_SdkHttpSession`).

    Attributes:
        service_name (str): Nome logico del sottoservizio.
        base_url (str): URL base del Server PaoloSoft.
        api_token (str): Token API LAN opzionale per header `X-PaoloSoft-Token`.
        timeout (float): Timeout di default delle richieste HTTP in secondi.
    """

    def __init__(
        self,
        service_name: str,
        base_url: str,
        *,
        api_token: str = "",
        timeout: float = 60.0,
        max_retries: int = 2,
        retry_backoff_sec: float = 0.2,
        verify_tls: bool = True,
        transport: Optional[httpx.BaseTransport | httpx.AsyncBaseTransport] = None,
    ) -> None:
        """Inizializza la sessione HTTP per un sottoservizio del Server (`_SdkHttpSession`).

        Args:
            service_name (str): Chiave del servizio (`'core_api'`, `'pms'`, ecc.).
            base_url (str): URL base del Server.
            api_token (str): Token API LAN decifrato opzionale.
            timeout (float): Timeout massimo HTTP in secondi.
            max_retries (int): Tentativi extra automatici su GET/5xx transitori.
            retry_backoff_sec (float): Intervallo base di backoff esponenziale.
            verify_tls (bool): Abilita verifica certificati HTTPS.
            transport (Optional[httpx.BaseTransport | httpx.AsyncBaseTransport]): Trasporto mock/ASGI opzionale.
        """
        self.service_name = service_name
        self.base_url = (base_url or "http://127.0.0.1:27400").strip().rstrip("/") or "http://127.0.0.1:27400"
        self.api_token = (api_token or "").strip()
        self.timeout = max(1.0, float(timeout))
        self.max_retries = max(0, int(max_retries))
        self.retry_backoff_sec = max(0.0, float(retry_backoff_sec))
        self.verify_tls = bool(verify_tls)
        if isinstance(transport, httpx.AsyncBaseTransport) and not isinstance(transport, httpx.BaseTransport):
            self._transport: Optional[httpx.BaseTransport] = _SdkSyncAsgiAdapter(transport)
        else:
            self._transport = transport
        self._lock = threading.Lock()
        self._pooled_client: Optional[httpx.Client] = None
        _ACTIVE_SDK_SESSIONS.add(self)

    def _client(self, timeout_override: Optional[float] = None) -> httpx.Client:
        """Restituisce l'unico `httpx.Client` condiviso della sessione SDK (`_client`).

        Args:
            timeout_override (Optional[float]): Parametro mantenuto per retrocompatibilità; il timeout effettivo è passato per richiesta.

        Returns:
            httpx.Client: Istanza `httpx.Client` aperta e configurata.
        """
        _ = timeout_override
        with self._lock:
            existing = self._pooled_client
            if existing is not None and not existing.is_closed:
                return existing
            kwargs: dict[str, Any] = {
                "base_url": self.base_url,
                "timeout": self.timeout,
                "trust_env": False,
                "verify": self.verify_tls,
            }
            if self._transport is not None:
                kwargs["transport"] = self._transport
            created = httpx.Client(**kwargs)
            self._pooled_client = created
            return created

    def close(self) -> None:
        """Chiude il client `httpx` mantenuto in cache (`close`)."""
        with self._lock:
            cl = self._pooled_client
            self._pooled_client = None
        if cl is not None:
            try:
                cl.close()
            except Exception:
                pass

    def _raise_for_status(self, resp: httpx.Response) -> None:
        """Converte qualsiasi risposta HTTP >= 400 in eccezione di dominio strutturata preservando `[file:riga:carattere]` (`_raise_for_status`).

        Args:
            resp (httpx.Response): Risposta HTTP ricevuta dal Server.

        Raises:
            ServiceUnavailableError: Per gateway timeout/bad gateway (502/503/504).
            ServiceApiError: Per tutti gli errori API 4xx/5xx.
        """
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

    def _send_raw(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
        retry_on_write: bool = False,
    ) -> httpx.Response:
        """Esegue la chiamata HTTP raw con retry automatico sugli errori di rete (`_send_raw`).

        Args:
            method (str): Verbo HTTP (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`).
            path (str): Percorso endpoint relativo al Server.
            json (Any): Body JSON opzionale.
            params (Optional[dict[str, Any]]): Parametri query HTTP.
            timeout (Optional[float]): Timeout massimo in secondi.
            retry_on_write (bool): Se `True`, ripete anche richieste non idempotenti su 502/503/504.

        Returns:
            httpx.Response: Risposta HTTP 2xx verificata.

        Raises:
            ServiceUnavailableError: Se il Server non è raggiungibile.
        """
        headers = {"X-Request-ID": uuid.uuid4().hex[:12]}
        if self.api_token:
            headers[_LAN_TOKEN_HEADER] = self.api_token
        upper = method.strip().upper()
        attempts = 1 + (self.max_retries if (upper in ("GET", "HEAD", "OPTIONS") or retry_on_write) else 0)
        client = self._client()
        eff_timeout = max(1.0, float(timeout or self.timeout))
        last_exc: Optional[Exception] = None

        for attempt in range(attempts):
            try:
                resp = client.request(
                    upper,
                    path,
                    json=json,
                    params=params,
                    headers=headers,
                    timeout=eff_timeout,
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
                self._raise_for_status(resp)
            return resp

        raise ServiceUnavailableError(
            f"Servizio '{self.service_name}' non raggiungibile: {last_exc}",
            service=self.service_name,
            error_code="SERVICE_UNAVAILABLE",
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        """Invia una richiesta HTTP e decodifica la risposta JSON (`request`).

        Args:
            method (str): Verbo HTTP.
            path (str): Percorso endpoint.
            json (Any): Payload JSON opzionale.
            params (Optional[dict[str, Any]]): Parametri query opzionali.
            timeout (Optional[float]): Timeout massimo in secondi.

        Returns:
            Any: Struttura dati JSON deserializzata.
        """
        resp = self._send_raw(method, path, json=json, params=params, timeout=timeout)
        if not resp.content:
            return {}
        try:
            return resp.json()
        except Exception as exc:
            raise ServiceApiError(
                f"Risposta JSON non valida da '{self.service_name}': {exc}",
                service=self.service_name,
                status_code=resp.status_code,
                error_code="INVALID_JSON",
            ) from exc

    def request_bytes(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> bytes:
        """Invia una richiesta HTTP restituendo il payload binario grezzo (`request_bytes`).

        Args:
            method (str): Metodo HTTP.
            path (str): Percorso endpoint.
            params (Optional[dict[str, Any]]): Parametri query opzionali.
            timeout (Optional[float]): Timeout massimo in secondi.

        Returns:
            bytes: Contenuto binario scaricato dal Server.
        """
        return bytes(self._send_raw(method, path, params=params, timeout=timeout).content)


class _BaseSdkModule:
    """Classe base comune ai moduli funzionali dell'SDK (`_BaseSdkModule`).

    Attributes:
        _http (_SdkHttpSession): Sessione HTTP configurata verso il Server.
    """

    def __init__(self, http: _SdkHttpSession) -> None:
        """Inizializza il modulo SDK con la sessione HTTP sottostante (`_BaseSdkModule`).

        Args:
            http (_SdkHttpSession): Trasporto HTTP verso il Server unificato.
        """
        self._http = http

    def check_health(self, *, timeout: float = 3.0) -> dict[str, Any]:
        """Controlla `/health` del servizio (`check_health`).

        Args:
            timeout (float): Timeout HTTP massimo in secondi.

        Returns:
            dict[str, Any]: Stato di salute riportato dal Server.
        """
        return self._http.request("GET", "/health", timeout=timeout)

    def close(self) -> None:
        """Chiude la sessione HTTP del modulo (`close`)."""
        self._http.close()


class _CoreSdkModule(_BaseSdkModule):
    """Modulo SDK per System, Quotes, Catalogs, Settings, Sessions/Locks, Scheduler e Breakfast (`_CoreSdkModule`)."""

    def system_health(self, *, timeout: float = 4.0) -> dict[str, Any]:
        """Recupera lo stato aggregato di tutti i servizi Server (`system_health`).

        Args:
            timeout (float): Timeout massimo in secondi.

        Returns:
            dict[str, Any]: Stato aggregato `/api/v1/system/health`.
        """
        return self._http.request("GET", "/api/v1/system/health", timeout=timeout)

    def get_system_compatibility(self, *, timeout: float = 4.0) -> dict[str, Any]:
        """Esegue l'handshake di compatibilità Client-Server (`/api/v1/system/compatibility`).

        Args:
            timeout (float): Timeout HTTP in secondi.

        Returns:
            dict[str, Any]: Versione protocollo, backend DB e capacità disponibili.
        """
        return self._http.request("GET", "/api/v1/system/compatibility", timeout=timeout)

    def list_system_backups(self) -> list[dict[str, Any]]:
        """Elenca i backup disponibili sul Server (`list_system_backups`).

        Returns:
            list[dict[str, Any]]: Lista backup ordinata per data decrescente.
        """
        res = self._http.request("GET", "/api/v1/system/backups")
        return list(res.get("backups") or []) if isinstance(res, dict) else []

    def trigger_system_backup(self) -> dict[str, Any]:
        """Avvia immediatamente un backup online sul Server (`trigger_system_backup`).

        Returns:
            dict[str, Any]: Dettagli file di backup prodotto.
        """
        return self._http.request("POST", "/api/v1/system/backups")

    def restore_system_backup(self, filename: str, *, confirm_restore: bool = False) -> dict[str, Any]:
        """Richiede al Server il ripristino di un backup previo flag di conferma (`restore_system_backup`).

        Args:
            filename (str): Nome esatto del file `.fbk` o `.db` su Server.
            confirm_restore (bool): Conferma esplicita dell'operatore.

        Returns:
            dict[str, Any]: Risultato ripristino.
        """
        return self._http.request(
            "POST",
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
        """Genera un bundle pairing `.psconnect` dal Server (`create_pairing_bundle`).

        Args:
            server_url (Optional[str]): URL esplicito opzionale da scrivere nel bundle.
            rotate_token (bool): Se `True`, ruota il token API LAN.
            port (int): Porta TCP del Server.

        Returns:
            dict[str, Any]: Dizionario con `pairing` e `psconnect_json`.
        """
        return self._http.request(
            "POST",
            "/api/v1/system/pairing-code",
            json={"server_url": server_url, "rotate_token": bool(rotate_token), "port": int(port)},
        )

    def get_system_admin(self) -> dict[str, Any]:
        """Legge i parametri di amministrazione rete del Server (`get_system_admin`).

        Returns:
            dict[str, Any]: Stato `bind_host`, IP LAN suggerito, scheduler e stato token.
        """
        return self._http.request("GET", "/api/v1/system/admin")

    def update_system_admin(self, **kwargs: Any) -> dict[str, Any]:
        """Aggiorna le impostazioni amministrative del Server (`update_system_admin`).

        Args:
            **kwargs (Any): Campi ammessi da `SystemAdminUpdateSchema`.

        Returns:
            dict[str, Any]: Stato aggiornato dal Server.
        """
        return self._http.request("PUT", "/api/v1/system/admin", json=kwargs)

    # -- Quotes & Guests & Options --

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
        """Elenca preventivi e conferme dal Server (`list_quotes`).

        Args:
            search (Optional[str]): Testo filtro opzionale.
            document_type (Optional[str]): Filtro `'Q'` o `'C'`.
            status_id (Optional[int]): Filtro ID stato catalogo.
            only_options (bool): Se `True`, restituisce solo le opzioni PMS.
            limit (int): Numero massimo risultati.
            offset (int): Offset paginazione.

        Returns:
            list[dict[str, Any]]: Lista documenti sintetici.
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
        res = self._http.request("GET", "/api/v1/quotes", params=params)
        return list(res.get("documents") or []) if isinstance(res, dict) else []

    def peek_next_progressive(self, kind: str = "Q") -> dict[str, Any]:
        """Consulta il prossimo progressivo senza incrementarlo (`peek_next_progressive`).

        Args:
            kind (str): Tipologia `'Q'` o `'C'`.

        Returns:
            dict[str, Any]: Prossimo numero e preview codice hash.
        """
        return self._http.request("GET", "/api/v1/quotes/next-progressive", params={"kind": kind})

    def get_quote(self, doc_id: int) -> dict[str, Any]:
        """Carica l'intero documento preventivo/conferma dal Server (`get_quote`).

        Args:
            doc_id (int): ID del documento.

        Returns:
            dict[str, Any]: Documento serializzato completo.
        """
        res = self._http.request("GET", f"/api/v1/quotes/{int(doc_id)}")
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def get_quote_by_hash(self, hash_id: str) -> dict[str, Any]:
        """Carica un documento tramite codice hash (`get_quote_by_hash`).

        Args:
            hash_id (str): Codice hash (es. `'P2026-0001'`).

        Returns:
            dict[str, Any]: Documento serializzato completo.
        """
        res = self._http.request("GET", f"/api/v1/quotes/by-hash/{hash_id}")
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def preview_quote(
        self,
        document: dict[str, Any],
        *,
        use_saved_city_tax_policy: bool = False,
    ) -> dict[str, Any]:
        """Calcola totali e Tassa di Soggiorno sul backend e restituisce l'anteprima HTML renderizzata (`preview_quote`).

        Args:
            document (dict[str, Any]): Payload JSON completo del documento da calcolare e renderizzare.
            use_saved_city_tax_policy (bool): Se `True`, usa lo snapshot `city_tax_policy` nel payload anziché le impostazioni comunali correnti.

        Returns:
            dict[str, Any]: Risposta JSON contenente `ok`, `html` e `totals`.
        """
        res = self._http.request(
            "POST",
            "/api/v1/quotes/preview",
            json={
                "document": document,
                "use_saved_city_tax_policy": bool(use_saved_city_tax_policy),
            },
        )
        return dict(res) if isinstance(res, dict) else {}

    def save_quote(
        self,
        document: dict[str, Any],
        *,
        doc_id: Optional[int] = None,
        assign_progressive: bool = True,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Crea o aggiorna un documento tramite REST API (`save_quote`).

        Args:
            document (dict[str, Any]): Payload JSON completo del documento.
            doc_id (Optional[int]): Se valorizzato esegue `PUT`, altrimenti `POST`.
            assign_progressive (bool): Se `True`, assegna progressivo automatico in creazione.
            session_id (Optional[str]): Sessione client per tracciamento concorrenza.

        Returns:
            dict[str, Any]: Documento persistito e riletto dal Server.
        """
        payload = {
            "document": document,
            "assign_progressive": bool(assign_progressive),
            "session_id": session_id,
        }
        if doc_id is not None:
            res = self._http.request("PUT", f"/api/v1/quotes/{int(doc_id)}", json=payload)
        else:
            res = self._http.request("POST", "/api/v1/quotes", json=payload)
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def delete_quote(self, doc_id: int) -> bool:
        """Elimina un documento sul Server (`delete_quote`).

        Args:
            doc_id (int): ID documento da eliminare.

        Returns:
            bool: `True` se eliminato correttamente.
        """
        res = self._http.request("DELETE", f"/api/v1/quotes/{int(doc_id)}")
        return bool(res.get("ok")) if isinstance(res, dict) else False

    def patch_quote_status(
        self,
        doc_id: int,
        *,
        status_id: Optional[int] = None,
        dispatch_channel: Optional[str] = None,
        recipient_contact: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna stato catalogo o canale di invio (`patch_quote_status`).

        Args:
            doc_id (int): ID documento.
            status_id (Optional[int]): Nuovo ID stato.
            dispatch_channel (Optional[str]): Canale recapito (`'email'`, `'whatsapp'`).
            recipient_contact (Optional[str]): Contatto destinatario.

        Returns:
            dict[str, Any]: Risultato aggiornamento.
        """
        return self._http.request(
            "PATCH",
            f"/api/v1/quotes/{int(doc_id)}/status",
            json={
                "status_id": status_id,
                "dispatch_channel": dispatch_channel,
                "recipient_contact": recipient_contact,
            },
        )

    def patch_quote_series_group_pms(
        self,
        doc_id: int,
        group_id: int,
        *,
        pms_reservation_code: Optional[str] = None,
        pms_insertion_notes: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna sul Server lo stato PMS di un singolo gruppo di una Serie (`patch_quote_series_group_pms`).

        Args:
            doc_id (int): Chiave primaria del documento Serie di Gruppi.
            group_id (int): Chiave primaria del gruppo (`document_groups.id`).
            pms_reservation_code (Optional[str]): Codice prenotazione TeamSystem assegnato.
            pms_insertion_notes (Optional[str]): Note di esito inserimento PMS.

        Returns:
            dict[str, Any]: Risposta JSON dal Server con metadati PMS aggiornati.
        """
        return self._http.request(
            "PATCH",
            f"/api/v1/quotes/{int(doc_id)}/groups/{int(group_id)}/pms",
            json={
                "pms_reservation_code": pms_reservation_code,
                "pms_insertion_notes": pms_insertion_notes,
            },
        )

    def duplicate_quote(self, doc_id: int, *, target_kind: Optional[str] = None) -> dict[str, Any]:
        """Duplica un documento sul Server (`duplicate_quote`).

        Args:
            doc_id (int): ID del documento sorgente.
            target_kind (Optional[str]): Tipologia clone opzionale (`'Q'` o `'C'`).

        Returns:
            dict[str, Any]: Nuovo documento creato.
        """
        body = {"target_kind": target_kind} if target_kind else None
        res = self._http.request("POST", f"/api/v1/quotes/{int(doc_id)}/duplicate", json=body)
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def convert_quote_to_confirmation(self, doc_id: int) -> dict[str, Any]:
        """Converte un preventivo in conferma ufficiale sul Server (`convert_quote_to_confirmation`).

        Args:
            doc_id (int): ID preventivo di origine.

        Returns:
            dict[str, Any]: Nuova conferma creata.
        """
        res = self._http.request("POST", f"/api/v1/quotes/{int(doc_id)}/convert")
        return dict(res.get("document") or {}) if isinstance(res, dict) else {}

    def upload_quote_archive(
        self,
        doc_id: int,
        *,
        filename: str,
        content_bytes: bytes,
        target: str = "primary",
    ) -> dict[str, Any]:
        """Archivia sul Server i byte di un PDF o DOCX generato (`upload_quote_archive`).

        Args:
            doc_id (int): ID documento associato.
            filename (str): Nome del file archiviato.
            content_bytes (bytes): Byte grezzi del file.
            target (str): Target archivio (`'primary'` o `'secondary'`).

        Returns:
            dict[str, Any]: Conferma archiviazione.
        """
        b64 = base64.b64encode(content_bytes).decode("ascii")
        return self._http.request(
            "POST",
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
            doc_id (int): ID documento.
            filename (str): Nome sicuro file archiviato.
            target (str): Target archivio (`'primary'` o `'secondary'`).

        Returns:
            bytes: Byte binari del file.
        """
        return self._http.request_bytes(
            "GET",
            f"/api/v1/quotes/{int(doc_id)}/archive/download",
            params={"filename": filename, "target": target},
        )

    def list_guests(self, *, search: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        """Ricerca ospiti in anagrafica Server (`list_guests`).

        Args:
            search (Optional[str]): Termine opzionale di ricerca.
            limit (int): Numero massimo risultati.

        Returns:
            list[dict[str, Any]]: Lista ospiti.
        """
        params: dict[str, Any] = {"limit": int(limit)}
        if search:
            params["search"] = search
        res = self._http.request("GET", "/api/v1/quotes/guests", params=params)
        return list(res.get("guests") or []) if isinstance(res, dict) else []

    def upsert_guest(
        self,
        first_name: str,
        last_name: str,
        *,
        email: Optional[str] = None,
        phone: Optional[str] = None,
    ) -> dict[str, Any]:
        """Inserisce o aggiorna un ospite sul Server (`upsert_guest`).

        Args:
            first_name (str): Nome ospite.
            last_name (str): Cognome ospite.
            email (Optional[str]): Email opzionale.
            phone (Optional[str]): Telefono opzionale.

        Returns:
            dict[str, Any]: Ospite salvato.
        """
        res = self._http.request(
            "POST",
            "/api/v1/quotes/guests",
            json={"first_name": first_name, "last_name": last_name, "email": email, "phone": phone},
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
        """Aggiorna un ospite esistente (`update_guest`).

        Args:
            guest_id (int): ID ospite.
            first_name (str): Nome aggiornato.
            last_name (str): Cognome aggiornato.
            email (Optional[str]): Email aggiornata.
            phone (Optional[str]): Telefono aggiornato.

        Returns:
            dict[str, Any]: Ospite aggiornato.
        """
        res = self._http.request(
            "PUT",
            f"/api/v1/quotes/guests/{int(guest_id)}",
            json={"first_name": first_name, "last_name": last_name, "email": email, "phone": phone},
        )
        return dict(res.get("guest") or {}) if isinstance(res, dict) else {}

    def list_option_expirations(self, *, only_expired: bool = False) -> list[dict[str, Any]]:
        """Elenca le scadenze opzioni PMS registrate (`list_option_expirations`).

        Args:
            only_expired (bool): Filtra sole opzioni scadute.

        Returns:
            list[dict[str, Any]]: Voci ledger opzioni.
        """
        res = self._http.request("GET", "/api/v1/quotes/options", params={"only_expired": bool(only_expired)})
        return list(res.get("options") or []) if isinstance(res, dict) else []

    def update_option_status(
        self,
        doc_hash: str,
        *,
        pms_status: Optional[str] = None,
        dispatch_channel: Optional[str] = None,
        recipient_contact: Optional[str] = None,
    ) -> dict[str, Any]:
        """Aggiorna stato opzione PMS sul Server (`update_option_status`).

        Args:
            doc_hash (str): Hash documento opzione.
            pms_status (Optional[str]): Nuovo stato PMS.
            dispatch_channel (Optional[str]): Canale notifica.
            recipient_contact (Optional[str]): Contatto destinatario.

        Returns:
            dict[str, Any]: Risultato aggiornamento.
        """
        return self._http.request(
            "PATCH",
            f"/api/v1/quotes/options/{doc_hash}/status",
            json={
                "pms_status": pms_status,
                "dispatch_channel": dispatch_channel,
                "recipient_contact": recipient_contact,
            },
        )

    # -- Catalogs & Languages --

    def get_catalogs_bootstrap(self) -> dict[str, Any]:
        """Recupera l'intero pacchetto di bootstrap cataloghi, lingue e impostazioni (`get_catalogs_bootstrap`).

        Returns:
            dict[str, Any]: Snapshot completo dei cataloghi Server.
        """
        return self._http.request("GET", "/api/v1/catalogs/bootstrap")

    def list_languages(self) -> list[dict[str, Any]]:
        """Elenca le lingue supportate (`list_languages`).

        Returns:
            list[dict[str, Any]]: Elenco ordinato lingue.
        """
        res = self._http.request("GET", "/api/v1/catalogs/languages")
        return list(res.get("languages") or []) if isinstance(res, dict) else []

    def upsert_language(
        self,
        code: str,
        name: str,
        *,
        sort_order: int = 0,
        is_default: bool = False,
        previous_code: Optional[str] = None,
    ) -> dict[str, Any]:
        """Inserisce o aggiorna una lingua supportata (`upsert_language`).

        Args:
            code (str): Codice lingua ISO.
            name (str): Nome esteso lingua.
            sort_order (int): Ordine visualizzazione.
            is_default (bool): Flag predefinita.
            previous_code (Optional[str]): Eventuale codice lingua precedente in caso di rinomina.

        Returns:
            dict[str, Any]: Lingua salvata.
        """
        payload: dict[str, Any] = {
            "code": code,
            "name": name,
            "sort_order": int(sort_order),
            "is_default": bool(is_default),
        }
        if previous_code and previous_code.strip():
            payload["previous_code"] = previous_code.strip().upper()
        res = self._http.request(
            "POST",
            "/api/v1/catalogs/languages",
            json=payload,
        )
        return dict(res.get("language") or {}) if isinstance(res, dict) else {}

    def delete_language(self, lang_code: str) -> dict[str, Any]:
        """Elimina una lingua non predefinita (`delete_language`).

        Args:
            lang_code (str): Codice lingua.

        Returns:
            dict[str, Any]: Conferma rimozione.
        """
        return self._http.request("DELETE", f"/api/v1/catalogs/languages/{lang_code}")

    def list_catalog_items(self, entity_type: str) -> list[dict[str, Any]]:
        """Elenca le voci di un catalogo Server (`list_catalog_items`).

        Args:
            entity_type (str): Tipo catalogo (es. `'room_types'`, `'rate_plans'`).

        Returns:
            list[dict[str, Any]]: Elementi serializzati con traduzioni.
        """
        res = self._http.request("GET", f"/api/v1/catalogs/{entity_type}")
        return list(res.get("items") or []) if isinstance(res, dict) else []

    def create_catalog_item(self, entity_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Crea un record in un catalogo Server (`create_catalog_item`).

        Args:
            entity_type (str): Tipo catalogo.
            payload (dict[str, Any]): Attributi e traduzioni.

        Returns:
            dict[str, Any]: Voce creata con ID DB.
        """
        res = self._http.request("POST", f"/api/v1/catalogs/{entity_type}", json=payload)
        return dict(res.get("item") or {}) if isinstance(res, dict) else {}

    def update_catalog_item(self, entity_type: str, item_id: int, payload: dict[str, Any]) -> dict[str, Any]:
        """Modifica un record catalogo esistente (`update_catalog_item`).

        Args:
            entity_type (str): Tipo catalogo.
            item_id (int): Chiave primaria del record.
            payload (dict[str, Any]): Dati aggiornati.

        Returns:
            dict[str, Any]: Voce aggiornata.
        """
        res = self._http.request("PUT", f"/api/v1/catalogs/{entity_type}/{int(item_id)}", json=payload)
        return dict(res.get("item") or {}) if isinstance(res, dict) else {}

    def delete_catalog_item(self, entity_type: str, item_id: int) -> dict[str, Any]:
        """Elimina un record catalogo esistente (`delete_catalog_item`).

        Args:
            entity_type (str): Tipo catalogo.
            item_id (int): Chiave primaria del record.

        Returns:
            dict[str, Any]: Conferma rimozione.
        """
        return self._http.request("DELETE", f"/api/v1/catalogs/{entity_type}/{int(item_id)}")

    def reorder_catalog_items(self, entity_type: str, ordered_ids: list[int]) -> dict[str, Any]:
        """Aggiorna l'ordinamento visuale di un catalogo sul Server (`reorder_catalog_items`).

        Args:
            entity_type (str): Chiave catalogo (incluso `'languages'`).
            ordered_ids (list[int]): Elenco ID nella nuova sequenza desiderata.

        Returns:
            dict[str, Any]: Conferma salvataggio ordine.
        """
        return self._http.request(
            "PATCH",
            f"/api/v1/catalogs/{entity_type}/reorder",
            json={"ordered_ids": [int(x) for x in ordered_ids]},
        )

    # -- Settings --

    def get_system_settings(self) -> dict[str, Any]:
        """Legge le impostazioni globali con password mascherate (`get_system_settings`).

        Returns:
            dict[str, Any]: Dizionario impostazioni globali Server.
        """
        res = self._http.request("GET", "/api/v1/settings/system")
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def update_system_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna campi o traduzioni delle impostazioni globali (`update_system_settings`).

        Args:
            payload (dict[str, Any]): Patch JSON impostazioni.

        Returns:
            dict[str, Any]: Impostazioni salvate.
        """
        res = self._http.request("PUT", "/api/v1/settings/system", json=payload)
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def get_housekeeping_settings(self) -> dict[str, Any]:
        """Legge la configurazione Governante dal Server (`get_housekeeping_settings`).

        Returns:
            dict[str, Any]: Dizionario impostazioni Governante.
        """
        res = self._http.request("GET", "/api/v1/settings/housekeeping")
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def update_housekeeping_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna la configurazione Governante sul Server (`update_housekeeping_settings`).

        Args:
            payload (dict[str, Any]): Parametri Governante da salvare.

        Returns:
            dict[str, Any]: Configurazione aggiornata.
        """
        res = self._http.request("PUT", "/api/v1/settings/housekeeping", json=payload)
        return dict(res.get("settings") or {}) if isinstance(res, dict) else {}

    def get_property_profile(self) -> dict[str, Any]:
        """Legge il profilo identità della struttura (`get_property_profile`).

        Returns:
            dict[str, Any]: Dizionario `PropertyProfile`.
        """
        res = self._http.request("GET", "/api/v1/settings/property-profile")
        return dict(res.get("profile") or {}) if isinstance(res, dict) else {}

    def update_property_profile(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna il profilo identità della struttura sul Server (`update_property_profile`).

        Args:
            payload (dict[str, Any]): Campi `PropertyProfile` aggiornati.

        Returns:
            dict[str, Any]: Profilo aggiornato.
        """
        res = self._http.request("PUT", "/api/v1/settings/property-profile", json=payload)
        return dict(res.get("profile") or {}) if isinstance(res, dict) else {}

    def get_feature_setting(self, namespace: str, key: str) -> Any:
        """Legge una feature setting consentita dalla whitelist (`get_feature_setting`).

        Args:
            namespace (str): Namespace consentito.
            key (str): Chiave specifica.

        Returns:
            Any: Valore associato o `None`.
        """
        res = self._http.request("GET", f"/api/v1/settings/feature/{namespace}/{key}")
        return res.get("value") if isinstance(res, dict) else None

    def set_feature_setting(self, namespace: str, key: str, value: Any) -> dict[str, Any]:
        """Salva una feature setting consentita dalla whitelist (`set_feature_setting`).

        Args:
            namespace (str): Namespace consentito.
            key (str): Chiave impostazione.
            value (Any): Valore serializzabile.

        Returns:
            dict[str, Any]: Conferma di salvataggio.
        """
        return self._http.request("PUT", f"/api/v1/settings/feature/{namespace}/{key}", json={"value": value})

    # -- Sessions & Locks --

    def register_session(
        self,
        *,
        machine_name: Optional[str] = None,
        user_name: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Registra la postazione Client presso il Server (`register_session`).

        Args:
            machine_name (Optional[str]): Nome macchina client.
            user_name (Optional[str]): Utente attivo.
            session_id (Optional[str]): ID sessione opzionale da rinnovare.

        Returns:
            dict[str, Any]: Dati della sessione registrata.
        """
        return self._http.request(
            "POST",
            "/api/v1/sessions/register",
            json={"machine_name": machine_name, "user_name": user_name, "session_id": session_id},
        )

    def heartbeat_session(self, session_id: str) -> dict[str, Any]:
        """Mantiene attiva la sessione Client via HTTP (`heartbeat_session`).

        Args:
            session_id (str): ID sessione Client.

        Returns:
            dict[str, Any]: Conferma rinnovo.
        """
        return self._http.request("POST", f"/api/v1/sessions/{session_id}/heartbeat")

    def unregister_session(self, session_id: str) -> dict[str, Any]:
        """Disconnette la sessione Client rilasciando eventuali lock (`unregister_session`).

        Args:
            session_id (str): ID sessione Client.

        Returns:
            dict[str, Any]: Conferma chiusura sessione.
        """
        return self._http.request("DELETE", f"/api/v1/sessions/{session_id}")

    def list_active_sessions(self) -> list[dict[str, Any]]:
        """Elenca tutte le postazioni Client attive (`list_active_sessions`).

        Returns:
            list[dict[str, Any]]: Lista sessioni attive.
        """
        res = self._http.request("GET", "/api/v1/sessions")
        return list(res.get("sessions") or []) if isinstance(res, dict) else []

    def acquire_document_lock(
        self,
        document_id: int,
        *,
        session_id: str,
        machine_name: str = "",
        user_name: str = "",
    ) -> dict[str, Any]:
        """Acquisisce un lock di modifica su documento o segnala conflitto HTTP 409 (`acquire_document_lock`).

        Args:
            document_id (int): ID documento da bloccare.
            session_id (str): ID sessione richiedente.
            machine_name (str): Hostname postazione.
            user_name (str): Nominativo operatore.

        Returns:
            dict[str, Any]: Esito con `acquired=True` oppure `acquired=False` + `locked_by`.
        """
        try:
            return self._http.request(
                "POST",
                f"/api/v1/locks/{int(document_id)}/acquire",
                json={"session_id": session_id, "machine_name": machine_name, "user_name": user_name},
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
        """Rilascia il lock di modifica su documento (`release_document_lock`).

        Args:
            document_id (int): ID documento.
            session_id (str): ID sessione titolare.
            machine_name (str): Hostname postazione.
            user_name (str): Utente.

        Returns:
            dict[str, Any]: Conferma rilascio.
        """
        return self._http.request(
            "POST",
            f"/api/v1/locks/{int(document_id)}/release",
            json={"session_id": session_id, "machine_name": machine_name, "user_name": user_name},
        )

    def list_document_locks(self) -> list[dict[str, Any]]:
        """Elenca tutti i lock documento attivi (`list_document_locks`).

        Returns:
            list[dict[str, Any]]: Lista righe lock.
        """
        res = self._http.request("GET", "/api/v1/locks")
        return list(res.get("locks") or []) if isinstance(res, dict) else []

    # -- Scheduler & Jobs & Breakfast --

    def list_scheduler_tasks(self) -> dict[str, Any]:
        """Elenca i task automatici pianificati sul Server (`list_scheduler_tasks`).

        Returns:
            dict[str, Any]: Stato scheduler ed elenco task.
        """
        return self._http.request("GET", "/api/v1/scheduler/tasks")

    def update_scheduler_task(self, task_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna un task pianificato sul Server (`update_scheduler_task`).

        Args:
            task_id (str): ID del task.
            payload (dict[str, Any]): Parametri aggiornati.

        Returns:
            dict[str, Any]: Specifica task aggiornata.
        """
        return self._http.request("PUT", f"/api/v1/scheduler/tasks/{task_id}", json=payload)

    def reset_scheduler_task(self, task_id: str) -> dict[str, Any]:
        """Ripristina ai valori predefiniti un task pianificato (`reset_scheduler_task`).

        Args:
            task_id (str): ID del task.

        Returns:
            dict[str, Any]: Specifica ripristinata.
        """
        return self._http.request("POST", f"/api/v1/scheduler/tasks/{task_id}/reset")

    def run_scheduler_task_now(self, task_id: str) -> dict[str, Any]:
        """Esegue immediatamente un task automatico sul Server (`run_scheduler_task_now`).

        Args:
            task_id (str): ID del task.

        Returns:
            dict[str, Any]: Risultato esecuzione immediata.
        """
        return self._http.request("POST", f"/api/v1/scheduler/tasks/{task_id}/run-now")

    def get_scheduler_system_defaults(self) -> dict[str, Any]:
        """Legge i canali notifica predefiniti dei job schedulati (`get_scheduler_system_defaults`).

        Returns:
            dict[str, Any]: Canale e liste destinatari.
        """
        return self._http.request("GET", "/api/v1/scheduler/system-defaults")

    def put_scheduler_system_defaults(
        self,
        *,
        channel: str = "none",
        email_recipients: str = "",
        whatsapp_recipients: str = "",
    ) -> dict[str, Any]:
        """Aggiorna i canali notifica predefiniti dei job schedulati (`put_scheduler_system_defaults`).

        Args:
            channel (str): Canale notifiche.
            email_recipients (str): Indirizzi email destinatari.
            whatsapp_recipients (str): Numeri WhatsApp destinatari.

        Returns:
            dict[str, Any]: Valori salvati.
        """
        return self._http.request(
            "PUT",
            "/api/v1/scheduler/system-defaults",
            json={"channel": channel, "email_recipients": email_recipients, "whatsapp_recipients": whatsapp_recipients},
        )

    def get_breakfast_config(self) -> dict[str, Any]:
        """Legge la configurazione Colazioni dal Server (`get_breakfast_config`).

        Returns:
            dict[str, Any]: Dizionario configurazione Colazioni.
        """
        return self._http.request("GET", "/api/v1/breakfast/config")

    def save_breakfast_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna la configurazione Colazioni sul Server (`save_breakfast_config`).

        Args:
            payload (dict[str, Any]): Parametri Colazioni aggiornati.

        Returns:
            dict[str, Any]: Configurazione aggiornata.
        """
        return self._http.request("PUT", "/api/v1/breakfast/config", json=payload)

    def get_breakfast_ledger_range(self, start_date: date, end_date: date) -> dict[str, Any]:
        """Carica i record giornalieri del ledger colazioni nell'intervallo specificato (`get_breakfast_ledger_range`).

        Args:
            start_date (date): Data inizio intervallo.
            end_date (date): Data fine intervallo.

        Returns:
            dict[str, Any]: Dizionario giorni e aggregati.
        """
        return self._http.request(
            "GET",
            "/api/v1/breakfast/ledger/range",
            params={"start_date": start_date.isoformat(), "end_date": end_date.isoformat()},
        )

    def run_breakfast_daily(self, **kwargs: Any) -> dict[str, Any]:
        """Avvia il job giornaliero Report Colazioni sul Server (`run_breakfast_daily`).

        Args:
            **kwargs (Any): Parametri del job (`for_day`, `query_date`, `dry_run`, ecc.).

        Returns:
            dict[str, Any]: Esito esecuzione job.
        """
        return self._http.request("POST", "/api/v1/jobs/breakfast/send-daily", json=kwargs)

    def run_breakfast_forecast(self, **kwargs: Any) -> dict[str, Any]:
        """Avvia il job Forecast Colazioni 7 giorni sul Server (`run_breakfast_forecast`).

        Args:
            **kwargs (Any): Parametri del job (`start_day`, `days_count`, `delivery_channel`, `dry_run`, ecc.).

        Returns:
            dict[str, Any]: Esito esecuzione job.
        """
        return self._http.request("POST", "/api/v1/jobs/breakfast/send-forecast", json=kwargs)

    def run_housekeeping_daily(self, **kwargs: Any) -> dict[str, Any]:
        """Avvia il job giornaliero Situazione Governante sul Server (`run_housekeeping_daily`).

        Args:
            **kwargs (Any): Parametri del job (`for_day`, `target_date`, `dry_run`, ecc.).

        Returns:
            dict[str, Any]: Esito esecuzione job.
        """
        return self._http.request("POST", "/api/v1/jobs/housekeeping/send-daily", json=kwargs)

    def list_job_runs(self, **params: Any) -> dict[str, Any]:
        """Elenca lo storico esecuzioni job dal Server (`list_job_runs`).

        Args:
            **params (Any): Filtri opzionali (`limit`, `unacknowledged`, `job_name`, `status`).

        Returns:
            dict[str, Any]: Elenco esecuzioni e contatore notifiche pendenti.
        """
        return self._http.request("GET", "/api/v1/jobs/runs", params=params or None)

    def acknowledge_job_run(self, run_id: int) -> dict[str, Any]:
        """Conferma presa visione di una notifica job su Server (`acknowledge_job_run`).

        Args:
            run_id (int): ID esecuzione job.

        Returns:
            dict[str, Any]: Conferma presa visione.
        """
        return self._http.request("POST", f"/api/v1/jobs/runs/{int(run_id)}/ack")

    def acknowledge_all_job_runs(self) -> dict[str, Any]:
        """Segna come lette tutte le notifiche job pendenti (`acknowledge_all_job_runs`).

        Returns:
            dict[str, Any]: Numero elementi aggiornati.
        """
        return self._http.request("POST", "/api/v1/jobs/runs/ack-all")

    def list_report_dispatches(
        self,
        *,
        limit: int = 50,
        report_key: Optional[str] = None,
        report_date: Optional[str] = None,
    ) -> dict[str, Any]:
        """Elenca lo storico invii report dal Server (`list_report_dispatches`).

        Args:
            limit (int): Numero massimo di righe.
            report_key (Optional[str]): Filtro opzionale tipo report.
            report_date (Optional[str]): Filtro opzionale data ISO.

        Returns:
            dict[str, Any]: Risposta con lista `dispatches`.
        """
        params: dict[str, Any] = {"limit": int(limit)}
        if report_key:
            params["report_key"] = report_key
        if report_date:
            params["report_date"] = report_date
        return self._http.request("GET", "/api/v1/jobs/dispatches", params=params)

    def record_report_dispatch(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Registra un invio manuale report sul Server (`record_report_dispatch`).

        Args:
            payload (dict[str, Any]): Metadati invio report.

        Returns:
            dict[str, Any]: Esito registrazione Server.
        """
        return self._http.request("POST", "/api/v1/jobs/dispatches", json=payload)

    def list_delivery_outbox(self, *, status: Optional[str] = None, limit: int = 50) -> dict[str, Any]:
        """Elenca le consegne accodate in outbox sul Server (`list_delivery_outbox`).

        Args:
            status (Optional[str]): Filtro stato opzionale.
            limit (int): Limite record.

        Returns:
            dict[str, Any]: Risposta con lista `items`.
        """
        params: dict[str, Any] = {"limit": int(limit)}
        if status:
            params["status"] = status
        return self._http.request("GET", "/api/v1/jobs/outbox", params=params)

    def process_delivery_outbox(self) -> dict[str, Any]:
        """Forza l'elaborazione della coda outbox sul Server (`process_delivery_outbox`).

        Returns:
            dict[str, Any]: Riepilogo consegne elaborate.
        """
        return self._http.request("POST", "/api/v1/jobs/outbox/process")

    def cancel_delivery_outbox_item(self, item_id: int) -> dict[str, Any]:
        """Annulla una consegna pendente nella coda outbox del Server (`cancel_delivery_outbox_item`).

        Args:
            item_id (int): ID elemento outbox.

        Returns:
            dict[str, Any]: Conferma annullamento.
        """
        return self._http.request("DELETE", f"/api/v1/jobs/outbox/{int(item_id)}")


class _PmsSdkModule(_BaseSdkModule):
    """Modulo SDK per operazioni multi-PMS ed estrazione occupazione (`_PmsSdkModule`)."""

    def get_capabilities(self) -> dict[str, Any]:
        """Interroga il Server sul provider PMS attivo e relative capacità (`get_capabilities`).

        Returns:
            dict[str, Any]: Dizionario con `provider`, `display_name` e funzionalità supportate.
        """
        return self._http.request("GET", "/api/v1/pms/capabilities")

    def get_session_status(self) -> dict[str, Any]:
        """Consulta lo stato corrente di sessione del PMS attivo sul Server (`get_session_status`).

        Returns:
            dict[str, Any]: Stato autenticazione e scadenza sessione PMS.
        """
        return self._http.request("GET", "/api/v1/pms/session/status")

    def verify_session(
        self,
        *,
        interactive: bool = False,
        headless: Optional[bool] = None,
        unattended: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Verifica o rinnova la sessione PMS sul Server (`verify_session`).

        Args:
            interactive (bool): Flag di interazione assistita consentita su workstation Server.
            headless (Optional[bool]): Sovrascrittura esplicita della modalità headless del browser.
            unattended (Optional[bool]): Sovrascrittura esplicita della modalità non presidiata.

        Returns:
            dict[str, Any]: Risultato verifica credenziali PMS.
        """
        eff_headless = (not bool(interactive)) if headless is None else bool(headless)
        eff_unattended = (not bool(interactive)) if unattended is None else bool(unattended)
        return self._http.request(
            "POST",
            "/api/v1/pms/session/verify",
            json={"headless": eff_headless, "unattended": eff_unattended},
        )

    def insert_reservation(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invia al Server l'inserimento prenotazione o opzione su PMS (`insert_reservation`).

        Args:
            payload (dict[str, Any]): Struttura completa della prenotazione da inserire su PMS.

        Returns:
            dict[str, Any]: Risultato inserimento e riferimento PMS.
        """
        return self._http.request("POST", "/api/v1/pms/reservations", json=payload)

    def get_cruscotto(self, query_date: date, *, service_date: Optional[date] = None) -> dict[str, Any]:
        """Scarica i dati occupazione colazioni dal PMS Server (`get_cruscotto`).

        Args:
            query_date (date): Data di interrogazione PMS.
            service_date (Optional[date]): Data servizio colazione.

        Returns:
            dict[str, Any]: Snapshot occupazione risorse e ospiti.
        """
        params: dict[str, Any] = {"query_date": query_date.isoformat()}
        if service_date is not None:
            params["service_date"] = service_date.isoformat()
        return self._http.request("GET", "/api/v1/pms/cruscotto", params=params)

    def get_housekeeping(self, query_date: date) -> dict[str, Any]:
        """Scarica lo snapshot camere Situazione Governante dal PMS Server (`get_housekeeping`).

        Args:
            query_date (date): Data di riferimento Governante.

        Returns:
            dict[str, Any]: Snapshot grezzo camere, stati pulizia e planning.
        """
        return self._http.request("GET", "/api/v1/pms/housekeeping", params={"target_date": query_date.isoformat()})

    def scrape_availability(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Richiede la verifica tariffe e disponibilità al PMS Server (`scrape_availability`).

        Args:
            payload (dict[str, Any]): Parametri ricerca soggiorni, camere e piani tariffari.

        Returns:
            dict[str, Any]: Risultati tariffe estratti dal PMS.
        """
        return self._http.request("POST", "/api/v1/pms/availability/scrape", json=payload)


class _PaymentsSdkModule(_BaseSdkModule):
    """Modulo SDK per Teya link di pagamento, verifica incassi e sync sessione CAPTCHA (`_PaymentsSdkModule`)."""

    def get_session_status(self) -> dict[str, Any]:
        """Legge dal Server lo stato token/cookie di Teya Business (`get_session_status`).

        Returns:
            dict[str, Any]: Stato sessione Teya incluso flag `needs_renewal`.
        """
        return self._http.request("GET", "/api/v1/payments/session/status")

    def upload_session(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invia al Server i cookie/token estratti dopo login/CAPTCHA sul Client (`upload_session`).

        Args:
            payload (dict[str, Any]): Payload con `auth_token`, `refresh_token`, `cookies`, `origins`.

        Returns:
            dict[str, Any]: Stato aggiornato sessione salvata sul Server.
        """
        return self._http.request("POST", "/api/v1/payments/session/upload", json=payload)

    def verify_session(self, *, unattended: bool = False, silent_only: bool = False) -> dict[str, Any]:
        """Verifica o aggiorna la sessione Teya sul Server (`verify_session`).

        Args:
            unattended (bool): Se `True`, inibisce browser visivo sul Server elevando 409 su CAPTCHA.
            silent_only (bool): Se `True`, tenta solo rinnovo silente/HTTP.

        Returns:
            dict[str, Any]: Esito verifica sessione.
        """
        return self._http.request(
            "POST",
            "/api/v1/payments/session/verify",
            json={"unattended": bool(unattended), "silent_only": bool(silent_only)},
        )

    def create_link(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Genera un link di pagamento Teya tramite Server (`create_link`).

        Args:
            payload (dict[str, Any]): Importo, valuta, causale e riferimento documento.

        Returns:
            dict[str, Any]: Risultato contenente `payment_url` e `link_slug`.
        """
        return self._http.request("POST", "/api/v1/payments/links", json=payload)

    def check_status(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Verifica lo stato contabile di un link di pagamento su Server (`check_status`).

        Args:
            payload (dict[str, Any]): URL/slug pagamento, `document_hash` ed eventuali filtri.

        Returns:
            dict[str, Any]: Stato incasso normalizzato e dettagli transazione.
        """
        return self._http.request("POST", "/api/v1/payments/status", json=payload)

    def get_verifications(self, *, document_hash: Optional[str] = None, payment_url: Optional[str] = None) -> dict[str, Any]:
        """Consulta lo storico verifiche pagamento sul Server (`get_verifications`).

        Args:
            document_hash (Optional[str]): Hash documento associato.
            payment_url (Optional[str]): URL o slug pagamento.

        Returns:
            dict[str, Any]: Record verifica persistiti sul Server.
        """
        params: dict[str, Any] = {}
        if document_hash:
            params["document_hash"] = document_hash
        if payment_url:
            params["payment_url"] = payment_url
        return self._http.request("GET", "/api/v1/payments/verifications", params=params or None)


class _EmailSdkModule(_BaseSdkModule):
    """Modulo SDK per invio email SMTP, configurazione e firme (`_EmailSdkModule`)."""

    def get_config(self) -> dict[str, Any]:
        """Legge la configurazione SMTP/IMAP dal Server con password mascherate (`get_config`).

        Returns:
            dict[str, Any]: Impostazioni email Server.
        """
        return self._http.request("GET", "/api/v1/email/config")

    def save_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna la configurazione email sul Server (`save_config`).

        Args:
            payload (dict[str, Any]): Campi SMTP/IMAP modificati.

        Returns:
            dict[str, Any]: Configurazione aggiornata.
        """
        return self._http.request("PUT", "/api/v1/email/config", json=payload)

    def list_signatures(self) -> list[dict[str, Any]]:
        """Elenca le firme operatore dal Server (`list_signatures`).

        Returns:
            list[dict[str, Any]]: Lista firme disponibili.
        """
        res = self._http.request("GET", "/api/v1/email/signatures")
        return list(res) if isinstance(res, list) else []

    def send_email(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invia un'email via SMTP tramite il Server (`send_email`).

        Args:
            payload (dict[str, Any]): Destinatari, oggetto, HTML, allegati base64.

        Returns:
            dict[str, Any]: Esito invio garantito.
        """
        return self._http.request("POST", "/api/v1/email/send", json=payload)

    def test_connection(self, payload: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Verifica la connessione SMTP/IMAP configurata sul Server (`test_connection`).

        Args:
            payload (Optional[dict[str, Any]]): Parametri opzionali di test.

        Returns:
            dict[str, Any]: Diagnostica connessione.
        """
        return self._http.request("POST", "/api/v1/email/test-connection", json=payload or {})

    def list_inbox(self, *, limit: int = 20) -> dict[str, Any]:
        """Legge i messaggi recenti nella casella IMAP sul Server (`list_inbox`).

        Args:
            limit (int): Numero massimo email.

        Returns:
            dict[str, Any]: Lista messaggi scaricati.
        """
        return self._http.request("GET", "/api/v1/email/inbox", params={"limit": int(limit)})


class _MessagingSdkModule(_BaseSdkModule):
    """Modulo SDK per invio centralizzato WhatsApp server-side / Meta Cloud API (`_MessagingSdkModule`)."""

    def list_providers(self) -> list[dict[str, Any]]:
        """Elenca i provider messaggistica supportati dal Server (`list_providers`).

        Returns:
            list[dict[str, Any]]: Elenco provider disponibili.
        """
        res = self._http.request("GET", "/api/v1/messaging/providers")
        return list(res) if isinstance(res, list) else []

    def send_text(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invia un messaggio di testo esclusivamente lato Server senza aprire WhatsApp Web locale (`send_text`).

        Args:
            payload (dict[str, Any]): Destinatario, messaggio e opzioni provider.

        Returns:
            dict[str, Any]: Risultato dispatch restituito dal Server.
        """
        body = dict(payload)
        body.setdefault("prefer_desktop", True)
        return self._http.request("POST", "/api/v1/messaging/send", json=body)

    def send_file(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invia un file allegato (es. PDF) tramite il trasporto server-side (`send_file`).

        Args:
            payload (dict[str, Any]): Destinatario, payload base64, nome file e didascalia.

        Returns:
            dict[str, Any]: Risultato invio allegato.
        """
        body = dict(payload)
        body.setdefault("prefer_desktop", True)
        return self._http.request("POST", "/api/v1/messaging/send-file", json=body)

    def send_template(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Invia un messaggio template certificato tramite Meta Cloud API dal Server (`send_template`).

        Args:
            payload (dict[str, Any]): Destinatario, nome template, lingua e componenti.

        Returns:
            dict[str, Any]: Risultato dispatch con `external_message_id`.
        """
        return self._http.request("POST", "/api/v1/messaging/send-template", json=payload)

    def list_templates(self) -> dict[str, Any]:
        """Recupera i template WhatsApp Business approvati su Meta Cloud API (`list_templates`).

        Returns:
            dict[str, Any]: Lista template approvati e relativi metadati.
        """
        return self._http.request("GET", "/api/v1/messaging/templates")

    def test_meta_connection(self) -> dict[str, Any]:
        """Verifica connettività e validità delle credenziali Meta Cloud API sul Server (`test_meta_connection`).

        Returns:
            dict[str, Any]: Stato connessione e numero mittente certificato.
        """
        return self._http.request("POST", "/api/v1/messaging/meta/test")

    def get_config(self) -> dict[str, Any]:
        """Legge la configurazione messaggistica dal Server con segreti Meta mascherati (`get_config`).

        Returns:
            dict[str, Any]: Configurazione canale WhatsApp.
        """
        return self._http.request("GET", "/api/v1/messaging/config")

    def save_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Salva la configurazione messaggistica / Meta Cloud API sul Server (`save_config`).

        Args:
            payload (dict[str, Any]): Campi aggiornati incluso eventuale nuovo token Meta.

        Returns:
            dict[str, Any]: Configurazione salvata con segreti mascherati.
        """
        return self._http.request("PUT", "/api/v1/messaging/config", json=payload)


class _DocumentSdkModule(_BaseSdkModule):
    """Modulo SDK per generazione lato Server di HTML, PDF, DOCX, PNG e report Excel (`_DocumentSdkModule`)."""

    def render_html(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Richiede al Server il rendering HTML di un preventivo/conferma (`render_html`).

        Args:
            payload (dict[str, Any]): Dati documento serializzati.

        Returns:
            dict[str, Any]: HTML renderizzato dal Server.
        """
        return self._http.request("POST", "/api/v1/documents/render/html", json=payload)

    def render_docx(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Richiede al Server la generazione binaria DOCX (`render_docx`).

        Args:
            payload (dict[str, Any]): Dati documento e percorsi template.

        Returns:
            dict[str, Any]: Payload con contenuto base64 e metadati file.
        """
        return self._http.request("POST", "/api/v1/documents/render/docx", json=payload)

    def render_pdf(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Richiede al Server il rendering PDF headless (`render_pdf`).

        Args:
            payload (dict[str, Any]): Dati documento e impaginazione.

        Returns:
            dict[str, Any]: Payload binario PDF base64.
        """
        return self._http.request("POST", "/api/v1/documents/render/pdf", json=payload)

    def render_whatsapp_text(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Richiede al Server il testo riepilogativo formattato per WhatsApp (`render_whatsapp_text`).

        Args:
            payload (dict[str, Any]): Dati preventivo/conferma.

        Returns:
            dict[str, Any]: Testo pronto per l'invio WhatsApp.
        """
        return self._http.request("POST", "/api/v1/documents/render/whatsapp-text", json=payload)


class PaoloSoftApiClient:
    """SDK HTTP unificato e completamente indipendente da database/automazioni locali (`PaoloSoftApiClient`).

    Attributes:
        base_url (str): URL base del Server unificato configurato per il Client.
        api_token (str): Token API LAN configurato per autenticazione HTTP.
        core (_CoreSdkModule): Operazioni su system, quotes, catalogs, settings, sessions, locks, scheduler.
        pms (_PmsSdkModule): Operazioni multi-PMS, caparre ed emissione documenti fiscali.
        payments (_PaymentsSdkModule): Operazioni Teya payment link e upload sessione CAPTCHA.
        email (_EmailSdkModule): Operazioni SMTP/IMAP e firme operatore.
        messaging (_MessagingSdkModule): Operazioni WhatsApp centralizzato server-side / Meta Cloud API.
        document (_DocumentSdkModule): Rendering remoto DOCX/PDF/HTML e report.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:27400",
        *,
        api_token: str = "",
        verify_tls: bool = True,
        timeout: float = 60.0,
        transports: Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]] = None,
        base_urls: Optional[dict[str, str]] = None,
    ) -> None:
        """Inizializza un client SDK HTTP verso il Server unificato PaoloSoft (`PaoloSoftApiClient`).

        Args:
            base_url (str): URL base del Server unificato.
            api_token (str): Token API LAN opzionale letto dal profilo cifrato Client.
            verify_tls (bool): Verifica certificati TLS per endpoint HTTPS.
            timeout (float): Timeout HTTP massimo di default in secondi.
            transports (Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]]): Trasporti ASGI/mock per test.
            base_urls (Optional[dict[str, str]]): Eventuali override URL per singoli sottoservizi.
        """
        self.base_url = (base_url or "http://127.0.0.1:27400").strip().rstrip("/") or "http://127.0.0.1:27400"
        self.api_token = (api_token or "").strip()
        tr = transports or {}
        urls = base_urls or {}

        def _session(key: str, default_to: Optional[float] = None) -> _SdkHttpSession:
            """Costruisce la sessione HTTP dedicata per un modulo SDK (`_session`).

            Args:
                key (str): Identificativo sottoservizio (`core_api`, `pms`, ecc.).
                default_to (Optional[float]): Timeout di default dedicato.

            Returns:
                _SdkHttpSession: Sessione HTTP configurata.
            """
            return _SdkHttpSession(
                service_name=key,
                base_url=urls.get(key) or self.base_url,
                api_token=self.api_token,
                timeout=default_to or timeout,
                verify_tls=verify_tls,
                transport=tr.get(key) or tr.get("unified"),
            )

        self.core = _CoreSdkModule(_session("core_api", 120.0))
        self.pms = _PmsSdkModule(_session("pms", 150.0))
        self.payments = _PaymentsSdkModule(_session("payments", 120.0))
        self.email = _EmailSdkModule(_session("email", 60.0))
        self.messaging = _MessagingSdkModule(_session("messaging", 60.0))
        self.document = _DocumentSdkModule(_session("document", 90.0))

    @classmethod
    def from_profile(
        cls,
        profile: ServerProfile,
        *,
        transports: Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]] = None,
    ) -> "PaoloSoftApiClient":
        """Crea un client SDK a partire da un `ServerProfile` salvato localmente (`from_profile`).

        Args:
            profile (ServerProfile): Profilo Server con URL e token decifrato.
            transports (Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]]): Trasporti ASGI/mock per test.

        Returns:
            PaoloSoftApiClient: Istanza SDK connessa al Server configurato.
        """
        return cls(
            base_url=profile.server_url,
            api_token=profile.api_token,
            verify_tls=profile.verify_tls,
            transports=transports,
        )

    @classmethod
    def from_active_config(
        cls,
        *,
        transports: Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]] = None,
    ) -> "PaoloSoftApiClient":
        """Crea un client SDK usando il profilo attivo definito in `client_config.json` (`from_active_config`).

        Args:
            transports (Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]]): Trasporti per test in memoria.

        Returns:
            PaoloSoftApiClient: Istanza SDK connessa al Server attivo.
        """
        return cls.from_profile(get_active_server_profile(), transports=transports)

    def check_ready(self, *, timeout: float = 3.0) -> dict[str, Any]:
        """Verifica rapidamente la raggiungibilità di `/ready` sul Server (`check_ready`).

        Args:
            timeout (float): Timeout massimo in secondi.

        Returns:
            dict[str, Any]: Risposta pronta del Server.
        """
        return self.core._http.request("GET", "/ready", timeout=timeout)

    def check_compatibility(self, *, timeout: float = 4.0) -> dict[str, Any]:
        """Esegue l'handshake di compatibilità Client-Server (`/api/v1/system/compatibility`).

        Args:
            timeout (float): Timeout massimo in secondi.

        Returns:
            dict[str, Any]: Risposta compatibilità versione/backend/capacità.
        """
        return self.core.get_system_compatibility(timeout=timeout)

    def bootstrap(self) -> dict[str, Any]:
        """Scarica tutti i cataloghi, lingue e impostazioni iniziali dal Server (`bootstrap`).

        Returns:
            dict[str, Any]: Dati completi di inizializzazione Client.
        """
        return self.core.get_catalogs_bootstrap()

    def close(self) -> None:
        """Chiude tutte le connessioni HTTP aperte dai moduli SDK (`close`)."""
        for mod in (self.core, self.pms, self.payments, self.email, self.messaging, self.document):
            mod.close()

    def __enter__(self) -> "PaoloSoftApiClient":
        """Supporta l'uso come context manager (`__enter__`).

        Returns:
            PaoloSoftApiClient: Istanza corrente del client SDK.
        """
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        """Chiude il client SDK all'uscita dal blocco `with` (`__exit__`)."""
        self.close()


def get_shared_api_client() -> PaoloSoftApiClient:
    """Restituisce un'istanza condivisa di `PaoloSoftApiClient` con keep-alive HTTP riallineata al profilo attivo (`get_shared_api_client`).

    Returns:
        PaoloSoftApiClient: Client SDK singleton thread-safe valido per il profilo corrente.
    """
    global _SHARED_API_CLIENT, _SHARED_API_SIGNATURE
    profile = get_active_server_profile()
    sig = (
        (profile.server_url or "").strip().rstrip("/"),
        (profile.api_token or "").strip(),
        bool(profile.verify_tls),
    )
    stale: Optional[PaoloSoftApiClient] = None
    with _SHARED_CLIENT_LOCK:
        if _SHARED_API_CLIENT is not None and _SHARED_API_SIGNATURE == sig:
            return _SHARED_API_CLIENT
        stale = _SHARED_API_CLIENT
        _SHARED_API_CLIENT = PaoloSoftApiClient.from_profile(profile)
        _SHARED_API_SIGNATURE = sig
        current = _SHARED_API_CLIENT
    if stale is not None:
        try:
            stale.close()
        except Exception:
            pass
    return current


def reset_shared_api_client() -> None:
    """Chiude e azzera il client SDK condiviso (da invocare al cambio profilo Server) (`reset_shared_api_client`)."""
    global _SHARED_API_CLIENT, _SHARED_API_SIGNATURE
    with _SHARED_CLIENT_LOCK:
        stale = _SHARED_API_CLIENT
        _SHARED_API_CLIENT = None
        _SHARED_API_SIGNATURE = None
    if stale is not None:
        try:
            stale.close()
        except Exception:
            pass
