"""Client HTTP dedicato per le API del Check-in da Smartphone (`microservices/clients/checkin_client.py`).

Questo client è condiviso tra monorepo e `PaoloSoft_Client` (Thin Client PyQt6): utilizza
esclusivamente HTTP autenticato (`X-PaoloSoft-Token`) verso il Server Unificato (`core_api`),
senza alcuna dipendenza da SQLAlchemy, Firebird o librerie OCR server-side.
"""
from __future__ import annotations

from typing import Any, Optional

import httpx

from core.exceptions import (
    CheckinParkingConfirmationRequiredError,
    ServiceApiError,
)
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
        device_label: Optional[str] = None,
    ) -> dict[str, Any]:
        """Genera sul Server un codice OTP monouso e l'URL completo da codificare nel QR Code (`create_pairing_code`).

        Args:
            server_url (Optional[str]): URL base server esplicito opzionale (se omesso rilevato sulla VLAN dal Server).
            ttl_seconds (int): Validità del codice in secondi (default `300`).
            device_label (Optional[str]): Nome suggerito opzionale per il dispositivo da associare.

        Returns:
            dict[str, Any]: Dizionario con `code`, `pairing_url`, `checkin_url`, `ttl_seconds`, `device_label`.
        """
        payload: dict[str, Any] = {"ttl_seconds": int(ttl_seconds)}
        if server_url and server_url.strip():
            payload["server_url"] = server_url.strip()
        if device_label and device_label.strip():
            payload["device_label"] = device_label.strip()
        return self._http().post("/api/v1/checkin/pair/code", json=payload, timeout=15.0)

    def list_devices(self, *, include_revoked: bool = False) -> list[dict[str, Any]]:
        """Elenca i dispositivi iPad/smartphone associati sul Server con eventuale camera attiva (`list_devices`).

        Args:
            include_revoked (bool): Se `True`, include anche i dispositivi revocati.

        Returns:
            list[dict[str, Any]]: Lista dizionari dei dispositivi associati.
        """
        params = {"include_revoked": "true"} if include_revoked else None
        res = self._http().get("/api/v1/checkin/devices", params=params, timeout=15.0)
        return list(res.get("items") or [])

    def rename_device(self, device_id: str, label: str) -> dict[str, Any]:
        """Rinomina un iPad o smartphone associato (`rename_device`).

        Args:
            device_id (str): Identificativo `dev_...` del dispositivo.
            label (str): Nuova etichetta leggibile.

        Returns:
            dict[str, Any]: Risposta JSON con il dispositivo aggiornato.
        """
        return self._http().patch(
            f"/api/v1/checkin/devices/{device_id}",
            json={"label": str(label or "").strip()},
            timeout=15.0,
        )

    def revoke_device(self, device_id: str) -> dict[str, Any]:
        """Revoca l'accesso di un singolo iPad o smartphone (`revoke_device`).

        Args:
            device_id (str): Identificativo `dev_...` del dispositivo da disconnettere.

        Returns:
            dict[str, Any]: Risposta JSON con conferma revoca e lease rilasciati.
        """
        return self._http().delete(f"/api/v1/checkin/devices/{device_id}", timeout=15.0)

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

    def get_session(self, session_id: str, *, sync_pms_guests: bool = False) -> dict[str, Any]:
        """Recupera il dettaglio completo di una sessione check-in (`get_session`).

        Args:
            session_id (str): UUID sessione.
            sync_pms_guests (bool): Se `True`, importa negli slot ancora vuoti eventuali anagrafiche già presenti su TeamSystem.

        Returns:
            dict[str, Any]: Sessione aggiornata con `guests` e `guarantee_media`.
        """
        params = {"sync_pms_guests": "true"} if sync_pms_guests else None
        res = self._http().get(f"/api/v1/checkin/sessions/{session_id}", params=params, timeout=30.0)
        return dict(res.get("session") or {})

    def delete_session(self, session_id: str) -> dict[str, Any]:
        """Elimina definitivamente una singola sessione check-in e le sue foto dal Server (`delete_session`).

        Args:
            session_id (str): UUID della sessione da eliminare.

        Returns:
            dict[str, Any]: Riepilogo `deleted`, `deleted_files` e `freed_bytes`.
        """
        return self._http().delete(f"/api/v1/checkin/sessions/{session_id}", timeout=30.0)

    def purge_sessions(
        self,
        *,
        session_ids: Optional[list[str]] = None,
        only_synced: bool = False,
        delete_all: bool = False,
    ) -> dict[str, Any]:
        """Elimina manualmente in blocco una o più sessioni check-in (e relative foto) sul Server (`purge_sessions`).

        Args:
            session_ids (Optional[list[str]]): Eventuali ID sessione specifici da eliminare.
            only_synced (bool): Se `True`, elimina solo sessioni già inviate a TeamSystem.
            delete_all (bool): Se `True`, elimina tutte le sessioni presenti per ripartire da zero.

        Returns:
            dict[str, Any]: Riepilogo `deleted_sessions`, `deleted_files` e `freed_bytes`.
        """
        body: dict[str, Any] = {
            "session_ids": list(session_ids or []),
            "only_synced": bool(only_synced),
            "delete_all": bool(delete_all),
        }
        return self._http().post("/api/v1/checkin/sessions/purge", json=body, timeout=60.0)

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
        without_document: Optional[bool] = None,
        without_document_member_type: Optional[str] = None,
        copy_from_guarantor: bool = False,
    ) -> dict[str, Any]:
        """Aggiorna i campi anagrafici di uno slot ospite, lo switch senza documento o copia i dati dal garante (`patch_guest_slot`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot ospite.
            data (Optional[dict[str, Any]]): Campi anagrafici modificati dall'operatore.
            guest_type (Optional[str]): Ruolo Alloggiati esplicito (`SINGLE_GUEST`, `HEAD_OF_FAMILY`, `FAMILY`, ecc.).
            is_minor_without_document (Optional[bool]): Alias retrocompatibile del toggle senza documento.
            without_document (Optional[bool]): Toggle rapido Familiare / Membro gruppo senza documento.
            without_document_member_type (Optional[str]): `'FAMILY'` oppure `'GROUP_MEMBER'`.
            copy_from_guarantor (bool): Se `True`, copia Cognome/Cittadinanza/Residenza da Ospite 1.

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
        if without_document is not None:
            body["without_document"] = bool(without_document)
        if without_document_member_type is not None:
            body["without_document_member_type"] = str(without_document_member_type)
        if copy_from_guarantor:
            body["copy_from_guarantor"] = True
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
        upload_documents: bool = True,
        upload_auth_form: bool = True,
        car_option_override: Optional[str] = None,
        skip_parking_charge: bool = False,
    ) -> dict[str, Any]:
        """Invia gli ospiti della sessione al tab `Alloggi` e le foto (documenti, garanzia e modulo firmato) agli `Allegati` di TeamSystem (`submit_to_pms`).

        Args:
            session_id (str): UUID sessione.
            operation_id (Optional[str]): Eventuale ID operazione per barra di avanzamento.
            upload_guarantee (bool): Se `True`, allega anche le foto garanzia acquisite.
            upload_documents (bool): Se `True`, allega anche le foto dei documenti ospiti acquisite.
            upload_auth_form (bool): Se `True`, allega anche il Modulo Autorizzazione firmato.
            car_option_override (Optional[str]): Eventuale opzione veicolo scelta dall'operatore in risposta al prompt (`PS-CHK-011`).
            skip_parking_charge (bool): Se `True`, invia la sessione saltando esplicitamente l'addebito parcheggio.

        Returns:
            dict[str, Any]: Risposta completa con `session`, `guests_written`, `attachments`, `parking_charge`, `message`.

        Raises:
            CheckinParkingConfirmationRequiredError: Se il Server richiede conferma/selezione veicolo prima dell'invio (HTTP 409 `PS-CHK-011`).
        """
        body: dict[str, Any] = {
            "upload_guarantee": bool(upload_guarantee),
            "upload_documents": bool(upload_documents),
            "upload_auth_form": bool(upload_auth_form),
        }
        if operation_id:
            body["operation_id"] = operation_id
        if car_option_override is not None:
            body["car_option_override"] = str(car_option_override).strip()
        if skip_parking_charge:
            body["skip_parking_charge"] = True
        try:
            return self._http().post(
                f"/api/v1/checkin/sessions/{session_id}/submit-pms",
                json=body,
                timeout=180.0,
            )
        except ServiceApiError as exc:
            if exc.status_code == 409 and str(exc.error_code or "").strip().upper() == "PS-CHK-011":
                raise CheckinParkingConfirmationRequiredError(
                    exc.message,
                    details=dict(exc.details or {}),
                ) from exc
            raise

    def get_parking_mapping(self) -> dict[str, str]:
        """Legge dal Server la mappatura veicoli Check-in (`auto`, `van`, `bus`, `moto`) verso articoli POS (`get_parking_mapping`).

        Returns:
            dict[str, str]: Mappa normalizzata `{vehicle_type: pms_product_id}`.
        """
        res = self._http().get("/api/v1/checkin/parking-mapping", timeout=30.0)
        return dict(res.get("mapping") or {})

    def save_parking_mapping(self, mapping: dict[str, str]) -> dict[str, str]:
        """Salva sul Server la mappatura veicoli Check-in verso articoli POS (`save_parking_mapping`).

        Args:
            mapping (dict[str, str]): Mappa `{vehicle_type: pms_product_id}` con chiavi `auto`, `van`, `bus`, `moto`.

        Returns:
            dict[str, str]: Mappa normalizzata effettivamente salvata sul Server.
        """
        payload = {
            k: str((mapping or {}).get(k) or "").strip()
            for k in ("auto", "van", "bus", "moto")
        }
        res = self._http().put("/api/v1/checkin/parking-mapping", json=payload, timeout=30.0)
        return dict(res.get("mapping") or {})

    def get_auth_form_prefill(self, session_id: str) -> dict[str, Any]:
        """Recupera i dati precompilati del Modulo Autorizzazione per una sessione (`get_auth_form_prefill`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Dizionario `prefill` completo.
        """
        res = self._http().get(f"/api/v1/checkin/sessions/{session_id}/auth-form/prefill", timeout=30.0)
        return dict(res.get("prefill") or {})

    def update_guarantee_meta(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna le impostazioni pre-firma e/o i campi carta in RAM sul Server (`update_guarantee_meta`).

        Args:
            session_id (str): UUID sessione.
            payload (dict[str, Any]): Campi metadati e/o carta.

        Returns:
            dict[str, Any]: Risposta completa con `session` e `card_data`.
        """
        return self._http().patch(
            f"/api/v1/checkin/sessions/{session_id}/guarantee/meta",
            json=payload,
            timeout=30.0,
        )

    def retry_card_ocr(self, session_id: str, *, ocr_mode: str = "classic") -> dict[str, Any]:
        """Riesegue l'OCR sulla carta di credito salvata nella sessione (`retry_card_ocr`).

        Args:
            session_id (str): UUID sessione.
            ocr_mode (str): Modalità OCR (`'classic'` o `'ai'`).

        Returns:
            dict[str, Any]: Risposta con `session` e `card_data`.
        """
        mode = "ai" if str(ocr_mode or "").strip().lower() == "ai" else "classic"
        return self._http().post(
            f"/api/v1/checkin/sessions/{session_id}/guarantee/ocr",
            json={"ocr_mode": mode},
            timeout=60.0,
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

    def get_config(self) -> dict[str, Any]:
        """Recupera la configurazione AI/OCR Check-in e i modelli Ollama installati (`get_config`).

        Returns:
            dict[str, Any]: Configurazione corrente, modelli disponibili e preset consigliati.
        """
        return self._http().get("/api/v1/checkin/config", timeout=15.0)

    def update_config(
        self,
        *,
        vlm_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        num_ctx: Optional[int] = None,
        vlm_model_num_ctx: Optional[dict[str, int]] = None,
        keep_alive: Optional[int | str] = None,
        ollama_flash_attention: Optional[bool] = None,
        ollama_kv_cache_type: Optional[str] = None,
        ollama_num_parallel: Optional[int] = None,
        ollama_max_loaded_models: Optional[int] = None,
        warmup_on_startup: Optional[bool] = None,
        ollama_autostart_on_startup: Optional[bool] = None,
        vlm_max_image_dimension: Optional[int] = None,
        ocr_enabled: Optional[bool] = None,
        ollama_base_url: Optional[str] = None,
        allow_mobile_direct_pms_submit: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Aggiorna a caldo modello VLM, context window, `keep_alive` e parametri runtime AI sul Server (`update_config`).

        Args:
            vlm_model (Optional[str]): Tag modello Ollama da attivare (es. `'qwen2.5vl:3b'`).
            timeout_seconds (Optional[float]): Timeout massimo in secondi per inferenza AI.
            num_ctx (Optional[int]): Context window (`num_ctx`) per il modello selezionato (`1024..65536`).
            vlm_model_num_ctx (Optional[dict[str, int]]): Mappa opzionale `{modello: num_ctx}`.
            keep_alive (Optional[int | str]): Permanenza modello in VRAM (`-1`, `0`, secondi o durata es. `'30m'`).
            ollama_flash_attention (Optional[bool]): Abilita `OLLAMA_FLASH_ATTENTION=1`.
            ollama_kv_cache_type (Optional[str]): Quantizzazione KV cache Ollama (`'q8_0'`, `'f16'`, `'q4_0'`).
            ollama_num_parallel (Optional[int]): Numero slot paralleli Ollama (`1..4`).
            ollama_max_loaded_models (Optional[int]): Numero massimo di modelli caricati simultaneamente in VRAM (`1..4`).
            warmup_on_startup (Optional[bool]): Pre-caricamento automatico modello in VRAM all'avvio Server.
            ollama_autostart_on_startup (Optional[bool]): Avvio automatico `ollama serve` locale all'avvio Server.
            vlm_max_image_dimension (Optional[int]): Lato lungo max in pixel della copia inviata al VLM (`512..2400`).
            ocr_enabled (Optional[bool]): Abilitazione/disabilitazione OCR.
            ollama_base_url (Optional[str]): URL base Ollama opzionale.

        Returns:
            dict[str, Any]: Configurazione salvata e stato verifica immediata del modello.
        """
        payload: dict[str, Any] = {}
        if vlm_model is not None:
            payload["vlm_model"] = vlm_model
        if timeout_seconds is not None:
            payload["timeout_seconds"] = float(timeout_seconds)
        if num_ctx is not None:
            payload["num_ctx"] = int(num_ctx)
        if vlm_model_num_ctx is not None:
            payload["vlm_model_num_ctx"] = {str(k): int(v) for k, v in vlm_model_num_ctx.items()}
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if ollama_flash_attention is not None:
            payload["ollama_flash_attention"] = bool(ollama_flash_attention)
        if ollama_kv_cache_type is not None:
            payload["ollama_kv_cache_type"] = str(ollama_kv_cache_type)
        if ollama_num_parallel is not None:
            payload["ollama_num_parallel"] = int(ollama_num_parallel)
        if ollama_max_loaded_models is not None:
            payload["ollama_max_loaded_models"] = int(ollama_max_loaded_models)
        if warmup_on_startup is not None:
            payload["warmup_on_startup"] = bool(warmup_on_startup)
        if ollama_autostart_on_startup is not None:
            payload["ollama_autostart_on_startup"] = bool(ollama_autostart_on_startup)
        if vlm_max_image_dimension is not None:
            payload["vlm_max_image_dimension"] = int(vlm_max_image_dimension)
        if ocr_enabled is not None:
            payload["ocr_enabled"] = bool(ocr_enabled)
        if ollama_base_url is not None:
            payload["ollama_base_url"] = ollama_base_url
        if allow_mobile_direct_pms_submit is not None:
            payload["allow_mobile_direct_pms_submit"] = bool(allow_mobile_direct_pms_submit)
        return self._http().put("/api/v1/checkin/config", json=payload, timeout=20.0)

    def warmup_model(
        self,
        *,
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        keep_alive: Optional[int | str] = None,
        restart_ollama: bool = False,
        apply_runtime_env: bool = False,
    ) -> dict[str, Any]:
        """Pre-carica il modello VLM in VRAM sul Server e opzionalmente riavvia Ollama locale con le env vars di accelerazione (`warmup_model`).

        Args:
            model (Optional[str]): Modello opzionale da pre-caricare.
            num_ctx (Optional[int]): Context window opzionale da allocare.
            keep_alive (Optional[int | str]): Parametro `keep_alive` opzionale (es. `-1`).
            restart_ollama (bool): Se `True`, riavvia `ollama serve` locale per attivare `OLLAMA_FLASH_ATTENTION` / `OLLAMA_KV_CACHE_TYPE`.
            apply_runtime_env (bool): Se `True`, aggiorna anche le variabili utente Windows.

        Returns:
            dict[str, Any]: Esito del pre-caricamento VRAM e tempistiche `load_ms`.
        """
        payload: dict[str, Any] = {
            "restart_ollama": bool(restart_ollama),
            "apply_runtime_env": bool(apply_runtime_env),
        }
        if model is not None:
            payload["model"] = str(model).strip()
        if num_ctx is not None:
            payload["num_ctx"] = int(num_ctx)
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        return self._http().post("/api/v1/checkin/models/warmup", json=payload, timeout=150.0)

    def pull_model(self, model: str, *, set_active: bool = True) -> dict[str, Any]:
        """Avvia in background il download di un modello VLM su Ollama locale (`pull_model`).

        Args:
            model (str): Tag modello Ollama da scaricare (es. `'qwen2.5vl:3b'`).
            set_active (bool): Se `True`, attiva automaticamente il modello al termine del download.

        Returns:
            dict[str, Any]: Snapshot stato iniziale del download.
        """
        res = self._http().post(
            "/api/v1/checkin/models/pull",
            json={"model": str(model).strip(), "set_active": bool(set_active)},
            timeout=20.0,
        )
        return dict(res.get("pull") or {})

    def get_pull_status(self) -> dict[str, Any]:
        """Interroga l'avanzamento live del download modello Ollama (`get_pull_status`).

        Returns:
            dict[str, Any]: Stato avanzamento download (`active`, `percent`, `status`, `done`, `ok`, `error`).
        """
        res = self._http().get("/api/v1/checkin/models/pull/status", timeout=15.0)
        return dict(res.get("pull") or {})

    def retry_guest_ocr(
        self,
        session_id: str,
        slot_index: int,
        *,
        hint_document_type: Optional[str] = None,
        ocr_mode: str = "classic",
    ) -> dict[str, Any]:
        """Riavvia l'estrazione OCR (classica o AI) sulle foto già salvate per uno slot ospite (`retry_guest_ocr`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot ospite.
            hint_document_type (Optional[str]): Eventuale suggerimento tipo documento.
            ocr_mode (str): Modalità richiesta (`'classic'` senza LLM oppure `'ai'` tramite Ollama VLM).

        Returns:
            dict[str, Any]: Sessione aggiornata con slot nuovamente in `PROCESSING`.
        """
        mode = "ai" if str(ocr_mode or "").strip().lower() == "ai" else "classic"
        body: dict[str, Any] = {"ocr_mode": mode}
        if hint_document_type:
            body["hint_document_type"] = hint_document_type
        res = self._http().post(
            f"/api/v1/checkin/sessions/{session_id}/guests/{int(slot_index)}/retry-ocr",
            json=body,
            timeout=30.0,
        )
        return dict(res.get("session") or {})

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
