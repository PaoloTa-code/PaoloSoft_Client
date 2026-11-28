"""Modulo `services/email/transport.py` dedicato a trasporto (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations

import imaplib
import logging
import re
import smtplib
import time  # noqa: F401 - preserved for test monkeypatching services.email.transport.time.sleep
from typing import List, Optional, Tuple

from services.email.imap_client import (
    append_to_sent_and_mark_answered,
    create_imap_client as _create_imap_client_impl,
    fetch_inbox_messages as _fetch_inbox_messages_impl,
    list_imap_folders as _list_imap_folders_impl,
    resolve_sent_folder as _resolve_sent_folder_impl,
)
from services.email.mime_parser import (
    EMAIL_REGEX,
    build_email_subject,
    build_outbound_mime_message,
    build_reply_subject,
    decode_imap_utf7,
    decode_mime_header_value,
    encode_imap_utf7,
    extract_snippet_lines,
    format_email_date,
    format_quoted_reply_html,
    format_quoted_reply_plain,
    html_to_plain_text,
    parse_raw_email_bytes,
    plain_text_to_basic_html,
    sanitize_incoming_html,
    validate_email_address,
)
from services.email.models import EmailConfig, EmailSendRequest, IncomingEmailMessage
from services.email.smtp_sender import (
    create_smtp_client as _create_smtp_client_impl,
    test_smtp_connection as _test_smtp_connection_impl,
)

logger = logging.getLogger(__name__)


class EmailService:
    """Classe `EmailService` che rappresenta e gestisce email servizio (del servizio Email SMTP/IMAP e firme operatore).
    """

    @staticmethod
    def _create_smtp_client(config: EmailConfig) -> smtplib.SMTP:
        """Costruisce e restituisce SMTP client (`_create_smtp_client`) di `EmailService`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).

        Returns:
            smtplib.SMTP: Istanza di `smtplib.SMTP` risultante dall'esecuzione.
        """
        return _create_smtp_client_impl(config)

    @staticmethod
    def _create_imap_client(config: EmailConfig) -> imaplib.IMAP4:
        """Costruisce e restituisce IMAP client (`_create_imap_client`) di `EmailService`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).

        Returns:
            imaplib.IMAP4: Istanza di `imaplib.IMAP4` risultante dall'esecuzione.
        """
        return _create_imap_client_impl(config)

    @classmethod
    def test_smtp(cls, config: EmailConfig) -> Tuple[bool, str]:
        """Esegue l'operazione di test SMTP (`test_smtp`) di `EmailService`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).

        Returns:
            Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _test_smtp_connection_impl(config, create_client_fn=cls._create_smtp_client)

    @classmethod
    def list_imap_folders(cls, config: EmailConfig) -> Tuple[bool, str, List[str]]:
        """Elenca gli elementi relativi a IMAP cartelle (`list_imap_folders`) di `EmailService`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).

        Returns:
            Tuple[bool, str, List[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _list_imap_folders_impl(config, create_client_fn=cls._create_imap_client)

    @classmethod
    def resolve_sent_folder(cls, client: imaplib.IMAP4, requested_name: str) -> Tuple[bool, str]:
        """Individua e risolve Posta Inviata cartella (`resolve_sent_folder`) di `EmailService`.

        Args:
            client (imaplib.IMAP4): Parametro relativo a client (`client`).
            requested_name (str): Stringa o testo per requested nome (`requested_name`).

        Returns:
            Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _resolve_sent_folder_impl(client, requested_name)

    @classmethod
    def fetch_inbox_messages(
        cls,
        config: EmailConfig,
        search_query: str = "",
        folder: str = "INBOX",
        limit: int = 25,
    ) -> Tuple[bool, str, List[IncomingEmailMessage]]:
        """Recupera e restituisce casella Posta in Arrivo messaggi (`fetch_inbox_messages`) di `EmailService`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            search_query (str): Parametro relativo a ricerca query (`search_query`).
            folder (str): Parametro relativo a cartella (`folder`).
            limit (int): Numero massimo di record o messaggi da restituire.

        Returns:
            Tuple[bool, str, List[IncomingEmailMessage]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return _fetch_inbox_messages_impl(
            config,
            search_query=search_query,
            folder=folder,
            limit=limit,
            create_client_fn=cls._create_imap_client,
        )

    @classmethod
    def send_request(cls, config: EmailConfig, request: EmailSendRequest) -> Tuple[bool, str]:
        """Invia o notifica richiesta (`send_request`) di `EmailService`.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            request (EmailSendRequest): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).

        Returns:
            Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return cls.send_email_guaranteed(
            recipient=request.recipient,
            subject=request.subject,
            html_content=request.html_content,
            config=config,
            custom_plain_text=request.custom_plain_text,
            in_reply_to=request.in_reply_to,
            references=request.references,
            reply_to_uid=request.reply_to_uid,
            reply_to_folder=request.reply_to_folder,
            attachments=request.attachments,
        )

    @classmethod
    def send_email_guaranteed(
        cls,
        recipient: str,
        subject: str,
        html_content: str,
        config: EmailConfig,
        custom_plain_text: Optional[str] = None,
        in_reply_to: Optional[str] = None,
        references: Optional[str] = None,
        reply_to_uid: Optional[str] = None,
        reply_to_folder: str = "INBOX",
        attachments: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        """Invia o notifica email garantito con copia Inviata (`send_email_guaranteed`) di `EmailService`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            subject (str): Parametro relativo a oggetto dell'email (`subject`).
            html_content (str): Contenuto del messaggio o del documento formattato in HTML.
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            custom_plain_text (Optional[str]): Stringa o testo per personalizzato testo semplice testo (`custom_plain_text`).
            in_reply_to (Optional[str]): Parametro relativo a in risposta a (`in_reply_to`).
            references (Optional[str]): Parametro relativo a riferimenti (`references`).
            reply_to_uid (Optional[str]): Parametro relativo a risposta a UID messaggio IMAP (`reply_to_uid`).
            reply_to_folder (str): Parametro relativo a risposta a cartella (`reply_to_folder`).
            attachments (Optional[List[str]]): Parametro relativo a allegati (`attachments`).

        Returns:
            Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        clean_recipients = [
            r.strip() for r in re.split(r"[,;]+", recipient or "") if r.strip()
        ]
        if not clean_recipients:
            return False, "Nessun indirizzo email specificato per il destinatario."

        for rec in clean_recipients:
            valid, err = validate_email_address(rec)
            if not valid:
                return False, err or f"Indirizzo email non valido: '{rec}'."

        if not (config.sender_email or "").strip():
            return False, "Indirizzo email mittente non configurato nelle impostazioni."

        imap_client: Optional[imaplib.IMAP4] = None
        verified_sent_folder: str = config.imap_sent_folder or "Sent"

        if config.imap_append_sent:
            try:
                imap_client = cls._create_imap_client(config)
                found, verified_sent_folder = cls.resolve_sent_folder(
                    imap_client, config.imap_sent_folder
                )
                if not found:
                    imap_client.logout()
                    return (
                        False,
                        f"Invio annullato per salvaguardia: impossibile accedere alla cartella Posta Inviata "
                        f"'{config.imap_sent_folder}' sul server IMAP. Nessuna email è stata inviata.",
                    )
            except Exception as exc:
                if imap_client:
                    try:
                        imap_client.logout()
                    except Exception as close_exc:
                        logger.debug("Ignoring IMAP logout error after preflight failure: %s", close_exc)
                return (
                    False,
                    f"Invio annullato per salvaguardia: errore di connessione/autenticazione IMAP:\n{str(exc)}\n"
                    "Nessuna email è stata inviata al destinatario per evitare la perdita della copia inviata.",
                )

        raw_bytes, recipients_list = build_outbound_mime_message(
            clean_recipients=clean_recipients,
            subject=subject,
            html_content=html_content,
            config=config,
            custom_plain_text=custom_plain_text,
            in_reply_to=in_reply_to,
            references=references,
            attachments=attachments,
        )

        smtp_client: Optional[smtplib.SMTP] = None
        try:
            smtp_client = cls._create_smtp_client(config)
            smtp_client.sendmail(config.sender_email.strip(), recipients_list, raw_bytes)
        except Exception as exc:
            if imap_client:
                try:
                    imap_client.logout()
                except Exception as close_exc:
                    logger.debug("Ignoring IMAP logout error after SMTP failure: %s", close_exc)
            return False, f"Errore durante l'invio SMTP al server:\n{str(exc)}"
        finally:
            if smtp_client is not None:
                try:
                    smtp_client.quit()
                except Exception as quit_exc:
                    logger.debug("Ignoring SMTP quit cleanup error: %s", quit_exc)

        if not config.imap_append_sent:
            return True, "Email inviata con successo via SMTP (salvataggio automatico lato server)."

        append_success, last_append_error = append_to_sent_and_mark_answered(
            config,
            imap_client=imap_client,
            verified_sent_folder=verified_sent_folder,
            raw_bytes=raw_bytes,
            reply_to_uid=reply_to_uid,
            reply_to_folder=reply_to_folder,
            create_client_fn=cls._create_imap_client,
            sleep_fn=lambda s: time.sleep(s),
        )

        if not append_success:
            return (
                False,
                "ATTENZIONE: L'email è stata spedita via SMTP, ma il salvataggio nella cartella Posta Inviata IMAP "
                f"ha fallito dopo 3 tentativi ({last_append_error}).",
            )

        return True, "Email inviata e salvata con successo nella cartella Posta Inviata."


__all__ = [
    "EMAIL_REGEX",
    "EmailService",
    "build_email_subject",
    "build_reply_subject",
    "decode_imap_utf7",
    "decode_mime_header_value",
    "encode_imap_utf7",
    "extract_snippet_lines",
    "format_email_date",
    "format_quoted_reply_html",
    "format_quoted_reply_plain",
    "html_to_plain_text",
    "parse_raw_email_bytes",
    "plain_text_to_basic_html",
    "sanitize_incoming_html",
    "validate_email_address",
]
