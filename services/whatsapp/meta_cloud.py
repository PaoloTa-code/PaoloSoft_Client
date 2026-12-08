"""Modulo `services/whatsapp/meta_cloud.py` per l'integrazione WhatsApp Business Cloud API (Meta Graph API)."""
from __future__ import annotations

from dataclasses import dataclass
import json
import logging
import mimetypes
import os
import re
from typing import Any, Optional
import urllib.error
import urllib.parse
import urllib.request
import uuid

from services.whatsapp.attachment_staging import validate_whatsapp_attachment_file

logger = logging.getLogger(__name__)

META_SETTINGS_NAMESPACE = "messaging_transport"
META_SETTINGS_KEY = "whatsapp_config"
DEFAULT_META_API_VERSION = "v21.0"
DEFAULT_META_BASE_URL = "https://graph.facebook.com"


@dataclass(frozen=True)
class MetaCloudApiConfig:
    """Configurazione strutturata `MetaCloudApiConfig` per il trasporto ufficiale WhatsApp Business Cloud API.

    Attributes:
        transport_mode (str): Modalità trasporto WhatsApp attiva (`'desktop_bridge'` oppure `'meta_cloud_api'`).
        phone_number_id (str): Identificativo del numero WhatsApp Business su Meta Developer Portal.
        access_token (str): System User Access Token permanente di Meta Graph API.
        business_account_id (str): Identificativo WABA (WhatsApp Business Account) per leggere i template.
        api_version (str): Versione Graph API utilizzata (default `'v21.0'`).
        default_template_name (str): Nome del template approvato di default per messaggi proattivi fuori finestra 24h.
        default_template_language (str): Codice lingua del template predefinito (es. `'it'`).
        base_url (str): URL base Graph API (default `'https://graph.facebook.com'`).
    """

    transport_mode: str = "desktop_bridge"
    phone_number_id: str = ""
    access_token: str = ""
    business_account_id: str = ""
    api_version: str = DEFAULT_META_API_VERSION
    default_template_name: str = ""
    default_template_language: str = "it"
    base_url: str = DEFAULT_META_BASE_URL

    @property
    def is_meta_ready(self) -> bool:
        """Verifica se il trasporto Meta Cloud API dispone di credenziali operative complete (`is_meta_ready`) di `MetaCloudApiConfig`.

        Returns:
            bool: `True` se modalità è `meta_cloud_api` e sono configurati `phone_number_id` e `access_token`.
        """
        return (
            self.transport_mode.strip().lower() == "meta_cloud_api"
            and bool(self.phone_number_id.strip())
            and bool(self.access_token.strip())
        )


def load_meta_cloud_config() -> MetaCloudApiConfig:
    """Carica la configurazione del trasporto WhatsApp da variabili d'ambiente nel Thin Client (`load_meta_cloud_config`).

    Returns:
        MetaCloudApiConfig: Configurazione corrente con fallback ai valori sicuri predefiniti.
    """
    data: dict[str, Any] = {}
    mode = str(
        data.get("transport_mode")
        or os.environ.get("PAOLOSOFT_WHATSAPP_TRANSPORT")
        or "desktop_bridge"
    ).strip().lower()
    if mode not in ("desktop_bridge", "meta_cloud_api"):
        mode = "desktop_bridge"
    return MetaCloudApiConfig(
        transport_mode=mode,
        phone_number_id=str(data.get("phone_number_id") or os.environ.get("META_WA_PHONE_NUMBER_ID") or "").strip(),
        access_token=str(data.get("access_token") or os.environ.get("META_WA_ACCESS_TOKEN") or "").strip(),
        business_account_id=str(
            data.get("business_account_id") or os.environ.get("META_WA_BUSINESS_ACCOUNT_ID") or ""
        ).strip(),
        api_version=str(data.get("api_version") or DEFAULT_META_API_VERSION).strip() or DEFAULT_META_API_VERSION,
        default_template_name=str(data.get("default_template_name") or "").strip(),
        default_template_language=str(data.get("default_template_language") or "it").strip() or "it",
        base_url=str(data.get("base_url") or DEFAULT_META_BASE_URL).strip().rstrip("/") or DEFAULT_META_BASE_URL,
    )


def save_meta_cloud_config(
    *,
    transport_mode: str = "desktop_bridge",
    phone_number_id: Optional[str] = None,
    access_token: Optional[str] = None,
    business_account_id: Optional[str] = None,
    api_version: Optional[str] = None,
    default_template_name: Optional[str] = None,
    default_template_language: Optional[str] = None,
) -> MetaCloudApiConfig:
    """Salva su Firebird la configurazione del trasporto WhatsApp server-side preservando il token se omesso (`save_meta_cloud_config`).

    Args:
        transport_mode (str): Modalità scelta (`'desktop_bridge'` o `'meta_cloud_api'`).
        phone_number_id (Optional[str]): Phone Number ID di Meta Cloud API.
        access_token (Optional[str]): Nuovo token permanente Meta (se `None` o vuoto mantiene il valore esistente).
        business_account_id (Optional[str]): Identificativo WhatsApp Business Account (WABA).
        api_version (Optional[str]): Versione Graph API (es. `'v21.0'`).
        default_template_name (Optional[str]): Template predefinito per invii automatici.
        default_template_language (Optional[str]): Codice lingua del template predefinito.

    Returns:
        MetaCloudApiConfig: Configurazione aggiornata e persistita su database.
    """
    current = load_meta_cloud_config()
    mode = (transport_mode or current.transport_mode or "desktop_bridge").strip().lower()
    if mode not in ("desktop_bridge", "meta_cloud_api"):
        mode = "desktop_bridge"
    payload = {
        "transport_mode": mode,
        "phone_number_id": (phone_number_id if phone_number_id is not None else current.phone_number_id).strip(),
        "access_token": (
            access_token.strip()
            if (access_token is not None and access_token.strip())
            else current.access_token
        ),
        "business_account_id": (
            business_account_id if business_account_id is not None else current.business_account_id
        ).strip(),
        "api_version": (api_version or current.api_version or DEFAULT_META_API_VERSION).strip(),
        "default_template_name": (
            default_template_name if default_template_name is not None else current.default_template_name
        ).strip(),
        "default_template_language": (
            default_template_language or current.default_template_language or "it"
        ).strip(),
        "base_url": current.base_url,
    }
    from core.service_ports import get_messaging_service_client

    get_messaging_service_client().save_whatsapp_config(
        transport_mode=payload["transport_mode"],
        phone_number_id=payload["phone_number_id"],
        access_token=payload["access_token"],
        business_account_id=payload["business_account_id"],
        api_version=payload["api_version"],
        default_template_name=payload["default_template_name"],
        default_template_language=payload["default_template_language"],
    )
    return MetaCloudApiConfig(**payload)


class MetaCloudApiTransport:
    """Trasporto ufficiale WhatsApp Business Cloud API (`MetaCloudApiTransport`) eseguibile 24/7 in Session 0 senza UI Desktop."""

    def __init__(self, config: Optional[MetaCloudApiConfig] = None, *, timeout_sec: float = 20.0) -> None:
        """Inizializza il trasporto HTTPS verso Meta Graph API (`__init__`) di `MetaCloudApiTransport`.

        Args:
            config (Optional[MetaCloudApiConfig]): Configurazione esplicita del connettore (oppure letta da DB).
            timeout_sec (float): Timeout delle richieste HTTPS verso Meta Graph API in secondi.
        """
        self.config = config or load_meta_cloud_config()
        self.timeout_sec = max(5.0, float(timeout_sec))

    @staticmethod
    def _clean_digits(phone_digits: str) -> str:
        """Estrae le sole cifre E.164 senza prefisso '+' per Meta Cloud API (`_clean_digits`).

        Args:
            phone_digits (str): Numero destinatario grezzo o parzialmente normalizzato.

        Returns:
            str: Sequenza numerica composta da sole cifre.
        """
        return re.sub(r"\D", "", str(phone_digits or ""))

    def _endpoint(self, suffix: str) -> str:
        """Compone l'URL completo dell'endpoint Meta Graph API (`_endpoint`) di `MetaCloudApiTransport`.

        Args:
            suffix (str): Percorso relativo successivo alla versione Graph API.

        Returns:
            str: URL HTTPS completo pronto per l'invocazione.
        """
        ver = (self.config.api_version or DEFAULT_META_API_VERSION).strip().strip("/")
        base = (self.config.base_url or DEFAULT_META_BASE_URL).strip().rstrip("/")
        clean_suffix = suffix.lstrip("/")
        return f"{base}/{ver}/{clean_suffix}"

    @staticmethod
    def _extract_graph_error(raw_body: bytes, http_status: Optional[int] = None) -> str:
        """Formatta un messaggio diagnostico leggibile dalle risposte errore di Meta Graph API (`_extract_graph_error`).

        Args:
            raw_body (bytes): Corpo grezzo restituito dal server Meta.
            http_status (Optional[int]): Codice HTTP associato all'errore.

        Returns:
            str: Descrizione chiara dell'errore Graph API con suggerimenti operativi.
        """
        text = raw_body.decode("utf-8", errors="replace").strip()
        try:
            parsed = json.loads(text)
            err = parsed.get("error") if isinstance(parsed, dict) else None
            if isinstance(err, dict):
                code = err.get("code")
                msg = str(err.get("message") or text)
                if code == 131047:
                    return (
                        "Finestra conversazionale WhatsApp di 24 ore scaduta (codice Meta 131047): "
                        "utilizzare un template approvato da Meta."
                    )
                if code == 190:
                    return f"Token Meta Cloud API scaduto o revocato (HTTP {http_status}): {msg}"
                return f"Meta Cloud API errore ({code or http_status}): {msg}"
        except Exception:
            pass
        return f"Meta Cloud API HTTP {http_status or 'error'}: {text[:240]}"

    def _request_json(
        self,
        method: str,
        suffix: str,
        *,
        payload: Optional[dict[str, Any]] = None,
    ) -> tuple[bool, dict[str, Any], str]:
        """Esegue una chiamata JSON autenticata verso Meta Graph API (`_request_json`) di `MetaCloudApiTransport`.

        Args:
            method (str): Metodo HTTP (`'GET'` o `'POST'`).
            suffix (str): Risorsa relativa sotto Graph API version.
            payload (Optional[dict[str, Any]]): Eventuale payload JSON per chiamate POST.

        Returns:
            tuple[bool, dict[str, Any], str]: Tripla `(ok, json_body, error_message)`.
        """
        token = (self.config.access_token or "").strip()
        if not token:
            return False, {}, "Access token Meta Cloud API non configurato."
        url = self._endpoint(suffix)
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        data_bytes: Optional[bytes] = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read()
                decoded = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
                return True, decoded if isinstance(decoded, dict) else {}, ""
        except urllib.error.HTTPError as http_err:
            err_raw = http_err.read() if hasattr(http_err, "read") else b""
            return False, {}, self._extract_graph_error(err_raw, http_status=http_err.code)
        except (urllib.error.URLError, TimeoutError, OSError) as net_err:
            return False, {}, f"Errore di rete verso Meta Graph API: {net_err}"

    def _upload_media(self, file_path: str) -> tuple[Optional[str], str]:
        """Carica un file PDF o immagine sui server media Meta prima dell'invio (`_upload_media`) di `MetaCloudApiTransport`.

        Args:
            file_path (str): Percorso assoluto o relativo dell'allegato già validato.

        Returns:
            tuple[Optional[str], str]: Coppia `(media_id, error_message)`.
        """
        pnid = (self.config.phone_number_id or "").strip()
        token = (self.config.access_token or "").strip()
        if not pnid or not token:
            return None, "Parametri Meta Cloud API (phone_number_id/access_token) mancanti."
        mime, _ = mimetypes.guess_type(file_path)
        if not mime:
            mime = "application/pdf" if file_path.lower().endswith(".pdf") else "application/octet-stream"
        filename = os.path.basename(file_path) or "allegato.pdf"
        with open(file_path, "rb") as fh:
            file_bytes = fh.read()

        boundary = f"----PaoloSoftMetaBoundary{uuid.uuid4().hex}"
        crlf = b"\r\n"
        parts = [
            f"--{boundary}".encode("ascii"),
            b'Content-Disposition: form-data; name="messaging_product"',
            b"",
            b"whatsapp",
            f"--{boundary}".encode("ascii"),
            b'Content-Disposition: form-data; name="type"',
            b"",
            mime.encode("ascii"),
            f"--{boundary}".encode("ascii"),
            f'Content-Disposition: form-data; name="file"; filename="{filename}"'.encode("utf-8"),
            f"Content-Type: {mime}".encode("ascii"),
            b"",
            file_bytes,
            f"--{boundary}--".encode("ascii"),
            b"",
        ]
        body = crlf.join(parts)
        url = self._endpoint(f"{pnid}/media")
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                decoded = json.loads(resp.read().decode("utf-8", errors="replace"))
                media_id = str((decoded or {}).get("id") or "").strip()
                if not media_id:
                    return None, "Meta Cloud API /media non ha restituito alcun media_id."
                return media_id, ""
        except urllib.error.HTTPError as http_err:
            err_raw = http_err.read() if hasattr(http_err, "read") else b""
            return None, self._extract_graph_error(err_raw, http_status=http_err.code)
        except (urllib.error.URLError, TimeoutError, OSError) as net_err:
            return None, f"Errore upload media verso Meta Graph API: {net_err}"

    def send_text(
        self,
        phone_digits: str,
        message_text: str,
        *,
        prefer_desktop: bool = True,
        auto_send: bool = True,
        wait_for_completion: bool = False,
        template_name: Optional[str] = None,
        template_language: Optional[str] = None,
        template_parameters: Optional[list[str]] = None,
    ) -> tuple[bool, str, str, str]:
        """Invia un messaggio testuale o un template approvato tramite Meta Cloud API (`send_text`) di `MetaCloudApiTransport`.

        Args:
            phone_digits (str): Numero destinatario con prefisso internazionale in sole cifre.
            message_text (str): Corpo del messaggio testuale.
            prefer_desktop (bool): Ignorato in modalità Cloud API (mantenuto per compatibilità protocollo `WhatsAppTransport`).
            auto_send (bool): Ignorato in modalità Cloud API.
            wait_for_completion (bool): Ignorato in modalità Cloud API (risposta sincrona immediata Graph API).
            template_name (Optional[str]): Eventuale nome di un Message Template approvato Meta.
            template_language (Optional[str]): Codice lingua del template (es. `'it'`).
            template_parameters (Optional[list[str]]): Parametri variabili posizionali del body template.

        Returns:
            tuple[bool, str, str, str]: Quadrupla `(success, 'meta_cloud_api', target_uri, error_message)`.
        """
        _ = (prefer_desktop, auto_send, wait_for_completion)
        pnid = (self.config.phone_number_id or "").strip()
        if not pnid or not self.config.access_token.strip():
            return (
                False,
                "meta_cloud_api",
                "",
                "Meta Cloud API non configurata (mancano phone_number_id o access_token).",
            )
        clean_digits = self._clean_digits(phone_digits)
        if not clean_digits:
            return False, "meta_cloud_api", "", "Numero di telefono destinatario mancante o non valido."

        tpl_name = (template_name or "").strip()
        if tpl_name:
            lang = (template_language or self.config.default_template_language or "it").strip() or "it"
            tpl_obj: dict[str, Any] = {
                "name": tpl_name,
                "language": {"code": lang},
            }
            if template_parameters:
                tpl_obj["components"] = [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": str(val)} for val in template_parameters],
                    }
                ]
            payload: dict[str, Any] = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": clean_digits,
                "type": "template",
                "template": tpl_obj,
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": clean_digits,
                "type": "text",
                "text": {
                    "preview_url": True,
                    "body": str(message_text or ""),
                },
            }

        ok, body, err = self._request_json("POST", f"{pnid}/messages", payload=payload)
        if not ok:
            return False, "meta_cloud_api", "", err
        msgs = body.get("messages") or []
        wamid = str((msgs[0] or {}).get("id") or "") if msgs and isinstance(msgs[0], dict) else ""
        return True, "meta_cloud_api", f"wamid:{wamid}" if wamid else "meta://sent", ""

    def send_file(
        self,
        phone_digits: str,
        file_path: str,
        caption_text: str = "",
        *,
        prefer_desktop: bool = True,
        auto_send: bool = True,
        wait_for_completion: bool = False,
    ) -> tuple[bool, str, str, str]:
        """Invia un allegato PDF o immagine caricandolo su Meta `/media` e inviando via `/messages` (`send_file`) di `MetaCloudApiTransport`.

        Args:
            phone_digits (str): Numero destinatario con prefisso internazionale in sole cifre.
            file_path (str): Percorso del file allegato locale sul Server.
            caption_text (str): Didascalia opzionale da associare all'allegato.
            prefer_desktop (bool): Ignorato in modalità Cloud API.
            auto_send (bool): Ignorato in modalità Cloud API.
            wait_for_completion (bool): Ignorato in modalità Cloud API.

        Returns:
            tuple[bool, str, str, str]: Quadrupla `(success, 'meta_cloud_api', target_uri, error_message)`.
        """
        _ = (prefer_desktop, auto_send, wait_for_completion)
        file_err = validate_whatsapp_attachment_file(file_path)
        if file_err:
            return False, "meta_cloud_api", "", file_err
        pnid = (self.config.phone_number_id or "").strip()
        if not pnid or not self.config.access_token.strip():
            return (
                False,
                "meta_cloud_api",
                "",
                "Meta Cloud API non configurata (mancano phone_number_id o access_token).",
            )
        clean_digits = self._clean_digits(phone_digits)
        if not clean_digits:
            return False, "meta_cloud_api", "", "Numero destinatario mancante o non valido."

        media_id, up_err = self._upload_media(file_path)
        if not media_id:
            return False, "meta_cloud_api", "", up_err

        ext = os.path.splitext(file_path)[1].lower()
        is_image = ext in (".png", ".jpg", ".jpeg", ".webp")
        safe_caption = (caption_text or "").strip()[:1024]
        filename = os.path.basename(file_path) or "allegato.pdf"
        if is_image:
            img_obj: dict[str, Any] = {"id": media_id}
            if safe_caption:
                img_obj["caption"] = safe_caption
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": clean_digits,
                "type": "image",
                "image": img_obj,
            }
        else:
            doc_obj: dict[str, Any] = {"id": media_id, "filename": filename}
            if safe_caption:
                doc_obj["caption"] = safe_caption
            payload = {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": clean_digits,
                "type": "document",
                "document": doc_obj,
            }

        ok, body, err = self._request_json("POST", f"{pnid}/messages", payload=payload)
        if not ok:
            return False, "meta_cloud_api", "", err
        msgs = body.get("messages") or []
        wamid = str((msgs[0] or {}).get("id") or "") if msgs and isinstance(msgs[0], dict) else ""
        return True, "meta_cloud_api", f"wamid:{wamid}" if wamid else "meta://sent", ""

    def fetch_templates(self) -> tuple[bool, list[dict[str, Any]], str]:
        """Recupera l'elenco dei Message Template dal WhatsApp Business Account Meta (`fetch_templates`) di `MetaCloudApiTransport`.

        Returns:
            tuple[bool, list[dict[str, Any]], str]: Tripla `(ok, templates_list, error_message)`.
        """
        waba_id = (self.config.business_account_id or "").strip()
        if not waba_id or not self.config.access_token.strip():
            return (
                False,
                [],
                "Per elencare i template è necessario configurare WABA Business Account ID e Access Token.",
            )
        ok, body, err = self._request_json("GET", f"{waba_id}/message_templates?limit=100")
        if not ok:
            return False, [], err
        items = body.get("data") or []
        if not isinstance(items, list):
            return True, [], ""
        result = [
            {
                "name": str(t.get("name") or ""),
                "language": str(t.get("language") or ""),
                "status": str(t.get("status") or ""),
                "category": str(t.get("category") or ""),
            }
            for t in items
            if isinstance(t, dict) and t.get("name")
        ]
        return True, result, ""

    def test_connection(self) -> tuple[bool, str, dict[str, Any]]:
        """Verifica la connettività HTTPS con Meta Cloud API interrogando il `phone_number_id` (`test_connection`) di `MetaCloudApiTransport`.

        Returns:
            tuple[bool, str, dict[str, Any]]: Tripla `(ok, message, phone_metadata)`.
        """
        pnid = (self.config.phone_number_id or "").strip()
        if not pnid or not self.config.access_token.strip():
            return (
                False,
                "Configurare almeno Phone Number ID e Access Token per testare Meta Cloud API.",
                {},
            )
        ok, body, err = self._request_json(
            "GET",
            f"{pnid}?fields=verified_name,display_phone_number,quality_rating",
        )
        if not ok:
            return False, err, {}
        verified = str(body.get("verified_name") or "").strip()
        phone_disp = str(body.get("display_phone_number") or "").strip()
        msg = f"Connessione Meta Cloud API OK ({verified or pnid} {phone_disp})".strip()
        return True, msg, body
