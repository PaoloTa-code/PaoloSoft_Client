"""Modulo `services/whatsapp/desktop_transport.py` dedicato a desktop trasporto (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

import ctypes  # noqa: F401 - re-exported for Win32 test simulation monkeypatches
import logging
import os
import re
import subprocess  # noqa: F401 - re-exported for test monkeypatches
import sys
import threading
import time
import webbrowser
from typing import Optional

from core.paths import app_dir
from services.whatsapp.attachment_staging import (
    get_whatsapp_outbox_dir,  # noqa: F401
    ensure_whatsapp_staging_path as _ensure_whatsapp_staging_path_impl,
    stage_whatsapp_attachment_bytes as _stage_whatsapp_attachment_bytes_impl,
    truncate_caption_for_desktop_uri as _truncate_caption_for_desktop_uri,
    validate_whatsapp_attachment_bytes,
    validate_whatsapp_attachment_file,
)
from services.whatsapp.phone import build_whatsapp_desktop_url, build_whatsapp_web_url
from services.whatsapp.win32_clipboard import (
    allow_whatsapp_foreground_transfer,
    build_dropfiles_clipboard_bytes,
    copy_file_to_windows_clipboard,
    get_private_user32 as _get_private_user32,
)
from services.whatsapp.win32_input import (
    _INPUT,  # noqa: F401
    _INPUT_UNION,  # noqa: F401
    _KEYBDINPUT,  # noqa: F401
    _MOUSEINPUT,  # noqa: F401
    _HARDWAREINPUT,  # noqa: F401
    activate_whatsapp_via_powershell as _activate_whatsapp_via_powershell,
    activate_whatsapp_window_win32 as _activate_whatsapp_window_win32,
    classify_whatsapp_window_title as _classify_whatsapp_window_title,
    find_whatsapp_window_hwnd as _find_whatsapp_window_hwnd,
    get_desktop_unlock_state as _get_desktop_unlock_state,
    get_foreground_whatsapp_hwnd as _get_foreground_whatsapp_hwnd,
    get_vsc_scan_code as _get_vsc_scan_code,  # noqa: F401
    get_window_pid as _get_window_pid,  # noqa: F401
    get_window_title as _get_window_title,  # noqa: F401
    inspect_whatsapp_hwnd as _inspect_whatsapp_hwnd,  # noqa: F401
    invoke_whatsapp_preview_send_button_via_uia as _invoke_whatsapp_preview_send_button_via_uia,
    is_whatsapp_foreground as _is_whatsapp_foreground,
    make_keybd_input as _make_keybd_input,  # noqa: F401
    run_hidden_powershell as _run_hidden_powershell,
    send_win32_ctrl_v as _send_win32_ctrl_v,
    send_win32_enter as _send_win32_enter,
    send_win32_key_combo as _send_win32_key_combo,  # noqa: F401
)

logger = logging.getLogger(__name__)

_WIN32_DISPATCH_LOCK = threading.Lock()
_WIN32_INPUT_LOCK = threading.Lock()
_WHATSAPP_OUTBOX_TTL_SECONDS = 86400
_MAX_DESKTOP_URI_CHARS = 1950


def stage_whatsapp_attachment_bytes(
    raw_bytes: bytes,
    filename: str = "allegato.pdf",
    *,
    ttl_seconds: int = _WHATSAPP_OUTBOX_TTL_SECONDS,
) -> str:
    """Avvia, configura o prepara whatsapp allegato byte (`stage_whatsapp_attachment_bytes`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        raw_bytes (bytes): Parametro relativo a grezzo byte (`raw_bytes`).
        filename (str): Parametro relativo a nome file (`filename`).
        ttl_seconds (int): Parametro relativo a ttl secondi (`ttl_seconds`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return _stage_whatsapp_attachment_bytes_impl(
        raw_bytes,
        filename=filename,
        ttl_seconds=ttl_seconds,
        app_dir_fn=app_dir,
    )


def ensure_whatsapp_staging_path(
    file_path: str,
    *,
    filename: Optional[str] = None,
    ttl_seconds: int = _WHATSAPP_OUTBOX_TTL_SECONDS,
) -> str:
    """Verifica e valida whatsapp area di staging percorso (`ensure_whatsapp_staging_path`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        filename (Optional[str]): Parametro relativo a nome file (`filename`).
        ttl_seconds (int): Parametro relativo a ttl secondi (`ttl_seconds`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return _ensure_whatsapp_staging_path_impl(
        file_path,
        filename=filename,
        ttl_seconds=ttl_seconds,
        app_dir_fn=app_dir,
    )


def open_uri_with_fallback(
    desktop_url: str,
    web_url: str,
    prefer_desktop: bool = True,
    *,
    allow_web_fallback: bool = False,
) -> tuple[str, str]:
    """Avvia, configura o prepara URI con divieto predefinito di fallback WhatsApp Web (`open_uri_with_fallback`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        desktop_url (str): Indirizzo URL/URI per desktop URL (`desktop_url`).
        web_url (str): Indirizzo URL/URI per web URL (`web_url`).
        prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
        allow_web_fallback (bool): Se `False` (default obbligatorio per WhatsApp), impedisce l'apertura del browser Web.

    Returns:
        tuple[str, str]: Coppia `(metodo, url)` oppure `('blocked_web_disabled', '')` se il fallback Web è bloccato.
    """
    if prefer_desktop and hasattr(os, "startfile"):
        try:
            allow_whatsapp_foreground_transfer()
            os.startfile(desktop_url)
            return ("desktop", desktop_url)
        except OSError as exc:
            logger.debug("os.startfile failed (%s): %s", desktop_url[:32], exc)

    if not allow_web_fallback:
        logger.warning("Fallback su WhatsApp Web bloccato dalla policy server-side (allow_web_fallback=False).")
        return ("blocked_web_disabled", "")

    webbrowser.open(web_url)
    return ("web", web_url)


def _ensure_whatsapp_foreground(max_wait_seconds: float = 6.0) -> bool:
    """Verifica e valida whatsapp primo piano (`_ensure_whatsapp_foreground`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return False
    user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
    if not user32:
        return False

    start_time = time.time()
    last_win32_try = -1.0
    tried_powershell = False

    while True:
        if _is_whatsapp_foreground(user32):
            return True

        elapsed = time.time() - start_time
        remaining = max_wait_seconds - elapsed
        if remaining <= 0:
            break

        if last_win32_try < 0.0 or (elapsed - last_win32_try) >= 0.4:
            last_win32_try = elapsed
            if _activate_whatsapp_window_win32(user32):
                return True
            settle = min(0.15, max(0.0, max_wait_seconds - (time.time() - start_time)))
            if settle > 0:
                time.sleep(settle)
                if _is_whatsapp_foreground(user32):
                    return True

        elapsed = time.time() - start_time
        remaining = max_wait_seconds - elapsed
        if not tried_powershell and elapsed >= 0.8 and remaining >= 0.8:
            tried_powershell = True
            if _activate_whatsapp_via_powershell(remaining):
                settle = min(0.3, max(0.0, max_wait_seconds - (time.time() - start_time)))
                if settle > 0:
                    time.sleep(settle)
                if _is_whatsapp_foreground(user32):
                    return True

        remaining = max_wait_seconds - (time.time() - start_time)
        if remaining <= 0:
            break
        time.sleep(min(0.2, remaining))

    return bool(_is_whatsapp_foreground(user32))


def _reopen_whatsapp_chat_for_pdf(phone_digits: str, file_path: str = "") -> bool:
    """Esegue l'operazione di riapertura whatsapp chat per PDF (`_reopen_whatsapp_chat_for_pdf`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        file_path (str): Percorso locale del file sul filesystem.

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if file_path and not copy_file_to_windows_clipboard(file_path):
        logger.warning("WhatsApp PDF auto-send: aggiornamento Appunti CF_HDROP fallito; invio interrotto per sicurezza.")
        return False
    clean_digits = re.sub(r"\D", "", str(phone_digits or ""))
    if not clean_digits:
        return False
    desktop_url = build_whatsapp_desktop_url(clean_digits, "")
    if hasattr(os, "startfile"):
        try:
            allow_whatsapp_foreground_transfer()
            os.startfile(desktop_url)
            return True
        except OSError as exc:
            logger.debug("Second pass os.startfile(whatsapp://) failed: %s", exc)
    return False


def simulate_whatsapp_enter_keystroke(
    delay_seconds: float = 1.8,
    max_wait_seconds: float = 12.0,
) -> bool:
    """Avvia, configura o prepara whatsapp tasto Invio pressione tasto (`simulate_whatsapp_enter_keystroke`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        delay_seconds (float): Parametro relativo a ritardo secondi (`delay_seconds`).
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return False

    with _WIN32_INPUT_LOCK:
        if delay_seconds > 0:
            time.sleep(delay_seconds)

        user32 = _get_private_user32()
        if not user32:
            ps_script = (
                "$wshell = New-Object -ComObject WScript.Shell; "
                "if ($wshell.AppActivate('WhatsApp')) { Start-Sleep -Milliseconds 150; "
                "$wshell.SendKeys('{ENTER}'); Write-Host 'SENT' } else { Write-Host 'NOT_FOUND' }"
            )
            try:
                res = _run_hidden_powershell(ps_script, timeout=max(1.0, max_wait_seconds))
                return res is not None and "SENT" in (res.stdout or "")
            except Exception as exc:
                logger.debug("WhatsApp PowerShell fallback exception: %s", exc)
                return False

        if not _ensure_whatsapp_foreground(max_wait_seconds=max_wait_seconds):
            logger.warning(
                "WhatsApp auto-send: Timeout reached without detecting focused WhatsApp window; skipping simulated {ENTER} for safety."
            )
            return False

        fg_title = _is_whatsapp_foreground(user32)
        if not fg_title:
            return False

        if _invoke_whatsapp_preview_send_button_via_uia(user32):
            logger.info("WhatsApp auto-send: message dispatched via Win32 UIA Invoke on active window '%s'.", fg_title)
            return True

        if not _is_whatsapp_foreground(user32):
            return False
        _send_win32_enter(user32)
        logger.info("WhatsApp auto-send: {ENTER} successfully dispatched via Win32 to active window '%s'.", fg_title)
        return True


def simulate_whatsapp_pdf_paste_and_send(
    send_intro_text: bool = False,
    delay_before_action: float = 2.2,
    delay_after_intro: float = 1.0,
    delay_after_paste: float = 2.5,
    max_wait_seconds: float = 15.0,
    *,
    phone_digits: str = "",
    file_path: str = "",
    delay_before_paste: float = 1.4,
    delay_after_send: Optional[float] = None,
) -> bool:
    """Avvia, configura o prepara whatsapp PDF incolla dagli Appunti e invio (`simulate_whatsapp_pdf_paste_and_send`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        send_intro_text (bool): Stringa o testo per invio testo introduttivo testo (`send_intro_text`).
        delay_before_action (float): Parametro relativo a ritardo prima di action (`delay_before_action`).
        delay_after_intro (float): Parametro relativo a ritardo after testo introduttivo (`delay_after_intro`).
        delay_after_paste (float): Parametro relativo a ritardo after incolla dagli Appunti (`delay_after_paste`).
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        file_path (str): Percorso locale del file sul filesystem.
        delay_before_paste (float): Parametro relativo a ritardo prima di incolla dagli Appunti (`delay_before_paste`).
        delay_after_send (Optional[float]): Parametro relativo a ritardo after invio (`delay_after_send`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return False

    with _WIN32_INPUT_LOCK:
        if delay_before_action > 0:
            time.sleep(delay_before_action)

        user32 = _get_private_user32()
        if not user32:
            return False

        if not _ensure_whatsapp_foreground(max_wait_seconds=max_wait_seconds):
            logger.warning("WhatsApp PDF auto-send: finestra WhatsApp non rilevata; salto sequenza.")
            return False

        if send_intro_text:
            if not _is_whatsapp_foreground(user32):
                return False
            _send_win32_enter(user32)
            if delay_after_intro > 0:
                time.sleep(delay_after_intro)
            if phone_digits:
                if not _reopen_whatsapp_chat_for_pdf(phone_digits, file_path):
                    logger.warning("WhatsApp PDF auto-send: riapertura chat o copia Appunti fallita; annullo Ctrl+V.")
                    return False
                if delay_before_paste > 0:
                    time.sleep(delay_before_paste)
                if not _ensure_whatsapp_foreground(max_wait_seconds=max_wait_seconds):
                    logger.warning("WhatsApp PDF auto-send: finestra WhatsApp persa prima del Ctrl+V.")
                    return False
            elif file_path and not copy_file_to_windows_clipboard(file_path):
                logger.warning("WhatsApp PDF auto-send: copia Appunti fallita; annullo Ctrl+V per sicurezza.")
                return False
        elif file_path and not copy_file_to_windows_clipboard(file_path):
            logger.warning("WhatsApp PDF auto-send: copia Appunti fallita; annullo Ctrl+V per sicurezza.")
            return False

        if not _is_whatsapp_foreground(user32):
            return False
        _send_win32_ctrl_v(user32)

        if delay_after_paste > 0:
            time.sleep(delay_after_paste)

        if not _is_whatsapp_foreground(user32):
            return False

        eff_after_send = (2.0 if delay_after_paste > 0 else 0.0) if delay_after_send is None else float(delay_after_send)

        if _invoke_whatsapp_preview_send_button_via_uia(user32):
            logger.info("WhatsApp PDF auto-send: anteprima PDF inviata tramite Win32 UIA Invoke.")
            if eff_after_send > 0:
                time.sleep(eff_after_send)
            return True

        if not _is_whatsapp_foreground(user32):
            logger.warning("WhatsApp PDF auto-send: finestra WhatsApp non più in primo piano prima di {ENTER}; invio interrotto.")
            return False
        _send_win32_enter(user32)
        logger.info("WhatsApp PDF auto-send: sequenza Win32 SendInput Ctrl+V + Invio completata su finestra attiva.")
        if eff_after_send > 0:
            time.sleep(eff_after_send)
        return True


def _bring_whatsapp_to_front_worker(delay_seconds: float = 0.6, max_wait_seconds: float = 4.5) -> bool:
    """Esegue l'operazione di porta in primo piano whatsapp a primo piano thread worker (`_bring_whatsapp_to_front_worker`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        delay_seconds (float): Parametro relativo a ritardo secondi (`delay_seconds`).
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return False
    if delay_seconds > 0:
        time.sleep(delay_seconds)
    return _ensure_whatsapp_foreground(max_wait_seconds=max_wait_seconds)


def schedule_whatsapp_bring_to_front(
    delay_seconds: float = 0.6,
    max_wait_seconds: float = 4.5,
) -> Optional[threading.Thread]:
    """Avvia, configura o prepara whatsapp porta in primo piano a primo piano (`schedule_whatsapp_bring_to_front`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        delay_seconds (float): Parametro relativo a ritardo secondi (`delay_seconds`).
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).

    Returns:
        Optional[threading.Thread]: Istanza di `Optional[threading.Thread]` risultante dall'esecuzione.
    """
    if sys.platform != "win32":
        return None
    worker = threading.Thread(
        target=_bring_whatsapp_to_front_worker,
        args=(delay_seconds, max_wait_seconds),
        daemon=True,
        name="WhatsAppForegroundWorker",
    )
    worker.start()
    return worker


def _is_whatsapp_desktop_window_present() -> bool:
    """Verifica la condizione relativa a whatsapp desktop finestra presente (`_is_whatsapp_desktop_window_present`) (del servizio di messaggistica WhatsApp/Telegram).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return True
    user32 = _get_private_user32()
    return bool(user32 and _find_whatsapp_window_hwnd(user32))


def schedule_whatsapp_auto_send(
    delay_seconds: float = 1.8,
    max_wait_seconds: float = 12.0,
    *,
    outcome_box: Optional[list[Optional[bool]]] = None,
) -> Optional[threading.Thread]:
    """Avvia, configura o prepara whatsapp automatico invio (`schedule_whatsapp_auto_send`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        delay_seconds (float): Parametro relativo a ritardo secondi (`delay_seconds`).
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).
        outcome_box (Optional[list[Optional[bool]]]): Parametro relativo a esito Breakfast Box (`outcome_box`).

    Returns:
        Optional[threading.Thread]: Istanza di `Optional[threading.Thread]` risultante dall'esecuzione.
    """
    if sys.platform != "win32":
        if outcome_box:
            outcome_box[0] = False
        return None

    def _run_with_outcome() -> None:
        """Esegue la procedura di con esito (`_run_with_outcome`) (del servizio di messaggistica WhatsApp/Telegram).
        """
        ok = False
        try:
            ok = bool(simulate_whatsapp_enter_keystroke(delay_seconds, max_wait_seconds))
        finally:
            if outcome_box:
                outcome_box[0] = ok

    worker = threading.Thread(
        target=_run_with_outcome if outcome_box is not None else simulate_whatsapp_enter_keystroke,
        args=() if outcome_box is not None else (delay_seconds, max_wait_seconds),
        daemon=True,
        name="WhatsAppAutoSendWorker",
    )
    worker.start()
    return worker


def schedule_whatsapp_file_auto_send(
    send_intro_text: bool = False,
    delay_before_action: float = 2.2,
    delay_after_intro: float = 1.0,
    delay_after_paste: float = 2.5,
    max_wait_seconds: float = 15.0,
    *,
    phone_digits: str = "",
    file_path: str = "",
    delay_before_paste: float = 1.4,
    delay_after_send: Optional[float] = None,
    outcome_box: Optional[list[Optional[bool]]] = None,
) -> Optional[threading.Thread]:
    """Avvia, configura o prepara whatsapp file automatico invio (`schedule_whatsapp_file_auto_send`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        send_intro_text (bool): Stringa o testo per invio testo introduttivo testo (`send_intro_text`).
        delay_before_action (float): Parametro relativo a ritardo prima di action (`delay_before_action`).
        delay_after_intro (float): Parametro relativo a ritardo after testo introduttivo (`delay_after_intro`).
        delay_after_paste (float): Parametro relativo a ritardo after incolla dagli Appunti (`delay_after_paste`).
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        file_path (str): Percorso locale del file sul filesystem.
        delay_before_paste (float): Parametro relativo a ritardo prima di incolla dagli Appunti (`delay_before_paste`).
        delay_after_send (Optional[float]): Parametro relativo a ritardo after invio (`delay_after_send`).
        outcome_box (Optional[list[Optional[bool]]]): Parametro relativo a esito Breakfast Box (`outcome_box`).

    Returns:
        Optional[threading.Thread]: Istanza di `Optional[threading.Thread]` risultante dall'esecuzione.
    """
    if sys.platform != "win32":
        if outcome_box:
            outcome_box[0] = False
        return None

    def _run_file_with_outcome() -> None:
        """Esegue la procedura di file con esito (`_run_file_with_outcome`) (del servizio di messaggistica WhatsApp/Telegram).
        """
        ok = False
        try:
            ok = bool(
                simulate_whatsapp_pdf_paste_and_send(
                    send_intro_text,
                    delay_before_action,
                    delay_after_intro,
                    delay_after_paste,
                    max_wait_seconds,
                    phone_digits=phone_digits,
                    file_path=file_path,
                    delay_before_paste=delay_before_paste,
                    delay_after_send=delay_after_send,
                )
            )
        finally:
            if outcome_box:
                outcome_box[0] = ok

    if outcome_box is not None:
        worker = threading.Thread(
            target=_run_file_with_outcome,
            daemon=True,
            name="WhatsAppFileAutoSendWorker",
        )
    else:
        worker = threading.Thread(
            target=simulate_whatsapp_pdf_paste_and_send,
            args=(
                send_intro_text,
                delay_before_action,
                delay_after_intro,
                delay_after_paste,
                max_wait_seconds,
            ),
            kwargs={
                "phone_digits": phone_digits,
                "file_path": file_path,
                "delay_before_paste": delay_before_paste,
                "delay_after_send": delay_after_send,
            },
            daemon=True,
            name="WhatsAppFileAutoSendWorker",
        )
    worker.start()
    return worker


def dispatch_whatsapp_message_verified(
    phone_digits: str,
    message_text: str,
    prefer_desktop: bool = True,
    auto_send: bool = True,
    *,
    wait_for_completion: bool = True,
    allow_web_fallback: bool = False,
) -> tuple[bool, str, str, str]:
    """Invia o notifica whatsapp messaggio verificato (`dispatch_whatsapp_message_verified`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
        prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
        auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
        wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.
        allow_web_fallback (bool): Se `False` (default server-side), vieta qualsiasi fallback su WhatsApp Web.

    Returns:
        tuple[bool, str, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    clean_digits = re.sub(r"\D", "", str(phone_digits))
    desktop_url = build_whatsapp_desktop_url(clean_digits, message_text)
    web_url = build_whatsapp_web_url(clean_digits, message_text)

    if prefer_desktop and auto_send and wait_for_completion:
        desk = _get_desktop_unlock_state()
        if not desk.get("desktop_unlocked", True):
            reason = str(desk.get("reason") or "Schermo Windows bloccato.")
            return False, "desktop", desktop_url, f"DESKTOP_LOCKED: {reason}"

    with _WIN32_DISPATCH_LOCK:
        open_kw: dict[str, Any] = {"prefer_desktop": prefer_desktop}
        if allow_web_fallback:
            open_kw["allow_web_fallback"] = True
        method, url = open_uri_with_fallback(desktop_url, web_url, **open_kw)

        if method != "desktop":
            if method == "blocked_web_disabled" or not allow_web_fallback:
                return (
                    False,
                    method,
                    desktop_url,
                    "WhatsApp Web disabilitato dalla policy server-side: aprire WhatsApp Desktop sul Server o configurare Meta Cloud API.",
                )
            if wait_for_completion and prefer_desktop and auto_send and sys.platform == "win32":
                return (
                    False,
                    method,
                    url,
                    "Protocollo whatsapp:// non disponibile; impossibile completare l'invio automatico.",
                )
            return True, method, url, ""

        if auto_send:
            outcome: list[Optional[bool]] = [None]
            if wait_for_completion:
                kwargs: dict[str, object] = {"outcome_box": outcome}
                if not _is_whatsapp_desktop_window_present():
                    kwargs["delay_seconds"] = 3.0
                worker = schedule_whatsapp_auto_send(**kwargs)
                if worker is not None:
                    worker.join(timeout=25.0)
                if sys.platform == "win32" and (worker is None or worker.is_alive() or outcome[0] is not True):
                    return (
                        False,
                        method,
                        url,
                        "Invio automatico WhatsApp Desktop non confermato (finestra non attiva o timeout).",
                    )
            else:
                schedule_whatsapp_auto_send()
        else:
            schedule_whatsapp_bring_to_front()

    return True, method, url, ""


def dispatch_whatsapp_message(
    phone_digits: str,
    message_text: str,
    prefer_desktop: bool = True,
    auto_send: bool = True,
    *,
    wait_for_completion: bool = False,
    allow_web_fallback: bool = False,
) -> tuple[str, str]:
    """Invia o notifica whatsapp messaggio (`dispatch_whatsapp_message`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
        prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
        auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
        wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.
        allow_web_fallback (bool): Se `False` (default server-side), impedisce l'apertura di WhatsApp Web.

    Returns:
        tuple[str, str]: Collezione degli elementi estratti o elaborati.
    """
    if wait_for_completion and prefer_desktop and auto_send:
        sent_ok, method, url, err_msg = dispatch_whatsapp_message_verified(
            phone_digits,
            message_text,
            prefer_desktop=prefer_desktop,
            auto_send=auto_send,
            wait_for_completion=True,
            allow_web_fallback=allow_web_fallback,
        )
        if not sent_ok:
            logger.warning("Verified WhatsApp text dispatch failed: %s", err_msg)
        return method, url

    clean_digits = re.sub(r"\D", "", str(phone_digits))
    desktop_url = build_whatsapp_desktop_url(clean_digits, message_text)
    web_url = build_whatsapp_web_url(clean_digits, message_text)
    open_kw: dict[str, Any] = {"prefer_desktop": prefer_desktop}
    if allow_web_fallback:
        open_kw["allow_web_fallback"] = True
    method, url = open_uri_with_fallback(desktop_url, web_url, **open_kw)

    if method == "desktop":
        if auto_send:
            worker = schedule_whatsapp_auto_send()
            if wait_for_completion and worker is not None:
                worker.join(timeout=25.0)
        else:
            schedule_whatsapp_bring_to_front()

    return method, url


def dispatch_whatsapp_file(
    phone_digits: str,
    file_path: str,
    caption_text: str = "",
    *,
    prefer_desktop: bool = True,
    auto_send: bool = True,
    wait_for_completion: bool = False,
    allow_web_fallback: bool = False,
) -> tuple[bool, str, str, str]:
    """Invia o notifica whatsapp file (`dispatch_whatsapp_file`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        file_path (str): Percorso locale del file sul filesystem.
        caption_text (str): Didascalia testuale da associare al file allegato.
        prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
        auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
        wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.
        allow_web_fallback (bool): Se `False` (default server-side), impedisce l'apertura del browser Web.

    Returns:
        tuple[bool, str, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    file_err = validate_whatsapp_attachment_file(file_path)
    if file_err:
        return False, "", "", file_err
    abs_path = os.path.abspath(str(file_path or "").strip())

    clean_digits = re.sub(r"\D", "", str(phone_digits))
    safe_desktop_caption = _truncate_caption_for_desktop_uri(clean_digits, caption_text)
    desktop_url = build_whatsapp_desktop_url(clean_digits, safe_desktop_caption)
    web_url = build_whatsapp_web_url(clean_digits, caption_text)

    if prefer_desktop and auto_send and wait_for_completion:
        desk = _get_desktop_unlock_state()
        if not desk.get("desktop_unlocked", True):
            reason = str(desk.get("reason") or "Schermo Windows bloccato.")
            return False, "desktop", desktop_url, f"DESKTOP_LOCKED: {reason}"

    with _WIN32_DISPATCH_LOCK:
        clipboard_ok = copy_file_to_windows_clipboard(abs_path)
        open_kw: dict[str, Any] = {"prefer_desktop": prefer_desktop}
        if allow_web_fallback:
            open_kw["allow_web_fallback"] = True
        method, url = open_uri_with_fallback(desktop_url, web_url, **open_kw)

        if method == "desktop":
            if auto_send and clipboard_ok:
                if wait_for_completion:
                    outcome: list[Optional[bool]] = [None]
                    extra_kwargs: dict[str, object] = {"outcome_box": outcome}
                    if not _is_whatsapp_desktop_window_present():
                        extra_kwargs["delay_before_action"] = 3.5
                    worker = schedule_whatsapp_file_auto_send(
                        send_intro_text=bool((safe_desktop_caption or "").strip()),
                        phone_digits=clean_digits,
                        file_path=abs_path,
                        **extra_kwargs,
                    )
                    if worker is not None:
                        worker.join(timeout=35.0)
                    if sys.platform == "win32" and (worker is None or worker.is_alive() or outcome[0] is not True):
                        return (
                            False,
                            method,
                            url,
                            "Invio automatico WhatsApp Desktop non confermato (finestra non attiva o timeout).",
                        )
                else:
                    schedule_whatsapp_file_auto_send(
                        send_intro_text=bool((safe_desktop_caption or "").strip()),
                        phone_digits=clean_digits,
                        file_path=abs_path,
                    )
            else:
                schedule_whatsapp_bring_to_front()
        elif method == "blocked_web_disabled" or not allow_web_fallback:
            return (
                False,
                method,
                desktop_url,
                "WhatsApp Web disabilitato dalla policy server-side: aprire WhatsApp Desktop sul Server o configurare Meta Cloud API.",
            )
        elif wait_for_completion and prefer_desktop and auto_send and sys.platform == "win32":
            return (
                False,
                method,
                url,
                "Protocollo whatsapp:// non disponibile; impossibile completare l'invio automatico.",
            )

    err_msg = ""
    if not clipboard_ok:
        err_msg = (
            "Chat WhatsApp aperta, ma la copia automatica del PDF negli Appunti Windows non è riuscita: "
            "trascina il file manualmente."
        )
    return clipboard_ok, method, url, err_msg


class DesktopWhatsAppTransport:
    """Adattatore e client di integrazione `DesktopWhatsAppTransport` per WhatsApp Desktop senza fallback Web (del servizio di messaggistica WhatsApp/Telegram).
    """

    def __init__(self, *, allow_web_fallback: bool = False) -> None:
        """Inizializza il trasporto locale WhatsApp Desktop (`__init__`) di `DesktopWhatsAppTransport`.

        Args:
            allow_web_fallback (bool): Policy fallback Web (default `False` inderogabile sul Server).
        """
        self.allow_web_fallback = bool(allow_web_fallback)

    def send_text(
        self,
        phone_digits: str,
        message_text: str,
        *,
        prefer_desktop: bool = True,
        auto_send: bool = True,
        wait_for_completion: bool = False,
    ) -> tuple[bool, str, str, str]:
        """Invia o notifica testo (`send_text`) di `DesktopWhatsAppTransport`.

        Args:
            phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            tuple[bool, str, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        if prefer_desktop and auto_send and wait_for_completion:
            return dispatch_whatsapp_message_verified(
                phone_digits,
                message_text,
                prefer_desktop=prefer_desktop,
                auto_send=auto_send,
                wait_for_completion=True,
                allow_web_fallback=self.allow_web_fallback,
            )
        method, url = dispatch_whatsapp_message(
            phone_digits,
            message_text,
            prefer_desktop=prefer_desktop,
            auto_send=auto_send,
            wait_for_completion=wait_for_completion,
            allow_web_fallback=self.allow_web_fallback,
        )
        if method == "blocked_web_disabled":
            return (
                False,
                method,
                url,
                "WhatsApp Web disabilitato dalla policy server-side: aprire WhatsApp Desktop sul Server o configurare Meta Cloud API.",
            )
        return True, method, url, ""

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
        """Invia o notifica file (`send_file`) di `DesktopWhatsAppTransport`.

        Args:
            phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
            file_path (str): Percorso locale del file sul filesystem.
            caption_text (str): Didascalia testuale da associare al file allegato.
            prefer_desktop (bool): Se `True`, privilegia l'apertura dell'app nativa WhatsApp Desktop rispetto a WhatsApp Web.
            auto_send (bool): Se `True`, simula automaticamente l'invio del messaggio nella finestra di WhatsApp Desktop.
            wait_for_completion (bool): Se `True`, attende il completamento effettivo del thread di invio automatico verificando l'esito.

        Returns:
            tuple[bool, str, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return dispatch_whatsapp_file(
            phone_digits,
            file_path,
            caption_text=caption_text,
            prefer_desktop=prefer_desktop,
            auto_send=auto_send,
            wait_for_completion=wait_for_completion,
            allow_web_fallback=self.allow_web_fallback,
        )
