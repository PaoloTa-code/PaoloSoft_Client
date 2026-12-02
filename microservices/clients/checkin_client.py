"""Client HTTP dedicato per le API del Check-in da Smartphone (`microservices/clients/checkin_client.py`).

Questo client è condiviso tra monorepo e `PaoloSoft_Client` (Thin Client PyQt6): utilizza
esclusivamente HTTP autenticato (`X-PaoloSoft-Token`) verso il Server Unificato (`core_api`),
senza alcuna dipendenza da SQLAlchemy, Firebird o librerie OCR server-side.
"""
from __future__ import annotations

from typing import Any, Optional

import httpx

from microservices.clients.base import BaseServiceClient


class CheckinServiceClient(BaseServiceClient):
    """Client HTTP Thin-Client per pairing QR, coda sessioni, revisione anagrafiche e gestione media check-in (`CheckinServiceClient`).

    Attributes:
        service_key (str): Chiave del microservizio target (`'core_api'`, ospite del router `/api/v1/checkin/*`).
    """

    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        timeout: Optional[float] = 180.0,
        transport: Optional[httpx.BaseTransport | httpx.AsyncBaseTransport] = None,
        api_token: Optional[str] = None,
    ) -> None:
        """Inizializza il client HTTP del modulo Check-in da Smartphone (`__init__`).

        Args:
            base_url (Optional[str]): URL base esplicito del Server Unificato (se omesso legge dal profilo Thin Client).
            timeout (Optional[float]): Timeout massimo in secondi per chiamate HTTP (default `180.0` s per invii PMS).
            transport (Optional[httpx.BaseTransport | httpx.AsyncBaseTransport]): Eventuale trasporto ASGI/mock per i test.
            api_token (Optional[str]): Token API LAN esplicito opzionale.
        """
        super().__init__(
            "core_api",
            base_url=base_url,
            timeout=timeout,
            transport=transport,
            api_token=api_token,
        )

    def get_status(self) -> dict[str, Any]:
        """Interroga lo stato operativo del motore AI locale (Ollama GPU) e l'URL della PWA (`get_status`).

        Returns:
            dict[str, Any]: Dizionario con `ollama_reachable`, `vlm_model_available`, `vlm_model`, `checkin_url`.
        """
        return self._http().get("/api/v1/checkin/status", timeout=15.0)

    def create_pairing_code(
        self,
        *,
        server_url: Optional[str] = None,
        ttl_seconds: int = 300,
    ) -> dict[str, Any]:
        """Genera sul Server un codice OTP monouso e l'URL completo da codificare nel QR Code (`create_pairing_code`).

        Args:
            server_url (Optional[str]): URL base server esplicito opzionale (se omesso rilevato sulla VLAN dal Server).
            ttl_seconds (int): Validità del codice in secondi (default `300`).

        Returns:
            dict[str, Any]: Dizionario con `code`, `pairing_url`, `checkin_url`, `ttl_seconds`.
        """
        payload: dict[str, Any] = {"ttl_seconds": int(ttl_seconds)}
        if server_url and server_url.strip():
            payload["server_url"] = server_url.strip()
        return self._http().post("/api/v1/checkin/pair/code", json=payload, timeout=15.0)

    def list_arrivals(
        self,
        *,
        arrival_date: Optional[str] = None,
        query: Optional[str] = None,
    ) -> dict[str, Any]:
        """Recupera gli arrivi del giorno da TeamSystem arricchiti con lo stato delle sessioni locali (`list_arrivals`).

        Args:
            arrival_date (Optional[str]): Data arrivo ISO `'YYYY-MM-DD'` (default oggi).
            query (Optional[str]): Filtro testuale opzionale su camera, nominativo o codice prenotazione.

        Returns:
            dict[str, Any]: Dizionario con `date`, `items` ed eventuale `pms_warning`.
        """
        params: dict[str, Any] = {}
        if arrival_date:
            params["date"] = arrival_date
        if query:
            params["q"] = query
        return self._http().get("/api/v1/checkin/arrivals", params=params or None, timeout=60.0)

    def lookup_documents(self) -> list[dict[str, Any]]:
        """Recupera il catalogo Tipi Documento TeamSystem (`IDELE`, `IDENT`, `PASOR`, `PATEN`) (`lookup_documents`).

        Returns:
            list[dict[str, Any]]: Elenco tipologie documento.
        """
        res = self._http().get("/api/v1/checkin/lookups/documents", timeout=30.0)
        return list(res.get("items") or [])

    def lookup_countries(self, *, query: Optional[str] = None, limit: int = 300) -> list[dict[str, Any]]:
        """Recupera o cerca gli Stati/Cittadinanze nel catalogo TeamSystem (`lookup_countries`).

        Args:
            query (Optional[str]): Testo filtro opzionale.
            limit (int): Numero massimo risultati.

        Returns:
            list[dict[str, Any]]: Elenco Paesi TeamSystem.
        """
        params: dict[str, Any] = {"limit": int(limit)}
        if query:
            params["q"] = query
        res = self._http().get("/api/v1/checkin/lookups/countries", params=params, timeout=30.0)
        return list(res.get("items") or [])

    def lookup_municipalities(self, query: str, *, limit: int = 30) -> list[dict[str, Any]]:
        """Esegue la ricerca rapida sui Comuni Italiani TeamSystem (`lookup_municipalities`).

        Args:
            query (str): Prefisso o sottostringa del comune (minimo 1 carattere).
            limit (int): Numero massimo di comuni restituiti.

        Returns:
            list[dict[str, Any]]: Elenco Comuni con `id`, `name`, `province`, `postal_code`.
        """
        res = self._http().get(
            "/api/v1/checkin/lookups/municipalities",
            params={"q": query, "limit": int(limit)},
            timeout=20.0,
        )
        return list(res.get("items") or [])

    def open_session(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Apre o recupera una sessione check-in per un alloggio PMS (`open_session`).

        Args:
            payload (dict[str, Any]): Metadati alloggio (`pms_reserved_resource_id`, `room_number`, ecc.).

        Returns:
            dict[str, Any]: Dizionario completo della sessione.
        """
        res = self._http().post("/api/v1/checkin/sessions", json=payload, timeout=30.0)
        return dict(res.get("session") or {})

    def list_sessions(
        self,
        *,
        status: Optional[str] = None,
        arrival_date: Optional[str] = None,
        only_with_media: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Elenca le sessioni check-in per la coda Desktop e la gestione pulizia foto (`list_sessions`).

        Args:
            status (Optional[str]): Filtro stato (`DRAFT`, `QUEUED_FOR_PC`, `SYNCED_TO_PMS`, `ERROR`).
            arrival_date (Optional[str]): Filtro data arrivo ISO `'YYYY-MM-DD'`.
            only_with_media (bool): Se `True`, restituisce solo sessioni con foto ancora presenti sul server.
            limit (int): Numero massimo di sessioni.

        Returns:
            list[dict[str, Any]]: Elenco delle sessioni trovate.
        """
        params: dict[str, Any] = {"limit": int(limit)}
        if status:
            params["status"] = status
        if arrival_date:
            params["arrival_date"] = arrival_date
        if only_with_media:
            params["only_with_media"] = "true"
        res = self._http().get("/api/v1/checkin/sessions", params=params, timeout=30.0)
        return list(res.get("items") or [])

    def get_session(self, session_id: str) -> dict[str, Any]:
        """Recupera il dettaglio completo di una sessione check-in (`get_session`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Sessione aggiornata con `guests` e `guarantee_media`.
        """
        res = self._http().get(f"/api/v1/checkin/sessions/{session_id}", timeout=30.0)
        return dict(res.get("session") or {})

    def add_guest_slot(self, session_id: str) -> dict[str, Any]:
        """Aggiunge uno slot ospite (`+ Aggiungi Ospite`) alla sessione indicata (`add_guest_slot`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        res = self._http().post(f"/api/v1/checkin/sessions/{session_id}/guests", json={}, timeout=30.0)
        return dict(res.get("session") or {})

    def delete_guest_slot(self, session_id: str, slot_index: int) -> dict[str, Any]:
        """Rimuove uno slot ospite dalla sessione (`delete_guest_slot`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot da rimuovere.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        res = self._http().delete(f"/api/v1/checkin/sessions/{session_id}/guests/{int(slot_index)}", timeout=30.0)
        return dict(res.get("session") or {})

    def patch_guest_slot(
        self,
        session_id: str,
        slot_index: int,
        *,
        data: Optional[dict[str, Any]] = None,
        guest_type: Optional[str] = None,
        is_minor_without_document: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Aggiorna i campi anagrafici di uno slot ospite o attiva/disattiva il toggle minore senza documento (`patch_guest_slot`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot ospite.
            data (Optional[dict[str, Any]]): Campi anagrafici modificati dall'operatore.
            guest_type (Optional[str]): Ruolo Alloggiati esplicito (`SINGLE_GUEST`, `HEAD_OF_FAMILY`, `FAMILY`, ecc.).
            is_minor_without_document (Optional[bool]): Toggle rapido minore senza documento.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        body: dict[str, Any] = {}
        if data is not None:
            body["data"] = data
        if guest_type is not None:
            body["guest_type"] = guest_type
        if is_minor_without_document is not None:
            body["is_minor_without_document"] = bool(is_minor_without_document)
        res = self._http().patch(
            f"/api/v1/checkin/sessions/{session_id}/guests/{int(slot_index)}",
            json=body,
            timeout=30.0,
        )
        return dict(res.get("session") or {})

    def queue_for_pc(self, session_id: str) -> dict[str, Any]:
        """Imposta una sessione nello stato `QUEUED_FOR_PC` (`queue_for_pc`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        res = self._http().post(f"/api/v1/checkin/sessions/{session_id}/queue-pc", json={}, timeout=30.0)
        return dict(res.get("session") or {})

    def submit_to_pms(
        self,
        session_id: str,
        *,
        operation_id: Optional[str] = None,
        upload_guarantee: bool = True,
    ) -> dict[str, Any]:
        """Invia gli ospiti della sessione al tab `Alloggi` e le foto garanzia agli `Allegati` di TeamSystem (`submit_to_pms`).

        Args:
            session_id (str): UUID sessione.
            operation_id (Optional[str]): Eventuale ID operazione per barra di avanzamento.
            upload_guarantee (bool): Se `True`, allega anche le foto garanzia acquisite.

        Returns:
            dict[str, Any]: Risposta completa con `session`, `guests_written`, `attachments`, `message`.
        """
        body: dict[str, Any] = {"upload_guarantee": bool(upload_guarantee)}
        if operation_id:
            body["operation_id"] = operation_id
        return self._http().post(
            f"/api/v1/checkin/sessions/{session_id}/submit-pms",
            json=body,
            timeout=180.0,
        )

    def download_media_bytes(self, media_id: str) -> bytes:
        """Scarica i byte binari autenticati di una foto documento o garanzia dal Server (`download_media_bytes`).

        Args:
            media_id (str): UUID del file media.

        Returns:
            bytes: Contenuto binario JPEG/PNG/WebP.
        """
        return self._http().request_bytes("GET", f"/api/v1/checkin/media/{media_id}", timeout=30.0)

    def delete_media_manual(self, media_id: str) -> dict[str, Any]:
        """Elimina manualmente una singola foto dal Server su richiesta esplicita dell'operatore (`delete_media_manual`).

        Args:
            media_id (str): UUID del file media da eliminare.

        Returns:
            dict[str, Any]: Riepilogo spazio liberato e file eliminato.
        """
        return self._http().delete(f"/api/v1/checkin/media/{media_id}", timeout=30.0)

    def purge_media_manual(
        self,
        *,
        session_ids: Optional[list[str]] = None,
        only_synced: bool = False,
        departed_before: Optional[str] = None,
    ) -> dict[str, Any]:
        """Elimina manualmente in blocco le foto filtrate sul Server (`purge_media_manual`).

        Args:
            session_ids (Optional[list[str]]): Eventuali ID sessione specifici da ripulire.
            only_synced (bool): Se `True`, ripulisce solo sessioni già inviate a TeamSystem.
            departed_before (Optional[str]): Data ISO `'YYYY-MM-DD'`: ripulisce solo camere con partenza <= data.

        Returns:
            dict[str, Any]: Riepilogo `deleted_files`, `freed_bytes` e `sessions_affected`.
        """
        body: dict[str, Any] = {
            "session_ids": list(session_ids or []),
            "only_synced": bool(only_synced),
            "departed_before": departed_before,
        }
        return self._http().post("/api/v1/checkin/media/purge", json=body, timeout=60.0)
