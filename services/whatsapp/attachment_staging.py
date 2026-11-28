"""Modulo `services/whatsapp/attachment_staging.py` dedicato a allegato area di staging (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations
from core.exceptions import WhatsAppAttachmentValidationError

from datetime import datetime
import logging
import os
import shutil
import tempfile
import time
from typing import Callable, Optional
import uuid

from core.paths import app_dir, sanitize_filename_component
from services.whatsapp.phone import build_whatsapp_desktop_url

logger = logging.getLogger(__name__)

_WHATSAPP_OUTBOX_TTL_SECONDS = 86400
_MAX_DESKTOP_URI_CHARS = 1950


def validate_whatsapp_attachment_bytes(raw_bytes: bytes, filename: str = "") -> Optional[str]:
    """Verifica e valida whatsapp allegato byte (`validate_whatsapp_attachment_bytes`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        raw_bytes (bytes): Parametro relativo a grezzo byte (`raw_bytes`).
        filename (str): Parametro relativo a nome file (`filename`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not raw_bytes:
        return "Il file allegato è vuoto (0 byte)."
    if str(filename or "").strip().lower().endswith(".pdf"):
        if not raw_bytes.lstrip().startswith(b"%PDF-"):
            return "Il file PDF generato non ha un'intestazione PDF valida (%PDF-)."
    return None


def validate_whatsapp_attachment_file(file_path: str) -> Optional[str]:
    """Verifica e valida whatsapp allegato file (`validate_whatsapp_attachment_file`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        file_path (str): Percorso locale del file sul filesystem.

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean = str(file_path or "").strip()
    if not clean:
        return "File allegato non trovato: percorso vuoto."
    abs_path = os.path.abspath(clean)
    if not os.path.isfile(abs_path):
        return f"File allegato non trovato: {file_path}"
    try:
        size = os.path.getsize(abs_path)
    except OSError as exc:
        return f"Impossibile leggere il file allegato '{abs_path}': {exc}"
    if size <= 0:
        return f"File allegato vuoto (0 byte): {os.path.basename(abs_path)}"
    if abs_path.lower().endswith(".pdf"):
        try:
            with open(abs_path, "rb") as fh:
                head = fh.read(32)
        except OSError as exc:
            return f"Impossibile aprire il file PDF '{abs_path}': {exc}"
        if not head.lstrip().startswith(b"%PDF-"):
            return f"Il file PDF '{os.path.basename(abs_path)}' non ha un formato PDF valido."
    return None


def _is_path_inside_system_temp(path_str: str) -> bool:
    """Verifica la condizione relativa a percorso inside sistema temporaneo (`_is_path_inside_system_temp`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        path_str (str): Stringa o testo per percorso stringa (`path_str`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    try:
        abs_p = os.path.normcase(os.path.abspath(path_str))
        tmp_p = os.path.normcase(os.path.abspath(tempfile.gettempdir()))
        return os.path.commonpath([abs_p, tmp_p]) == tmp_p
    except (ValueError, OSError):
        return False


def get_whatsapp_outbox_dir(app_dir_fn: Optional[Callable[[], str]] = None) -> str:
    """Recupera e restituisce whatsapp coda di invio outbox directory (`get_whatsapp_outbox_dir`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        app_dir_fn (Optional[Callable[[], str]]): Funzione callable o callback per applicazione directory funzione (`app_dir_fn`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    outbox = os.path.join((app_dir_fn or app_dir)(), "temp", "whatsapp_outbox")
    os.makedirs(outbox, exist_ok=True)
    return outbox


def prune_expired_whatsapp_outbox(
    outbox_dir: str,
    ttl_seconds: int = _WHATSAPP_OUTBOX_TTL_SECONDS,
) -> None:
    """Rimuove o azzera scadute whatsapp coda di invio outbox (`prune_expired_whatsapp_outbox`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        outbox_dir (str): Percorso della directory per coda di invio outbox directory (`outbox_dir`).
        ttl_seconds (int): Parametro relativo a ttl secondi (`ttl_seconds`).
    """
    cutoff = time.time() - max(60, int(ttl_seconds))
    try:
        for entry in os.scandir(outbox_dir):
            try:
                st = entry.stat()
                if st.st_mtime < cutoff:
                    if entry.is_dir(follow_symlinks=False):
                        shutil.rmtree(entry.path, ignore_errors=True)
                    else:
                        os.remove(entry.path)
            except OSError as exc:
                logger.debug("Ignoring outbox cleanup notice for %s: %s", entry.path, exc)
                continue
    except OSError as exc:
        logger.debug("Ignoring outbox directory scan notice (%s): %s", outbox_dir, exc)


def stage_whatsapp_attachment_bytes(
    raw_bytes: bytes,
    filename: str = "allegato.pdf",
    *,
    ttl_seconds: int = _WHATSAPP_OUTBOX_TTL_SECONDS,
    app_dir_fn: Optional[Callable[[], str]] = None,
) -> str:
    """Avvia, configura o prepara whatsapp allegato byte (`stage_whatsapp_attachment_bytes`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        raw_bytes (bytes): Parametro relativo a grezzo byte (`raw_bytes`).
        filename (str): Parametro relativo a nome file (`filename`).
        ttl_seconds (int): Parametro relativo a ttl secondi (`ttl_seconds`).
        app_dir_fn (Optional[Callable[[], str]]): Funzione callable o callback per applicazione directory funzione (`app_dir_fn`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.

    Raises:
        WhatsAppAttachmentValidationError: Se si verifica una condizione di errore gestita da `WhatsAppAttachmentValidationError`.
    """
    err = validate_whatsapp_attachment_bytes(raw_bytes, filename)
    if err:
        raise WhatsAppAttachmentValidationError(err)

    safe_name = sanitize_filename_component(filename or "allegato.pdf", fallback="allegato.pdf")
    outbox_dir = get_whatsapp_outbox_dir(app_dir_fn=app_dir_fn)
    prune_expired_whatsapp_outbox(outbox_dir, ttl_seconds=ttl_seconds)

    run_dir = os.path.join(
        outbox_dir,
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}",
    )
    os.makedirs(run_dir, exist_ok=True)
    target_path = os.path.abspath(os.path.join(run_dir, safe_name))
    part_path = f"{target_path}.part"
    with open(part_path, "wb") as fh:
        fh.write(raw_bytes)
        fh.flush()
        try:
            os.fsync(fh.fileno())
        except OSError as exc:
            logger.debug("Ignoring fsync notice on staged attachment %s: %s", part_path, exc)
    os.replace(part_path, target_path)
    return target_path


def ensure_whatsapp_staging_path(
    file_path: str,
    *,
    filename: Optional[str] = None,
    ttl_seconds: int = _WHATSAPP_OUTBOX_TTL_SECONDS,
    app_dir_fn: Optional[Callable[[], str]] = None,
) -> str:
    """Verifica e valida whatsapp area di staging percorso (`ensure_whatsapp_staging_path`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        filename (Optional[str]): Parametro relativo a nome file (`filename`).
        ttl_seconds (int): Parametro relativo a ttl secondi (`ttl_seconds`).
        app_dir_fn (Optional[Callable[[], str]]): Funzione callable o callback per applicazione directory funzione (`app_dir_fn`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.

    Raises:
        WhatsAppAttachmentValidationError: Se si verifica una condizione di errore gestita da `WhatsAppAttachmentValidationError`.
    """
    err = validate_whatsapp_attachment_file(file_path)
    if err:
        raise WhatsAppAttachmentValidationError(err)
    abs_path = os.path.abspath(str(file_path).strip())
    if _is_path_inside_system_temp(abs_path):
        with open(abs_path, "rb") as fh:
            raw = fh.read()
        target_name = filename or os.path.basename(abs_path) or "allegato.pdf"
        return stage_whatsapp_attachment_bytes(
            raw,
            filename=target_name,
            ttl_seconds=ttl_seconds,
            app_dir_fn=app_dir_fn,
        )
    return abs_path


def truncate_caption_for_desktop_uri(
    phone_digits: str,
    caption_text: str,
    *,
    max_uri_len: int = _MAX_DESKTOP_URI_CHARS,
) -> str:
    """Limita la lunghezza URI `whatsapp://` SOLO per le didascalie introduttive di `dispatch_whatsapp_file`.

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        caption_text (str): Didascalia testuale da associare al file allegato.
        max_uri_len (int): Parametro relativo a massimo URI len (`max_uri_len`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean_caption = str(caption_text or "")
    if not clean_caption:
        return ""
    if len(build_whatsapp_desktop_url(phone_digits, clean_caption)) <= max_uri_len:
        return clean_caption

    suffix = "\n... (dettaglio completo nel PDF allegato)"
    low, high = 0, len(clean_caption)
    best = ""
    while low <= high:
        mid = (low + high) // 2
        cand = clean_caption[:mid].rstrip() + suffix
        if len(build_whatsapp_desktop_url(phone_digits, cand)) <= max_uri_len:
            best = cand
            low = mid + 1
        else:
            high = mid - 1
    return best or suffix.strip()
