"""Modulo `services/email/imap_client.py` dedicato a IMAP client (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations
from core.exceptions import EmailServerNotConfiguredError

import imaplib
import logging
import re
import ssl
import time
from typing import Callable, List, Optional, Tuple

from services.email.mime_parser import (
    decode_imap_utf7,
    encode_imap_utf7,
    parse_raw_email_bytes,
)
from services.email.models import EmailConfig, IncomingEmailMessage

logger = logging.getLogger(__name__)


def create_imap_client(config: EmailConfig) -> imaplib.IMAP4:
    """Costruisce e restituisce IMAP client (`create_imap_client`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).

    Returns:
        imaplib.IMAP4: Istanza di `imaplib.IMAP4` risultante dall'esecuzione.

    Raises:
        EmailServerNotConfiguredError: Se si verifica una condizione di errore gestita da `EmailServerNotConfiguredError`.
    """
    host = (config.imap_host or "").strip()
    port = int(config.imap_port or 993)
    enc = (config.imap_encryption or "SSL/TLS").upper()

    if not host:
        raise EmailServerNotConfiguredError("Server IMAP non configurato.")

    if enc == "SSL/TLS":
        context = ssl.create_default_context()
        client = imaplib.IMAP4_SSL(host, port, ssl_context=context, timeout=12)
    else:
        client = imaplib.IMAP4(host, port, timeout=12)
        if enc == "STARTTLS":
            context = ssl.create_default_context()
            client.starttls(ssl_context=context)

    user = (config.imap_username or "").strip()
    pwd = config.imap_password or ""
    if user and pwd:
        client.login(user, pwd)
    return client


def _quote_imap_folder(folder_name: str) -> str:
    """Esegue l'operazione di preventivo IMAP cartella (`_quote_imap_folder`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        folder_name (str): Stringa o testo per cartella nome (`folder_name`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    encoded = encode_imap_utf7(folder_name or "INBOX")
    if (" " in encoded or "&" in encoded) and not encoded.startswith('"'):
        return f'"{encoded}"'
    return encoded


def list_imap_folders(
    config: EmailConfig,
    create_client_fn: Optional[Callable[[EmailConfig], imaplib.IMAP4]] = None,
) -> Tuple[bool, str, List[str]]:
    """Elenca gli elementi relativi a IMAP cartelle (`list_imap_folders`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
        create_client_fn (Optional[Callable[[EmailConfig], imaplib.IMAP4]]): Funzione callable o callback per creazione client funzione (`create_client_fn`).

    Returns:
        Tuple[bool, str, List[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    factory = create_client_fn or create_imap_client
    client = None
    try:
        client = factory(config)
        status, folder_data = client.list()

        if status != "OK" or not folder_data:
            return False, "Impossibile recuperare l'elenco delle cartelle IMAP.", []

        folders: List[str] = []
        for item in folder_data:
            if isinstance(item, bytes):
                item = item.decode("ascii", errors="replace")
            match = re.search(r'(?:"([^"]+)"|([^\s"]+))\s*$', item.strip())
            if match:
                raw_folder = (match.group(1) or match.group(2) or "").strip()
                folder_name = decode_imap_utf7(raw_folder)
                if folder_name and folder_name not in folders:
                    folders.append(folder_name)
        return True, "Cartelle recuperate con successo.", folders
    except Exception as exc:
        return False, f"Errore connessione IMAP:\n{str(exc)}", []
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception as exc:
                logger.debug("Ignoring IMAP logout error during list_imap_folders: %s", exc)


def resolve_sent_folder(client: imaplib.IMAP4, requested_name: str) -> Tuple[bool, str]:
    """Individua e risolve Posta Inviata cartella (`resolve_sent_folder`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        client (imaplib.IMAP4): Parametro relativo a client (`client`).
        requested_name (str): Stringa o testo per requested nome (`requested_name`).

    Returns:
        Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    candidates: list[str] = []
    if requested_name:
        candidates.append(requested_name.strip().strip('"'))
    for alias in ["Sent", "Posta inviata", "INBOX.Sent", "Sent Messages", "Sent Items", "INBOX/Sent"]:
        if alias not in candidates:
            candidates.append(alias)

    for folder in candidates:
        safe_folder = _quote_imap_folder(folder)
        try:
            status, _ = client.select(safe_folder, readonly=True)
            if status == "OK":
                return True, safe_folder
        except Exception as exc:
            logger.debug("IMAP Sent candidate '%s' probe skipped: %s", safe_folder, exc)
            continue

    return False, requested_name or "Sent"


def fetch_inbox_messages(
    config: EmailConfig,
    search_query: str = "",
    folder: str = "INBOX",
    limit: int = 25,
    create_client_fn: Optional[Callable[[EmailConfig], imaplib.IMAP4]] = None,
) -> Tuple[bool, str, List[IncomingEmailMessage]]:
    """Recupera e restituisce casella Posta in Arrivo messaggi (`fetch_inbox_messages`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
        search_query (str): Parametro relativo a ricerca query (`search_query`).
        folder (str): Parametro relativo a cartella (`folder`).
        limit (int): Numero massimo di record o messaggi da restituire.
        create_client_fn (Optional[Callable[[EmailConfig], imaplib.IMAP4]]): Funzione callable o callback per creazione client funzione (`create_client_fn`).

    Returns:
        Tuple[bool, str, List[IncomingEmailMessage]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if not (config.imap_host or "").strip():
        return False, "Server IMAP non configurato nelle Impostazioni Email.", []

    factory = create_client_fn or create_imap_client
    client: Optional[imaplib.IMAP4] = None
    try:
        client = factory(config)
        safe_folder = _quote_imap_folder(folder or "INBOX")
        status, _ = client.select(safe_folder, readonly=True)
        if status != "OK":
            return False, f"Impossibile aprire la cartella IMAP '{folder}'.", []

        query_clean = (search_query or "").strip()
        candidate_uids: list[str] = []
        seen_uids: set[str] = set()

        if query_clean and '"' not in query_clean and "\\" not in query_clean:
            is_ascii_q = all(0x20 <= ord(c) <= 0x7E for c in query_clean)
            for criterion in ("FROM", "TEXT"):
                try:
                    if is_ascii_q:
                        st, data = client.uid("SEARCH", None, criterion, f'"{query_clean}"')
                    else:
                        st, data = client.uid("SEARCH", "UTF-8", criterion, f'"{query_clean}"'.encode("utf-8"))
                    if st == "OK" and data and data[0]:
                        for u in data[0].decode("ascii", errors="ignore").split():
                            if u not in seen_uids:
                                seen_uids.add(u)
                                candidate_uids.append(u)
                except Exception as exc:
                    logger.debug("IMAP UID SEARCH %s failed: %s", criterion, exc)

        if not query_clean or len(candidate_uids) < limit:
            try:
                st_all, data_all = client.uid("SEARCH", None, "ALL")
                if st_all == "OK" and data_all and data_all[0]:
                    all_uids = data_all[0].decode("ascii", errors="ignore").split()
                    scan_window = max(limit * 3, 45) if query_clean else max(limit, 25)
                    for u in all_uids[-scan_window:]:
                        if u not in seen_uids:
                            seen_uids.add(u)
                            candidate_uids.append(u)
            except Exception as exc:
                logger.debug("IMAP UID SEARCH ALL fallback failed: %s", exc)

        if not candidate_uids:
            return True, "Nessun messaggio trovato nella casella di posta.", []

        def _uid_sort_key(u: str) -> int:
            """Esegue l'operazione di UID messaggio IMAP ordinamento chiave (`_uid_sort_key`) (del servizio Email SMTP/IMAP e firme operatore).

            Args:
                u (str): Parametro relativo a u (`u`).

            Returns:
                int: Valore numerico o monetario calcolato.
            """
            try:
                return int(u)
            except ValueError:
                return 0

        candidate_uids.sort(key=_uid_sort_key, reverse=True)

        results: List[IncomingEmailMessage] = []
        q_lower = query_clean.lower()
        uid_hdr_re = re.compile(rb"\bUID\s+(\d+)\b", re.IGNORECASE)
        partial_fetch_spec = (
            "(BODY.PEEK[HEADER.FIELDS (DATE FROM REPLY-TO TO SUBJECT MESSAGE-ID REFERENCES "
            "CONTENT-TYPE CONTENT-TRANSFER-ENCODING MIME-VERSION)] BODY.PEEK[TEXT]<0.16384>)"
        )

        def _collect_fetch_bytes(f_data: Any, uid_hint: Optional[str]) -> dict[str, bytes]:
            """Analizza ed estrae recupero byte (`_collect_fetch_bytes`) (del servizio Email SMTP/IMAP e firme operatore).

            Args:
                f_data (Any): Parametro relativo a f dati (`f_data`).
                uid_hint (Optional[str]): Parametro relativo a UID messaggio IMAP suggerimento (`uid_hint`).

            Returns:
                dict[str, bytes]: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            chunks_by_uid: dict[str, list[bytes]] = {}
            current_uid = uid_hint
            for item in f_data or ():
                if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                    hdr_bytes = item[0] if isinstance(item[0], (bytes, bytearray)) else b""
                    m_uid = uid_hdr_re.search(hdr_bytes)
                    if m_uid:
                        current_uid = m_uid.group(1).decode("ascii", errors="ignore")
                    target_u = current_uid or uid_hint
                    if target_u:
                        chunks_by_uid.setdefault(target_u, []).append(item[1])
                elif isinstance(item, (bytes, bytearray)) and bytes(item).strip() == b")":
                    current_uid = uid_hint
            merged: dict[str, bytes] = {}
            for uid_k, parts in chunks_by_uid.items():
                if len(parts) == 1:
                    merged[uid_k] = parts[0]
                else:
                    head = parts[0].rstrip(b"\r\n")
                    tail = b"\r\n".join(parts[1:])
                    merged[uid_k] = head + b"\r\n\r\n" + tail
            return merged

        def _fetch_uid_chunk(chunk_uids: list[str]) -> dict[str, bytes]:
            """Recupera e restituisce UID messaggio IMAP chunk (`_fetch_uid_chunk`) (del servizio Email SMTP/IMAP e firme operatore).

            Args:
                chunk_uids (list[str]): Parametro relativo a chunk UID messaggi IMAP (`chunk_uids`).

            Returns:
                dict[str, bytes]: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            msg_map: dict[str, bytes] = {}
            uid_hint = chunk_uids[0] if len(chunk_uids) == 1 else None
            for spec in (partial_fetch_spec, "(BODY.PEEK[])"):
                try:
                    f_status, f_data = client.uid("FETCH", ",".join(chunk_uids), spec)
                    if f_status == "OK" and f_data:
                        msg_map = _collect_fetch_bytes(f_data, uid_hint)
                        if msg_map:
                            break
                except Exception as exc:
                    logger.debug("IMAP batched UID FETCH (%s) failed for %d UIDs: %s", spec, len(chunk_uids), exc)

            if len(chunk_uids) > 1 and not msg_map:
                for single_u in chunk_uids:
                    for spec in (partial_fetch_spec, "(BODY.PEEK[])"):
                        try:
                            st1, d1 = client.uid("FETCH", single_u, spec)
                            if st1 == "OK" and d1:
                                single_map = _collect_fetch_bytes(d1, single_u)
                                if single_u in single_map:
                                    msg_map[single_u] = single_map[single_u]
                                    break
                        except Exception as exc:
                            logger.debug("IMAP single UID FETCH failed for %s: %s", single_u, exc)
            return msg_map

        chunk_size = min(max(limit * 2, 10), 25)
        for offset in range(0, len(candidate_uids), chunk_size):
            if len(results) >= limit:
                break
            chunk = candidate_uids[offset : offset + chunk_size]
            raw_map = _fetch_uid_chunk(chunk)
            for uid_str in chunk:
                if len(results) >= limit:
                    break
                raw_msg_bytes = raw_map.get(uid_str)
                if not raw_msg_bytes:
                    continue
                try:
                    parsed_msg = parse_raw_email_bytes(
                        raw_msg_bytes, uid=uid_str, folder=folder or "INBOX"
                    )

                    if q_lower:
                        haystack = " ".join(
                            [
                                parsed_msg.sender_email,
                                parsed_msg.reply_to_email,
                                parsed_msg.sender_name,
                                parsed_msg.subject,
                                parsed_msg.snippet,
                                parsed_msg.plain_body[:1000],
                            ]
                        ).lower()
                        if q_lower not in haystack:
                            continue

                    results.append(parsed_msg)
                except Exception as exc:
                    logger.debug("Skipping malformed email UID %s: %s", uid_str, exc)
                    continue

        return True, f"Trovati {len(results)} messaggi.", results
    except Exception as exc:
        return False, f"Errore durante la lettura della Posta in Arrivo (IMAP):\n{str(exc)}", []
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception as exc:
                logger.debug("Ignoring IMAP logout error during fetch_inbox_messages: %s", exc)


def append_to_sent_and_mark_answered(
    config: EmailConfig,
    *,
    imap_client: Optional[imaplib.IMAP4],
    verified_sent_folder: str,
    raw_bytes: bytes,
    reply_to_uid: Optional[str],
    reply_to_folder: str,
    create_client_fn: Optional[Callable[[EmailConfig], imaplib.IMAP4]] = None,
    sleep_fn: Optional[Callable[[float], None]] = None,
) -> Tuple[bool, str]:
    """Esegue l'operazione di accodamento a Posta Inviata e marcatura risposto (`append_to_sent_and_mark_answered`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
        imap_client (Optional[imaplib.IMAP4]): Parametro relativo a IMAP client (`imap_client`).
        verified_sent_folder (str): Parametro relativo a verificato Posta Inviata cartella (`verified_sent_folder`).
        raw_bytes (bytes): Parametro relativo a grezzo byte (`raw_bytes`).
        reply_to_uid (Optional[str]): Parametro relativo a risposta a UID messaggio IMAP (`reply_to_uid`).
        reply_to_folder (str): Parametro relativo a risposta a cartella (`reply_to_folder`).
        create_client_fn (Optional[Callable[[EmailConfig], imaplib.IMAP4]]): Funzione callable o callback per creazione client funzione (`create_client_fn`).
        sleep_fn (Optional[Callable[[float], None]]): Funzione callable o callback per pausa funzione (`sleep_fn`).

    Returns:
        Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    factory = create_client_fn or create_imap_client
    do_sleep = sleep_fn or time.sleep
    append_success = False
    last_append_error = ""

    for _attempt in range(1, 4):
        try:
            if imap_client is None:
                imap_client = factory(config)

            date_time_val = imaplib.Time2Internaldate(time.time())
            res = imap_client.append(verified_sent_folder, r"(\Seen)", date_time_val, raw_bytes)
            if res and res[0] == "OK":
                append_success = True
                break
            last_append_error = f"Risposta server: {res}"
        except Exception as exc:
            last_append_error = str(exc)
            if imap_client is not None:
                try:
                    imap_client.logout()
                except Exception as logout_exc:
                    logger.debug("Ignoring IMAP logout error on retry: %s", logout_exc)
            imap_client = None
            do_sleep(1.0)

    if append_success and reply_to_uid and imap_client is not None:
        try:
            safe_src = _quote_imap_folder(reply_to_folder or "INBOX")
            sel_st, _ = imap_client.select(safe_src, readonly=False)
            if sel_st == "OK":
                imap_client.uid("STORE", str(reply_to_uid), "+FLAGS", r"(\Answered)")
        except Exception as exc:
            logger.debug("Ignoring IMAP \\Answered flag update error (UID=%s): %s", reply_to_uid, exc)

    if imap_client:
        try:
            imap_client.logout()
        except Exception as exc:
            logger.debug("Ignoring final IMAP logout error: %s", exc)

    return append_success, last_append_error
