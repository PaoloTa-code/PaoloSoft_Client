"""Modulo `services/whatsapp/win32_input.py` dedicato a API nativa Win32 input (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import re
import subprocess
import time
from typing import Optional

from services.whatsapp.win32_clipboard import (
    allow_whatsapp_foreground_transfer,
    set_win32_sig,
)

logger = logging.getLogger(__name__)

_VK_RETURN = 0x0D
_VK_CONTROL = 0x11
_VK_V = 0x56
_INPUT_KEYBOARD = 1
_KEYEVENTF_KEYUP = 0x0002
_MAPVK_VK_TO_VSC = 0
_SW_SHOW = 5
_SW_RESTORE = 9
_HWND_TOPMOST = -1
_HWND_NOTOPMOST = -2
_SWP_NOMOVE = 0x0002
_SWP_NOSIZE = 0x0001
_SWP_SHOWWINDOW = 0x0040
_EXCLUDED_WINDOW_TITLE_TOKENS = (
    "send to whatsapp",
    "invia documento via whatsapp",
    "paolosoft",
    "preventivatore",
    "visual studio",
    "antigravity",
)
_UNREAD_PREFIX_RE = re.compile(r"^\(\d+\+?\)\s*")


class _KEYBDINPUT(ctypes.Structure):
    """Classe `_KEYBDINPUT` che rappresenta e gestisce keybdinput (del servizio di messaggistica WhatsApp/Telegram).
    """
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _MOUSEINPUT(ctypes.Structure):
    """Classe `_MOUSEINPUT` che rappresenta e gestisce mouseinput (del servizio di messaggistica WhatsApp/Telegram).
    """
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    """Classe `_HARDWAREINPUT` che rappresenta e gestisce hardwareinput (del servizio di messaggistica WhatsApp/Telegram).
    """
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    """Classe `_INPUT_UNION` che rappresenta e gestisce input union (del servizio di messaggistica WhatsApp/Telegram).
    """
    _fields_ = [
        ("ki", _KEYBDINPUT),
        ("mi", _MOUSEINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _INPUT(ctypes.Structure):
    """Classe `_INPUT` che rappresenta e gestisce input (del servizio di messaggistica WhatsApp/Telegram).
    """
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_input", _INPUT_UNION),
    ]


def classify_whatsapp_window_title(title: str) -> int:
    """Esegue l'operazione di classificazione whatsapp finestra titolo (`classify_whatsapp_window_title`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        title (str): Parametro relativo a titolo (`title`).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    clean = (title or "").strip()
    if not clean:
        return 0
    low = clean.lower()
    if any(tok in low for tok in _EXCLUDED_WINDOW_TITLE_TOKENS):
        return 0
    if "whatsapp" not in low:
        return 0
    stripped = _UNREAD_PREFIX_RE.sub("", low).strip()
    if stripped in ("whatsapp", "whatsapp beta", "whatsapp desktop"):
        return 2
    return 1


def get_window_title(user32: object, hwnd: int) -> str:
    """Recupera e restituisce finestra titolo (`get_window_title`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        hwnd (int): Parametro relativo a handle finestra Win32 (HWND) (`hwnd`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    try:
        get_len = getattr(user32, "GetWindowTextLengthW", None)
        get_txt = getattr(user32, "GetWindowTextW", None)
        if get_len is None or get_txt is None:
            return ""
        set_win32_sig(get_len, [wintypes.HWND], ctypes.c_int)
        set_win32_sig(get_txt, [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int)
        length = get_len(hwnd)
        if not length or length <= 0:
            return ""
        buff = ctypes.create_unicode_buffer(length + 1)
        get_txt(hwnd, buff, length + 1)
        return buff.value or ""
    except Exception as exc:
        logger.debug("GetWindowTextW failed for hwnd %s: %s", hwnd, exc)
        return ""


def get_window_pid(user32: object, hwnd: int) -> Optional[int]:
    """Recupera e restituisce finestra PID di processo (`get_window_pid`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        hwnd (int): Parametro relativo a handle finestra Win32 (HWND) (`hwnd`).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    try:
        get_tid_pid = getattr(user32, "GetWindowThreadProcessId", None)
        if get_tid_pid is None:
            return None
        set_win32_sig(get_tid_pid, [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD)
        pid = wintypes.DWORD(0)
        get_tid_pid(hwnd, ctypes.byref(pid))
        return int(pid.value) if pid.value else None
    except Exception as exc:
        logger.debug("GetWindowThreadProcessId failed for hwnd %s: %s", hwnd, exc)
        return None


def inspect_whatsapp_hwnd(user32: object, hwnd: int) -> tuple[int, str]:
    """Esegue l'operazione di ispezione whatsapp handle finestra Win32 (HWND) (`inspect_whatsapp_hwnd`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        hwnd (int): Parametro relativo a handle finestra Win32 (HWND) (`hwnd`).

    Returns:
        tuple[int, str]: Collezione degli elementi estratti o elaborati.
    """
    if not user32 or not hwnd:
        return 0, ""
    pid = get_window_pid(user32, hwnd)
    if pid is not None and pid == os.getpid():
        return 0, ""
    title = get_window_title(user32, hwnd)
    return classify_whatsapp_window_title(title), title


def is_whatsapp_foreground(user32: object) -> Optional[str]:
    """Verifica la condizione relativa a whatsapp primo piano (`is_whatsapp_foreground`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not user32:
        return None
    try:
        fg_hwnd = user32.GetForegroundWindow()
        if not fg_hwnd:
            return None
        prio, title = inspect_whatsapp_hwnd(user32, int(fg_hwnd))
        if prio > 0:
            return title
    except Exception as exc:
        logger.debug("WhatsApp foreground check exception: %s", exc)
    return None


def find_whatsapp_window_hwnd(user32: object) -> Optional[int]:
    """Individua e risolve whatsapp finestra handle finestra Win32 (HWND) (`find_whatsapp_window_hwnd`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    if not user32:
        return None
    best_hwnd: Optional[int] = None
    best_prio = 0

    enum_windows = getattr(user32, "EnumWindows", None)
    if enum_windows is not None and hasattr(ctypes, "WINFUNCTYPE"):
        try:
            is_visible_fn = getattr(user32, "IsWindowVisible", None)
            is_iconic_fn = getattr(user32, "IsIconic", None)
            enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            def _cb(hwnd, _lparam):
                """Esegue l'operazione di callback (`_cb`) (del servizio di messaggistica WhatsApp/Telegram).

                Args:
                    hwnd: Parametro relativo a handle finestra Win32 (HWND) (`hwnd`).
                    _lparam: Parametro relativo a lparam (`_lparam`).

                Returns:
                    Istanza di `Any` risultante dall'esecuzione.
                """
                nonlocal best_hwnd, best_prio
                try:
                    h_int = int(hwnd)
                    visible = bool(is_visible_fn(h_int)) if is_visible_fn else True
                    iconic = bool(is_iconic_fn(h_int)) if is_iconic_fn else False
                    if not visible and not iconic:
                        return True
                    prio, _title = inspect_whatsapp_hwnd(user32, h_int)
                    if prio > best_prio:
                        best_prio = prio
                        best_hwnd = h_int
                except Exception as exc:
                    logger.debug("EnumWindows callback ignored hwnd notice: %s", exc)
                return True

            callback = enum_proc_type(_cb)
            enum_windows(callback, 0)
            if best_hwnd:
                return best_hwnd
        except Exception as exc:
            logger.debug("EnumWindows WhatsApp lookup notice: %s", exc)

    try:
        find_win = getattr(user32, "FindWindowW", None)
        if find_win is not None:
            for title_cand in ("WhatsApp", "WhatsApp Beta"):
                cand = find_win(None, title_cand)
                if cand:
                    prio, _ = inspect_whatsapp_hwnd(user32, int(cand))
                    if prio > 0:
                        return int(cand)
    except Exception as exc:
        logger.debug("FindWindowW WhatsApp lookup notice: %s", exc)
    return None


def activate_whatsapp_window_win32(user32: object, hwnd: Optional[int] = None) -> bool:
    """Avvia, configura o prepara whatsapp finestra API nativa Win32 (`activate_whatsapp_window_win32`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        hwnd (Optional[int]): Parametro relativo a handle finestra Win32 (HWND) (`hwnd`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if not user32:
        return False
    target_hwnd = hwnd or find_whatsapp_window_hwnd(user32)
    if not target_hwnd:
        return False

    kernel32 = getattr(getattr(ctypes, "windll", None), "kernel32", None)
    attached_pairs: list[tuple[int, int]] = []
    try:
        allow_whatsapp_foreground_transfer()

        is_iconic_fn = getattr(user32, "IsIconic", None)
        show_win_fn = getattr(user32, "ShowWindow", None)
        set_win32_sig(is_iconic_fn, [wintypes.HWND], wintypes.BOOL)
        set_win32_sig(show_win_fn, [wintypes.HWND, ctypes.c_int], wintypes.BOOL)
        if show_win_fn is not None:
            show_win_fn(
                target_hwnd,
                _SW_RESTORE if (is_iconic_fn is not None and is_iconic_fn(target_hwnd)) else _SW_SHOW,
            )

        attach_fn = getattr(user32, "AttachThreadInput", None)
        get_tid_fn = getattr(user32, "GetWindowThreadProcessId", None)
        get_cur_tid = getattr(kernel32, "GetCurrentThreadId", None) if kernel32 else None
        set_win32_sig(attach_fn, [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL], wintypes.BOOL)
        set_win32_sig(get_tid_fn, [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD)
        if attach_fn is not None and get_tid_fn is not None and get_cur_tid is not None:
            cur_tid = int(get_cur_tid() or 0)
            fg_hwnd = int(user32.GetForegroundWindow() or 0)
            fg_tid = int(get_tid_fn(fg_hwnd, None) or 0) if fg_hwnd else 0
            target_tid = int(get_tid_fn(target_hwnd, None) or 0)
            for other_tid in (fg_tid, target_tid):
                if cur_tid and other_tid and cur_tid != other_tid and (cur_tid, other_tid) not in attached_pairs:
                    if attach_fn(cur_tid, other_tid, True):
                        attached_pairs.append((cur_tid, other_tid))

        set_win_pos = getattr(user32, "SetWindowPos", None)
        set_win32_sig(
            set_win_pos,
            [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT],
            wintypes.BOOL,
        )
        if set_win_pos is not None:
            flags = _SWP_NOMOVE | _SWP_NOSIZE | _SWP_SHOWWINDOW
            try:
                set_win_pos(target_hwnd, _HWND_TOPMOST, 0, 0, 0, 0, flags)
                set_win_pos(target_hwnd, _HWND_NOTOPMOST, 0, 0, 0, 0, flags)
            except Exception as exc:
                logger.debug("SetWindowPos topmost toggle notice: %s", exc)

        for fn_name in ("BringWindowToTop", "SetForegroundWindow", "SetActiveWindow"):
            fn = getattr(user32, fn_name, None)
            if fn is not None:
                set_win32_sig(fn, [wintypes.HWND], wintypes.HANDLE if fn_name == "SetActiveWindow" else wintypes.BOOL)
                try:
                    fn(target_hwnd)
                except Exception as exc:
                    logger.debug("%s failed cleanly: %s", fn_name, exc)
    except Exception as exc:
        logger.debug("Win32 activate_whatsapp_window_win32 notice: %s", exc)
    finally:
        attach_fn = getattr(user32, "AttachThreadInput", None)
        if attach_fn is not None:
            for cur_tid, other_tid in attached_pairs:
                try:
                    attach_fn(cur_tid, other_tid, False)
                except Exception as exc:
                    logger.debug("AttachThreadInput detach notice: %s", exc)

    return bool(is_whatsapp_foreground(user32))


def run_hidden_powershell(ps_script: str, timeout: float) -> Optional[subprocess.CompletedProcess]:
    """Esegue la procedura di nascosto PowerShell (`run_hidden_powershell`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        ps_script (str): Parametro relativo a PowerShell script (`ps_script`).
        timeout (float): Tempo massimo di attesa espresso in secondi.

    Returns:
        Optional[subprocess.CompletedProcess]: Istanza di `Optional[subprocess.CompletedProcess]` risultante dall'esecuzione.
    """
    run_kwargs: dict = {
        "capture_output": True,
        "text": True,
        "timeout": max(0.5, float(timeout)),
        "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0),
    }
    if hasattr(subprocess, "STARTUPINFO") and hasattr(subprocess, "STARTF_USESHOWWINDOW"):
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        run_kwargs["startupinfo"] = si
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        **run_kwargs,
    )


def activate_whatsapp_via_powershell(max_wait_seconds: float) -> bool:
    """Avvia, configura o prepara whatsapp tramite PowerShell (`activate_whatsapp_via_powershell`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        max_wait_seconds (float): Parametro relativo a massimo attesa secondi (`max_wait_seconds`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    ps_script = (
        "$wshell = New-Object -ComObject WScript.Shell; "
        "if ($wshell.AppActivate('WhatsApp')) { Write-Host 'ACTIVATED' } else { Write-Host 'NOT_FOUND' }"
    )
    try:
        res = run_hidden_powershell(ps_script, timeout=min(2.0, max_wait_seconds))
        return res is not None and "ACTIVATED" in (res.stdout or "")
    except Exception as exc:
        logger.debug("PowerShell AppActivate('WhatsApp') error: %s", exc)
        return False


def get_foreground_whatsapp_hwnd(user32: object) -> Optional[int]:
    """Recupera e restituisce primo piano whatsapp handle finestra Win32 (HWND) (`get_foreground_whatsapp_hwnd`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    if not user32:
        return None
    try:
        fg_hwnd = user32.GetForegroundWindow()
        if not fg_hwnd:
            return None
        prio, _title = inspect_whatsapp_hwnd(user32, int(fg_hwnd))
        if prio > 0:
            return int(fg_hwnd)
    except Exception as exc:
        logger.debug("WhatsApp HWND foreground check exception: %s", exc)
    return None


def get_vsc_scan_code(user32: object, vk_code: int) -> int:
    """Recupera e restituisce scan code hardware scansione codice (`get_vsc_scan_code`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        vk_code (int): Stringa o testo per vk codice (`vk_code`).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    try:
        map_fn = getattr(user32, "MapVirtualKeyW", None)
        if map_fn is not None:
            set_win32_sig(map_fn, [wintypes.UINT, wintypes.UINT], wintypes.UINT)
            return int(map_fn(vk_code, _MAPVK_VK_TO_VSC) or 0)
    except Exception as exc:
        logger.debug("MapVirtualKeyW failed for vk=%s: %s", vk_code, exc)
    return 0


def make_keybd_input(user32: object, vk_code: int, key_up: bool = False) -> _INPUT:
    """Costruisce e restituisce evento tastiera Win32 input (`make_keybd_input`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        vk_code (int): Stringa o testo per vk codice (`vk_code`).
        key_up (bool): Parametro relativo a chiave su (`key_up`).

    Returns:
        _INPUT: Istanza di `_INPUT` risultante dall'esecuzione.
    """
    flags = _KEYEVENTF_KEYUP if key_up else 0
    scan = get_vsc_scan_code(user32, vk_code)
    inp = _INPUT()
    inp.type = _INPUT_KEYBOARD
    inp._input.ki = _KEYBDINPUT(wVk=vk_code, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def send_win32_key_combo(user32: object, vk_codes: list[int]) -> None:
    """Invia o notifica API nativa Win32 chiave menu a tendina (`send_win32_key_combo`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
        vk_codes (list[int]): Parametro relativo a vk codici (`vk_codes`).
    """
    send_input = getattr(user32, "SendInput", None)
    if send_input is not None:
        try:
            set_win32_sig(send_input, [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int], wintypes.UINT)
            inputs = [make_keybd_input(user32, vk, key_up=False) for vk in vk_codes]
            inputs.extend(make_keybd_input(user32, vk, key_up=True) for vk in reversed(vk_codes))
            arr = (_INPUT * len(inputs))(*inputs)
            if send_input(len(inputs), arr, ctypes.sizeof(_INPUT)) == len(inputs):
                return
        except Exception as exc:
            logger.debug("Win32 SendInput fallback to keybd_event: %s", exc)

    for vk in vk_codes:
        user32.keybd_event(vk, get_vsc_scan_code(user32, vk), 0, 0)
        time.sleep(0.03)
    time.sleep(0.05)
    for vk in reversed(vk_codes):
        user32.keybd_event(vk, get_vsc_scan_code(user32, vk), _KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)


def send_win32_enter(user32: object) -> None:
    """Invia o notifica API nativa Win32 tasto Invio (`send_win32_enter`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
    """
    send_win32_key_combo(user32, [_VK_RETURN])


def send_win32_ctrl_v(user32: object) -> None:
    """Invia o notifica API nativa Win32 ctrl v (`send_win32_ctrl_v`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).
    """
    send_win32_key_combo(user32, [_VK_CONTROL, _VK_V])


def invoke_whatsapp_preview_send_button_via_uia(user32: object) -> bool:
    """Esegue la procedura di whatsapp anteprima invio pulsante tramite uia (`invoke_whatsapp_preview_send_button_via_uia`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        user32 (object): Parametro relativo a user32 (`user32`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    fg_hwnd = get_foreground_whatsapp_hwnd(user32)
    if not fg_hwnd:
        return False

    ps_script = f"""
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]({int(fg_hwnd)}))
if ($null -eq $root) {{ Write-Host 'NO_ROOT'; exit }}
$btnCond = New-Object System.Windows.Automation.AndCondition(
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::IsEnabledProperty, $true))
)
$nameOrIdCond = New-Object System.Windows.Automation.OrCondition(
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, 'Invia')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, 'Send')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, 'Invia messaggio')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, 'Send message')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'SendButton')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'SendMessagesButton')),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, 'SendMessageButton'))
)
$cond = New-Object System.Windows.Automation.AndCondition($btnCond, $nameOrIdCond)
$target = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $cond)
if ($null -eq $target -or $target.Current.IsOffscreen) {{ Write-Host 'NOT_FOUND'; exit }}
try {{
    $inv = $target.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
    $inv.Invoke()
    Write-Host 'INVOKED'
    exit
}} catch {{
}}
try {{
    $leg = $target.GetCurrentPattern([System.Windows.Automation.LegacyIAccessiblePattern]::Pattern)
    $leg.DoDefaultAction()
    Write-Host 'INVOKED'
}} catch {{
    Write-Host 'NOT_INVOKED'
}}
"""
    try:
        res = run_hidden_powershell(ps_script, timeout=3.5)
        return res is not None and "INVOKED" in (res.stdout or "")
    except Exception as exc:
        logger.debug("WhatsApp UIA send check failed: %s", exc)
        return False


def get_desktop_unlock_state() -> dict[str, object]:
    """Recupera e restituisce desktop sblocco stato (`get_desktop_unlock_state`) (del servizio di messaggistica WhatsApp/Telegram).

    Returns:
        dict[str, object]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    try:
        from core.win32_session import get_desktop_session_state

        return get_desktop_session_state()
    except Exception as exc:
        logger.debug("Desktop session state query fell back to unlocked default: %s", exc)
        return {
            "interactive_session": True,
            "desktop_unlocked": True,
            "desktop_name": "Default",
            "reason": "",
        }
