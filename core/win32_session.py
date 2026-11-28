"""Modulo `core/win32_session.py` dedicato a API nativa Win32 sessione (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

import ctypes
import os
import sys
from typing import Callable, Optional


def is_interactive_desktop_session() -> bool:
    """Verifica la condizione relativa a interattivo desktop sessione (`is_interactive_desktop_session`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if os.environ.get("PAOLOSOFT_FORCE_HEADLESS_SESSION", "").strip() == "1":
        return False
    if sys.platform != "win32":
        return True
    try:
        pid = os.getpid()
        session_id = ctypes.c_uint(0)
        ok = ctypes.windll.kernel32.ProcessIdToSessionId(pid, ctypes.byref(session_id))
        if ok and session_id.value == 0:
            return False
        h_winsta = ctypes.windll.user32.GetProcessWindowStation()
        if h_winsta:
            class _USEROBJECTFLAGS(ctypes.Structure):
                """Classe `_USEROBJECTFLAGS` che rappresenta e gestisce userobjectflags (del nucleo infrastrutturale di PaoloSoft).
                """
                _fields_ = [
                    ("fInherit", ctypes.c_int),
                    ("fReserved", ctypes.c_int),
                    ("dwFlags", ctypes.c_uint32),
                ]

            flags = _USEROBJECTFLAGS()
            needed = ctypes.c_uint32(0)
            if ctypes.windll.user32.GetUserObjectInformationW(
                h_winsta, 1, ctypes.byref(flags), ctypes.sizeof(flags), ctypes.byref(needed)
            ):
                return bool(flags.dwFlags & 0x0001)
        return True
    except Exception:
        return True


def _is_win32_input_desktop_unlocked() -> tuple[bool, str, str]:
    """Verifica la condizione relativa a API nativa Win32 input desktop sbloccato (`_is_win32_input_desktop_unlocked`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        tuple[bool, str, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if sys.platform != "win32":
        return True, "Default", "Sessione desktop attiva."

    try:
        wtsapi = getattr(getattr(ctypes, "windll", None), "wtsapi32", None)
        if wtsapi is not None:
            buf_ptr = ctypes.c_void_p()
            bytes_ret = ctypes.c_uint32(0)
            if wtsapi.WTSQuerySessionInformationW(0, -1, 8, ctypes.byref(buf_ptr), ctypes.byref(bytes_ret)):
                try:
                    if buf_ptr.value and bytes_ret.value >= 4:
                        conn_state = ctypes.cast(buf_ptr, ctypes.POINTER(ctypes.c_int)).contents.value
                        if conn_state not in (0, 1):
                            return (
                                False,
                                "Disconnected",
                                f"Sessione desktop Windows disconnessa o inattiva (stato WTS={conn_state}).",
                            )
                finally:
                    try:
                        wtsapi.WTSFreeMemory(buf_ptr)
                    except Exception:
                        pass
    except Exception:
        pass

    try:
        user32 = getattr(getattr(ctypes, "windll", None), "user32", None)
        if user32 is not None and hasattr(user32, "OpenInputDesktop"):
            h_desk = user32.OpenInputDesktop(0, False, 0x0100)
            if not h_desk:
                return (
                    False,
                    "Winlogon",
                    "Schermo Windows bloccato (Lock Screen / schermata di accesso attiva).",
                )
            try:
                name_buf = ctypes.create_unicode_buffer(256)
                needed = ctypes.c_uint32(0)
                if user32.GetUserObjectInformationW(h_desk, 2, name_buf, ctypes.sizeof(name_buf), ctypes.byref(needed)):
                    desk_name = str(name_buf.value or "").strip()
                    if desk_name and desk_name.lower() != "default":
                        return (
                            False,
                            desk_name,
                            f"Desktop Windows bloccato ('{desk_name}').",
                        )
                    return True, desk_name or "Default", "Sessione desktop attiva e sbloccata."
            finally:
                try:
                    user32.CloseDesktop(h_desk)
                except Exception:
                    pass
    except Exception:
        pass

    return True, "Default", "Sessione desktop attiva e sbloccata."


def get_desktop_session_state(
    interactive_fn: Optional[Callable[[], bool]] = None,
) -> dict[str, object]:
    """Recupera e restituisce desktop sessione stato (`get_desktop_session_state`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        interactive_fn (Optional[Callable[[], bool]]): Funzione callable o callback per interattivo funzione (`interactive_fn`).

    Returns:
        dict[str, object]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    check_interactive = interactive_fn or is_interactive_desktop_session
    if not check_interactive():
        return {
            "interactive_session": False,
            "desktop_unlocked": False,
            "desktop_name": "",
            "reason": "Sessione Windows non interattiva (Session 0 o finestra invisibile).",
        }
    if os.environ.get("PAOLOSOFT_FORCE_DESKTOP_LOCKED", "").strip() == "1":
        return {
            "interactive_session": True,
            "desktop_unlocked": False,
            "desktop_name": "Winlogon",
            "reason": "Schermo Windows bloccato (Lock Screen attivo).",
        }
    unlocked, desk_name, reason = _is_win32_input_desktop_unlocked()
    return {
        "interactive_session": True,
        "desktop_unlocked": bool(unlocked),
        "desktop_name": desk_name,
        "reason": reason,
    }
