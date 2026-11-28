"""Modulo `microservices/clients/email_client.py` dedicato a email client (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import base64
import os
from typing import Any, Optional

from microservices.clients.base import BaseServiceClient
from microservices.common.http_client import (
    ServiceApiError,
    ServiceClientError,
)
from services.email import (
    EmailConfig,
    IncomingEmailMessage,
    OperatorSignature,
)


def _email_config_to_write_payload(
    cfg: EmailConfig,
    *,
    omit_empty_passwords: bool = False,
) -> dict[str, Any]:
    """Esegue l'operazione di email configurazione a scrittura payload (`_email_config_to_write_payload`) (dell'architettura Microservizi FastAPI).

    Args:
        cfg (EmailConfig): Parametro relativo a configurazione (`cfg`).
        omit_empty_passwords (bool): Parametro relativo a omit vuoto passwords (`omit_empty_passwords`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    smtp_pwd: Optional[str] = cfg.smtp_password
    imap_pwd: Optional[str] = cfg.imap_password
    if omit_empty_passwords:
        if not smtp_pwd:
            smtp_pwd = None
        if not imap_pwd:
            imap_pwd = None
    return {
        "smtp_host": cfg.smtp_host,
        "smtp_port": cfg.smtp_port,
        "smtp_encryption": cfg.smtp_encryption,
        "smtp_username": cfg.smtp_username,
        "smtp_password": smtp_pwd,
        "sender_name": cfg.sender_name,
        "sender_email": cfg.sender_email,
        "imap_host": cfg.imap_host,
        "imap_port": cfg.imap_port,
        "imap_encryption": cfg.imap_encryption,
        "imap_username": cfg.imap_username,
        "imap_password": imap_pwd,
        "imap_sent_folder": cfg.imap_sent_folder,
        "imap_append_sent": cfg.imap_append_sent,
        "email_bcc_self": cfg.email_bcc_self,
    }


class EmailServiceClient(BaseServiceClient):
    """Modello ORM SQLAlchemy `EmailServiceClient` per la persistenza di email servizio client (dell'architettura Microservizi FastAPI).
    """

    def __init__(self, **kwargs: Any) -> None:
        """Inizializza una nuova istanza di `EmailServiceClient` configurando lo stato interno e le dipendenze.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__("email", **kwargs)

    def send_email(
        self,
        *,
        recipient: str,
        subject: str,
        html_content: str,
        custom_plain_text: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
        reply_to_uid: Optional[str] = None,
        reply_to_folder: str = "INBOX",
        signature_id: Optional[int] = None,
        append_default_signature: bool = False,
        attachments: Optional[list[str]] = None,
        attachments_bytes: Optional[list[tuple[str, bytes]]] = None,
        default_sender_name: str = "",
        config_override: Optional[EmailConfig] = None,
    ) -> tuple[bool, str]:
        """Invia o notifica email (`send_email`) di `EmailServiceClient`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            subject (str): Parametro relativo a oggetto dell'email (`subject`).
            html_content (str): Contenuto del messaggio o del documento formattato in HTML.
            custom_plain_text (Optional[str]): Stringa o testo per personalizzato testo semplice testo (`custom_plain_text`).
            in_reply_to (Optional[str]): Parametro relativo a in risposta a (`in_reply_to`).
            references (Optional[str]): Parametro relativo a riferimenti (`references`).
            reply_to_uid (Optional[str]): Parametro relativo a risposta a UID messaggio IMAP (`reply_to_uid`).
            reply_to_folder (str): Parametro relativo a risposta a cartella (`reply_to_folder`).
            signature_id (Optional[int]): Identificativo univoco relativo a firma email (`signature_id`).
            append_default_signature (bool): Parametro relativo a accodamento predefinito firma email (`append_default_signature`).
            attachments (Optional[list[str]]): Parametro relativo a allegati (`attachments`).
            attachments_bytes (Optional[list[tuple[str, bytes]]]): Parametro relativo a allegati byte (`attachments_bytes`).
            default_sender_name (str): Stringa o testo per predefinito mittente nome (`default_sender_name`).
            config_override (Optional[EmailConfig]): Parametro relativo a configurazione sovrascrittura (`config_override`).

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        b64_items: list[dict[str, str]] = []
        for fname, raw in attachments_bytes or []:
            b64_items.append(
                {
                    "filename": fname,
                    "content_base64": base64.b64encode(raw).decode("ascii"),
                }
            )
        for path in attachments or []:
            if path and os.path.isfile(path):
                with open(path, "rb") as fh:
                    b64_items.append(
                        {
                            "filename": os.path.basename(path),
                            "content_base64": base64.b64encode(fh.read()).decode("ascii"),
                        }
                    )
        try:
            payload: dict[str, Any] = {
                "recipient": recipient,
                "subject": subject,
                "html_content": html_content,
                "custom_plain_text": custom_plain_text,
                "in_reply_to": in_reply_to,
                "references": references,
                "reply_to_uid": reply_to_uid,
                "reply_to_folder": reply_to_folder,
                "signature_id": signature_id,
                "append_default_signature": append_default_signature,
                "attachments_paths": [],
                "attachments_base64": b64_items,
                "default_sender_name": default_sender_name,
            }
            if config_override is not None:
                payload["config_override"] = _email_config_to_write_payload(
                    config_override,
                    omit_empty_passwords=True,
                )
            res = self._http().post("/api/v1/email/send", json=payload)
            return bool(res.get("ok", True)), str(res.get("message") or "")
        except ServiceClientError as exc:
            return False, str(exc)

    def test_connection(
        self,
        *,
        mode: str = "full",
        config: Optional[EmailConfig] = None,
        omit_empty_passwords: bool = False,
    ) -> dict[str, Any]:
        """Esegue l'operazione di test connessione (`test_connection`) di `EmailServiceClient`.

        Args:
            mode (str): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            config (Optional[EmailConfig]): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            omit_empty_passwords (bool): Parametro relativo a omit vuoto passwords (`omit_empty_passwords`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        eff_mode = (mode or "full").strip().lower()
        payload: Optional[dict[str, Any]] = None
        if eff_mode != "full" or config is not None:
            payload = {"mode": eff_mode}
            if config is not None:
                payload["config"] = _email_config_to_write_payload(
                    config,
                    omit_empty_passwords=omit_empty_passwords,
                )
        return self._http().post("/api/v1/email/test-connection", json=payload)

    def fetch_inbox(
        self,
        *,
        search_query: str = "",
        folder: str = "INBOX",
        limit: int = 25,
        config_override: Optional[EmailConfig] = None,
    ) -> tuple[bool, str, list[IncomingEmailMessage]]:
        """Recupera e restituisce casella Posta in Arrivo (`fetch_inbox`) di `EmailServiceClient`.

        Args:
            search_query (str): Parametro relativo a ricerca query (`search_query`).
            folder (str): Parametro relativo a cartella (`folder`).
            limit (int): Numero massimo di record o messaggi da restituire.
            config_override (Optional[EmailConfig]): Parametro relativo a configurazione sovrascrittura (`config_override`).

        Returns:
            tuple[bool, str, list[IncomingEmailMessage]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        params: dict[str, Any] = {"query": search_query, "folder": folder, "limit": limit}
        if config_override is not None:
            params["imap_host"] = config_override.imap_host or ""
        try:
            res = self._http().get(
                "/api/v1/email/inbox",
                params=params,
            )
        except ServiceClientError as exc:
            return False, str(exc), []
        msgs = [
            IncomingEmailMessage(
                uid=m["uid"],
                folder=m.get("folder", folder),
                message_id=m.get("message_id", ""),
                references=m.get("references", ""),
                subject=m.get("subject", ""),
                sender_name=m.get("sender_name", ""),
                sender_email=m.get("sender_email", ""),
                reply_to_email=m.get("reply_to_email", ""),
                date_str=m.get("date_str", ""),
                formatted_date=m.get("formatted_date", ""),
                snippet=m.get("snippet", ""),
                plain_body=m.get("plain_body", ""),
                html_body=m.get("html_body", ""),
            )
            for m in res.get("messages", [])
        ]
        return bool(res.get("ok")), str(res.get("message") or ""), msgs

    def list_signatures(self) -> list[OperatorSignature]:
        """Elenca gli elementi relativi a firme email (`list_signatures`) di `EmailServiceClient`.

        Returns:
            list[OperatorSignature]: Collezione degli elementi estratti o elaborati.
        """
        res = self._http().get("/api/v1/email/signatures")
        items = res.get("data", res) if isinstance(res, dict) else res
        return [
            OperatorSignature(
                id=int(s["id"]),
                operator_name=s["operator_name"],
                department=s["department"],
                html_content=s["html_content"],
                is_default=bool(s["is_default"]),
                sort_order=int(s["sort_order"]),
            )
            for s in (items if isinstance(items, list) else [])
        ]

    def save_signature(
        self,
        *,
        operator_name: str,
        department: str,
        html_content: str,
        is_default: bool,
        sort_order: int,
        signature_id: Optional[int] = None,
    ) -> int:
        """Salva in modo persistente firma email (`save_signature`) di `EmailServiceClient`.

        Args:
            operator_name (str): Stringa o testo per operatore nome (`operator_name`).
            department (str): Parametro relativo a department (`department`).
            html_content (str): Contenuto del messaggio o del documento formattato in HTML.
            is_default (bool): Flag booleano di controllo per verifica predefinito (`is_default`).
            sort_order (int): Parametro relativo a ordinamento ordine (`sort_order`).
            signature_id (Optional[int]): Identificativo univoco relativo a firma email (`signature_id`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        payload = {
            "operator_name": operator_name,
            "department": department,
            "html_content": html_content,
            "is_default": is_default,
            "sort_order": sort_order,
        }
        if signature_id is not None:
            res = self._http().put(f"/api/v1/email/signatures/{signature_id}", json=payload)
        else:
            res = self._http().post("/api/v1/email/signatures", json=payload)
        return int(res["id"])

    def delete_signature(self, signature_id: int) -> bool:
        """Rimuove o azzera firma email (`delete_signature`) di `EmailServiceClient`.

        Args:
            signature_id (int): Identificativo univoco relativo a firma email (`signature_id`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        self._http().delete(f"/api/v1/email/signatures/{signature_id}")
        return True

    def set_default_signature(self, signature_id: int) -> bool:
        """Imposta e aggiorna predefinito firma email (`set_default_signature`) di `EmailServiceClient`.

        Args:
            signature_id (int): Identificativo univoco relativo a firma email (`signature_id`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        self._http().post(f"/api/v1/email/signatures/{signature_id}/default")
        return True

    def get_signature(self, signature_id: int) -> Optional[OperatorSignature]:
        """Recupera e restituisce firma email (`get_signature`) di `EmailServiceClient`.

        Args:
            signature_id (int): Identificativo univoco relativo a firma email (`signature_id`).

        Returns:
            Optional[OperatorSignature]: Istanza di `Optional[OperatorSignature]` risultante dall'esecuzione.
        """
        try:
            res = self._http().get(f"/api/v1/email/signatures/{signature_id}")
        except ServiceApiError as exc:
            if exc.status_code == 404:
                return None
            raise
        return OperatorSignature(
            id=int(res["id"]),
            operator_name=res["operator_name"],
            department=res["department"],
            html_content=res["html_content"],
            is_default=bool(res["is_default"]),
            sort_order=int(res["sort_order"]),
        )

    def count_signatures(self) -> int:
        """Calcola firme email (`count_signatures`) di `EmailServiceClient`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return len(self.list_signatures())

    def load_email_config(self, *, default_sender_name: str = "") -> EmailConfig:
        """Carica e inizializza email configurazione (`load_email_config`) di `EmailServiceClient`.

        Args:
            default_sender_name (str): Stringa o testo per predefinito mittente nome (`default_sender_name`).

        Returns:
            EmailConfig: Istanza di `EmailConfig` risultante dall'esecuzione.
        """
        s = self.load_config_summary()
        return EmailConfig(
            smtp_host=str(s.get("smtp_host") or ""),
            smtp_port=int(s.get("smtp_port") or 587),
            smtp_encryption=str(s.get("smtp_encryption") or "STARTTLS"),
            smtp_username=str(s.get("smtp_username") or ""),
            smtp_password="",
            sender_name=str(s.get("sender_name") or default_sender_name or ""),
            sender_email=str(s.get("sender_email") or ""),
            imap_host=str(s.get("imap_host") or ""),
            imap_port=int(s.get("imap_port") or 993),
            imap_encryption=str(s.get("imap_encryption") or "SSL/TLS"),
            imap_username=str(s.get("imap_username") or ""),
            imap_password="",
            imap_sent_folder=str(s.get("imap_sent_folder") or "Sent"),
            imap_append_sent=bool(s.get("imap_append_sent", True)),
            email_bcc_self=bool(s.get("email_bcc_self", False)),
        )

    def load_config_summary(self) -> dict[str, Any]:
        """Carica e inizializza configurazione riepilogo (`load_config_summary`) di `EmailServiceClient`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return self._http().get("/api/v1/email/config")

    def save_config(self, config: EmailConfig, *, omit_empty_passwords: bool = False) -> None:
        """Salva in modo persistente configurazione (`save_config`) di `EmailServiceClient`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            omit_empty_passwords (bool): Parametro relativo a omit vuoto passwords (`omit_empty_passwords`).
        """
        self._http().put(
            "/api/v1/email/config",
            json=_email_config_to_write_payload(
                config,
                omit_empty_passwords=omit_empty_passwords,
            ),
        )
