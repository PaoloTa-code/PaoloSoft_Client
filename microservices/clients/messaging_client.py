"""Modulo `microservices/clients/messaging_client.py` dedicato a messaggistica istantanea client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import base64
import os
from typing import Any, Optional

from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import ServiceClientError
from services.whatsapp import (
    DispatchResult,
    validate_whatsapp_attachment_bytes,
)


class MessagingServiceClient(BaseServiceClient):
    """Modello ORM SQLAlchemy `MessagingServiceClient` per la persistenza di messaggistica istantanea servizio client (dell'architettura Microservizi FastAPI).
    """

    def __init__(self, **kwargs: Any) -> None:
        """Inizializza una nuova istanza di `MessagingServiceClient` configurando lo stato interno e le dipendenze.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__("messaging", **kwargs)

    def send_text(
        self,
        recipient: str,
        message: str,
        *,
        provider_id: str = "whatsapp",
        default_prefix: Optional[str] = None,
        prefer_desktop: bool = True,
        auto_send: Optional[bool] = None,
        strip_link_protocols: bool = True,
        wait_for_completion: bool = False,
    ) -> DispatchResult:
        """Invia o notifica testo (`send_text`) di `MessagingServiceClient`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
            provider_id (str): Identificativo univoco relativo a provider (`provider_id`).
            default_prefix (Optional[str]): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (Optional[bool]): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            strip_link_protocols (bool): Parametro relativo a rimozione link protocolli (`strip_link_protocols`).
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
        """
        try:
            res = self._http().post(
                "/api/v1/messaging/send",
                json={
                    "provider_id": provider_id,
                    "recipient": recipient,
                    "message": message,
                    "default_prefix": default_prefix,
                    "prefer_desktop": prefer_desktop,
                    "auto_send": auto_send,
                    "strip_link_protocols": strip_link_protocols,
                    "wait_for_completion": wait_for_completion,
                },
            )
            return DispatchResult(
                success=bool(res.get("ok")),
                method_used=str(res.get("method_used") or ""),
                target_uri=str(res.get("target_uri") or ""),
                error=res.get("error"),
            )
        except ServiceClientError as exc:
            return DispatchResult(success=False, method_used="", target_uri="", error=str(exc))

    def send_file(
        self,
        recipient: str,
        file_path: str = "",
        *,
        file_bytes: Optional[bytes] = None,
        filename: Optional[str] = None,
        caption: str = "",
        default_prefix: Optional[str] = None,
        prefer_desktop: bool = True,
        auto_send: Optional[bool] = None,
        wait_for_completion: bool = False,
    ) -> DispatchResult:
        """Invia o notifica file (`send_file`) di `MessagingServiceClient`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            file_path (str): Percorso locale del file sul filesystem.
            file_bytes (Optional[bytes]): Parametro relativo a file byte (`file_bytes`).
            filename (Optional[str]): Parametro relativo a nome file (`filename`).
            caption (str): Parametro relativo a didascalia (`caption`).
            default_prefix (Optional[str]): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (Optional[bool]): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            DispatchResult: Istanza di `DispatchResult` risultante dall'esecuzione.
        """
        file_b64: Optional[str] = None
        resolved_name: Optional[str] = filename
        raw_payload: Optional[bytes] = None
        if file_bytes is not None:
            raw_payload = file_bytes
            resolved_name = resolved_name or (os.path.basename(file_path) if file_path else "allegato.pdf")
        elif file_path and os.path.isfile(file_path):
            resolved_name = resolved_name or os.path.basename(file_path)
            with open(file_path, "rb") as fh:
                raw_payload = fh.read()
        if raw_payload is not None:
            att_err = validate_whatsapp_attachment_bytes(raw_payload, resolved_name or "")
            if att_err:
                return DispatchResult(success=False, method_used="", target_uri="", error=att_err)
            file_b64 = base64.b64encode(raw_payload).decode("ascii")
        try:
            res = self._http().post(
                "/api/v1/messaging/send-file",
                json={
                    "recipient": recipient,
                    "file_path": None if file_b64 else file_path,
                    "filename": resolved_name,
                    "file_base64": file_b64,
                    "caption": caption,
                    "default_prefix": default_prefix,
                    "prefer_desktop": prefer_desktop,
                    "auto_send": auto_send,
                    "wait_for_completion": wait_for_completion,
                },
            )
            return DispatchResult(
                success=bool(res.get("ok")),
                method_used=str(res.get("method_used") or ""),
                target_uri=str(res.get("target_uri") or ""),
                error=res.get("error"),
            )
        except ServiceClientError as exc:
            return DispatchResult(success=False, method_used="", target_uri="", error=str(exc))

    def normalize(
        self,
        recipient: str,
        *,
        provider_id: str = "whatsapp",
        message: str = "",
        default_prefix: Optional[str] = None,
        strip_link_protocols: bool = True,
    ) -> dict[str, Any]:
        """Esegue l'operazione di normalizzazione (`normalize`) di `MessagingServiceClient`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            provider_id (str): Identificativo univoco relativo a provider (`provider_id`).
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
            default_prefix (Optional[str]): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
            strip_link_protocols (bool): Parametro relativo a rimozione link protocolli (`strip_link_protocols`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().post(
            "/api/v1/messaging/normalize",
            json={
                "provider_id": provider_id,
                "recipient": recipient,
                "message": message,
                "default_prefix": default_prefix,
                "strip_link_protocols": strip_link_protocols,
            },
        )

    def list_providers(self) -> list[dict[str, Any]]:
        """Elenca gli elementi relativi a provider (`list_providers`) di `MessagingServiceClient`.

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        res = self._http().get("/api/v1/messaging/providers")
        return list(res.get("data", res) if isinstance(res, dict) else res)

    def load_settings(self) -> dict[str, Any]:
        """Carica e inizializza impostazioni (`load_settings`) di `MessagingServiceClient`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().get("/api/v1/messaging/config")

    def save_settings(
        self,
        *,
        default_country_prefix: str,
        whatsapp_auto_send_enter: bool,
        transport_mode: Optional[str] = None,
        meta_phone_number_id: Optional[str] = None,
        meta_business_account_id: Optional[str] = None,
        meta_api_version: Optional[str] = None,
        meta_default_template_name: Optional[str] = None,
        meta_default_template_language: Optional[str] = None,
        meta_access_token: Optional[str] = None,
    ) -> dict[str, Any]:
        """Salva in modo persistente impostazioni e configurazione WhatsApp server-side (`save_settings`) di `MessagingServiceClient`.

        Args:
            default_country_prefix (str): Prefisso telefonico internazionale predefinito.
            whatsapp_auto_send_enter (bool): Abilita conferma automatica invio desktop.
            transport_mode (Optional[str]): Modalità trasporto (`'desktop_bridge'` o `'meta_cloud_api'`).
            meta_phone_number_id (Optional[str]): ID numero WhatsApp Business Cloud API.
            meta_business_account_id (Optional[str]): ID WABA Meta per elencare template.
            meta_api_version (Optional[str]): Versione Graph API Meta.
            meta_default_template_name (Optional[str]): Nome template predefinito.
            meta_default_template_language (Optional[str]): Codice lingua del template predefinito.
            meta_access_token (Optional[str]): Token permanente Meta (opzionale; preservato se omesso).

        Returns:
            dict[str, Any]: Configurazione salvata con segreti mascherati.
        """
        payload: dict[str, Any] = {
            "default_country_prefix": default_country_prefix,
            "whatsapp_auto_send_enter": bool(whatsapp_auto_send_enter),
        }
        if transport_mode is not None:
            payload["transport_mode"] = transport_mode
        if meta_phone_number_id is not None:
            payload["meta_phone_number_id"] = meta_phone_number_id
        if meta_business_account_id is not None:
            payload["meta_business_account_id"] = meta_business_account_id
        if meta_api_version is not None:
            payload["meta_api_version"] = meta_api_version
        if meta_default_template_name is not None:
            payload["meta_default_template_name"] = meta_default_template_name
        if meta_default_template_language is not None:
            payload["meta_default_template_language"] = meta_default_template_language
        if meta_access_token is not None and meta_access_token != "":
            payload["meta_access_token"] = meta_access_token
        return self._http().put("/api/v1/messaging/config", json=payload)

    def list_templates(self) -> dict[str, Any]:
        """Recupera dal Server i Message Template approvati su Meta Cloud API (`list_templates`) di `MessagingServiceClient`.

        Returns:
            dict[str, Any]: Risposta con elenco template e modalità attiva.
        """
        return self._http().get("/api/v1/messaging/templates")

    def test_meta_connection(self) -> dict[str, Any]:
        """Esegue sul Server il test connettività HTTPS verso Meta Graph API (`test_meta_connection`) di `MessagingServiceClient`.

        Returns:
            dict[str, Any]: Esito della verifica con eventuale nome verificato.
        """
        return self._http().post("/api/v1/messaging/meta/test")

    def send_template(
        self,
        recipient: str,
        template_name: str,
        *,
        template_language: str = "it",
        parameters: Optional[list[str]] = None,
        fallback_text: str = "",
        default_prefix: Optional[str] = None,
    ) -> DispatchResult:
        """Invia un template WhatsApp approvato tramite il Server Meta Cloud API (`send_template`) di `MessagingServiceClient`.

        Args:
            recipient (str): Numero destinatario.
            template_name (str): Nome del template Meta.
            template_language (str): Codice lingua del template.
            parameters (Optional[list[str]]): Parametri variabili posizionali del body.
            fallback_text (str): Eventuale testo sostitutivo.
            default_prefix (Optional[str]): Prefisso telefonico internazionale.

        Returns:
            DispatchResult: Risultato dell'invio HTTP sul server.
        """
        try:
            res = self._http().post(
                "/api/v1/messaging/send-template",
                json={
                    "recipient": recipient,
                    "template_name": template_name,
                    "template_language": template_language,
                    "parameters": list(parameters or []),
                    "fallback_text": fallback_text,
                    "default_prefix": default_prefix,
                },
            )
            return DispatchResult(
                success=bool(res.get("ok")),
                method_used=str(res.get("method_used") or "meta_cloud_api"),
                target_uri=str(res.get("target_uri") or ""),
                error=res.get("error"),
            )
        except ServiceClientError as exc:
            return DispatchResult(success=False, method_used="", target_uri="", error=str(exc))
