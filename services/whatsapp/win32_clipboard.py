"""Modulo `services/whatsapp/win32_clipboard.py` dedicato a API nativa Win32 Appunti di sistema (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import struct
import sys
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

_WIN32_DLL_LOCK = threading.Lock()
_PRIVATE_KERNEL32: Optional[object] = None
_PRIVATE_USER32: Optional[object] = None

_CF_HDROP = 15
_GMEM_MOVEABLE = 0x0002
_GMEM_ZEROINIT = 0x0040
_ASFW_ANY = 0xFFFFFFFF


def get_private_win32_dlls() -> tuple[Optional[object], Optional[object]]:
    """Recupera e restituisce privato API nativa Win32 librerie DLL (`get_private_win32_dlls`) (del servizio di messaggistica WhatsApp/Telegram).

    Returns:
        tuple[Optional[object], Optional[object]]: Collezione degli elementi estratti o elaborati.
    """
    global _PRIVATE_KERNEL32, _PRIVATE_USER32
    if sys.platform != "win32" or getattr(ctypes, "windll", None) is None:
        return None, None
    if _PRIVATE_KERNEL32 is not None and _PRIVATE_USER32 is not None:
        return _PRIVATE_KERNEL32, _PRIVATE_USER32
    with _WIN32_DLL_LOCK:
        if _PRIVATE_KERNEL32 is None:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
            k32.GlobalAlloc.restype = wintypes.HGLOBAL
            k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
            k32.GlobalLock.restype = ctypes.c_void_p
            k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
            k32.GlobalUnlock.restype = wintypes.BOOL
            k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
            k32.GlobalFree.restype = wintypes.HGLOBAL
            _PRIVATE_KERNEL32 = k32
        if _PRIVATE_USER32 is None:
            u32 = ctypes.WinDLL("user32", use_last_error=True)
            u32.OpenClipboard.argtypes = [wintypes.HWND]
            u32.OpenClipboard.restype = wintypes.BOOL
            u32.EmptyClipboard.argtypes = []
            u32.EmptyClipboard.restype = wintypes.BOOL
            u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
            u32.SetClipboardData.restype = wintypes.HANDLE
            u32.CloseClipboard.argtypes = []
            u32.CloseClipboard.restype = wintypes.BOOL
            if hasattr(u32, "AllowSetForegroundWindow"):
                u32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
                u32.AllowSetForegroundWindow.restype = wintypes.BOOL
            _PRIVATE_USER32 = u32
        return _PRIVATE_KERNEL32, _PRIVATE_USER32


def get_private_user32() -> Optional[object]:
    """Recupera e restituisce privato user32 (`get_private_user32`) (del servizio di messaggistica WhatsApp/Telegram).

    Returns:
        Optional[object]: Istanza di `Optional[object]` risultante dall'esecuzione.
    """
    _, u32 = get_private_win32_dlls()
    return u32


def set_win32_sig(fn: object, argtypes: list, restype: object) -> None:
    """Imposta e aggiorna API nativa Win32 firma (`set_win32_sig`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        fn (object): Parametro relativo a funzione (`fn`).
        argtypes (list): Parametro relativo a argtypes (`argtypes`).
        restype (object): Parametro relativo a restype (`restype`).
    """
    if fn is not None and hasattr(fn, "argtypes") and hasattr(fn, "restype"):
        try:
            fn.argtypes = argtypes
            fn.restype = restype
        except Exception as exc:
            logger.debug("Could not assign Win32 ctypes signature: %s", exc)


def build_dropfiles_clipboard_bytes(file_paths: list[str]) -> bytes:
    """Costruisce e restituisce struttura DROPFILES Appunti di sistema byte (`build_dropfiles_clipboard_bytes`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        file_paths (list[str]): Parametro relativo a file percorsi (`file_paths`).

    Returns:
        bytes: Istanza di `bytes` risultante dall'esecuzione.
    """
    normalized = [os.path.abspath(p) for p in file_paths if str(p or "").strip()]
    if not normalized:
        return b""
    header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    encoded_paths = b"".join(p.encode("utf-16-le") + b"\x00\x00" for p in normalized)
    return header + encoded_paths + b"\x00\x00"


def copy_file_to_windows_clipboard(file_path: str) -> bool:
    """Esegue l'operazione di copia file a Windows Appunti di sistema (`copy_file_to_windows_clipboard`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        file_path (str): Percorso locale del file sul filesystem.

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return False
    abs_path = os.path.abspath(str(file_path or "").strip())
    if not abs_path or not os.path.isfile(abs_path):
        return False

    payload = build_dropfiles_clipboard_bytes([abs_path])
    if not payload:
        return False

    try:
        kernel32, user32 = get_private_win32_dlls()
        if kernel32 is None or user32 is None:
            return False

        h_mem = kernel32.GlobalAlloc(_GMEM_MOVEABLE | _GMEM_ZEROINIT, len(payload))
        if not h_mem:
            return False

        ptr = kernel32.GlobalLock(h_mem)
        if not ptr:
            kernel32.GlobalFree(h_mem)
            return False
        try:
            ctypes.memmove(ptr, payload, len(payload))
        finally:
            kernel32.GlobalUnlock(h_mem)

        opened = False
        for _ in range(5):
            if user32.OpenClipboard(0):
                opened = True
                break
            time.sleep(0.05)

        if not opened:
            kernel32.GlobalFree(h_mem)
            return False

        try:
            user32.EmptyClipboard()
            res = user32.SetClipboardData(_CF_HDROP, h_mem)
            if not res:
                kernel32.GlobalFree(h_mem)
                return False
            return True
        finally:
            user32.CloseClipboard()
    except Exception as exc:
        logger.warning("Win32 CF_HDROP clipboard copy failed: %s", exc)
        return False


def allow_whatsapp_foreground_transfer() -> bool:
    """Esegue l'operazione di abilitazione whatsapp primo piano trasferimento (`allow_whatsapp_foreground_transfer`) (del servizio di messaggistica WhatsApp/Telegram).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if sys.platform != "win32":
        return False
    user32 = get_private_user32()
    if not user32:
        return False
    try:
        allow_fn = getattr(user32, "AllowSetForegroundWindow", None)
        if allow_fn is not None:
            return bool(allow_fn(_ASFW_ANY))
    except Exception as exc:
        logger.debug("AllowSetForegroundWindow notice: %s", exc)
    return False
