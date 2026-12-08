"""Gestione centralizzata dell'icona applicativa e dell'identità taskbar Windows per PaoloSoft Client (`ui/shell/app_icon.py`)."""
from __future__ import annotations

import ctypes
import os
import sys
from typing import Optional

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QWidget

from core.paths import resource_path

APP_USER_MODEL_ID = "PaoloSoft.Hospitality.Client"

_APP_ID_CONFIGURED: Optional[str] = None
_CACHED_HICONS: dict[str, tuple[int, int]] = {}


def configure_windows_app_id(app_id: str = APP_USER_MODEL_ID) -> bool:
    """Registra l'AppUserModelID Windows del processo prima di `QApplication` per separare la taskbar da `pythonw.exe` (`configure_windows_app_id`).

    Args:
        app_id (str): Identificativo univoco applicativo Windows Shell (default `PaoloSoft.Hospitality.Client`).

    Returns:
        bool: `True` se l'identificativo è stato registrato con successo su Windows, `False` altrove o in caso di errore.
    """
    global _APP_ID_CONFIGURED
    if sys.platform != "win32":
        return False
    clean_id = (app_id or APP_USER_MODEL_ID).strip() or APP_USER_MODEL_ID
    if _APP_ID_CONFIGURED == clean_id:
        return True
    try:
        from ctypes import wintypes

        shell32 = ctypes.windll.shell32
        fn = shell32.SetCurrentProcessExplicitAppUserModelID
        fn.argtypes = [wintypes.LPCWSTR]
        fn.restype = ctypes.c_long
        hr = int(fn(clean_id))
        if hr == 0:
            _APP_ID_CONFIGURED = clean_id
            return True
    except Exception:
        return False
    return False


def get_app_icon_ico_path() -> str:
    """Restituisce il percorso assoluto del file multi-risoluzione `assets/icon.ico` se presente (`get_app_icon_ico_path`).

    Returns:
        str: Percorso assoluto di `assets/icon.ico` oppure stringa vuota se assente.
    """
    cand = resource_path("assets/icon.ico")
    return cand if os.path.isfile(cand) else ""


def get_app_icon_png_path() -> str:
    """Restituisce il percorso dell'icona PNG trasparente (con fallback a `icon.jpg`) per Splash Screen e header UI (`get_app_icon_png_path`).

    Returns:
        str: Percorso assoluto dell'immagine icona disponibile oppure stringa vuota.
    """
    for rel in ("assets/icon.png", "assets/icon.jpg", "assets/icon.ico"):
        cand = resource_path(rel)
        if os.path.isfile(cand):
            return cand
    return ""


def load_app_icon() -> QIcon:
    """Carica l'icona applicativa multi-risoluzione di PaoloSoft Client (`load_app_icon`).

    Preferisce `assets/icon.ico` (contenente tutti i livelli 16..256 px pre-ottimizzati) con fallback
    automatico a `assets/icon.png` e `assets/icon.jpg`.

    Returns:
        QIcon: Istanza `QIcon` pronta per `QApplication`, finestre e `QSystemTrayIcon`.
    """
    ico_path = get_app_icon_ico_path()
    if ico_path:
        icon = QIcon(ico_path)
        if not icon.isNull():
            return icon
    for rel in ("assets/icon.png", "assets/icon.jpg"):
        cand = resource_path(rel)
        if os.path.isfile(cand):
            icon = QIcon(cand)
            if not icon.isNull():
                return icon
    return QIcon()


def _load_win32_hicons(ico_path: str) -> tuple[int, int]:
    """Carica e memorizza in cache gli handle Win32 `HICON` small (barra del titolo) e big (taskbar/Alt+Tab) (`_load_win32_hicons`).

    Args:
        ico_path (str): Percorso assoluto del file `.ico`.

    Returns:
        tuple[int, int]: Coppia `(hicon_small, hicon_big)` come interi 64-bit safe (`0` se non caricabile).
    """
    if sys.platform != "win32" or not ico_path or not os.path.isfile(ico_path):
        return (0, 0)
    cached = _CACHED_HICONS.get(ico_path)
    if cached is not None:
        return cached
    try:
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        get_metrics = user32.GetSystemMetrics
        get_metrics.argtypes = [ctypes.c_int]
        get_metrics.restype = ctypes.c_int

        load_image = user32.LoadImageW
        load_image.argtypes = [
            wintypes.HINSTANCE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        load_image.restype = wintypes.HANDLE

        image_icon = 1
        lr_loadfromfile = 0x00000010
        cx_sm = max(16, int(get_metrics(49)))  # SM_CXSMICON
        cy_sm = max(16, int(get_metrics(50)))  # SM_CYSMICON
        cx_big = max(32, int(get_metrics(11)))  # SM_CXICON
        cy_big = max(32, int(get_metrics(12)))  # SM_CYICON

        h_small = int(load_image(None, ico_path, image_icon, cx_sm, cy_sm, lr_loadfromfile) or 0)
        h_big = int(load_image(None, ico_path, image_icon, cx_big, cy_big, lr_loadfromfile) or 0)
        if h_small or h_big:
            _CACHED_HICONS[ico_path] = (h_small, h_big)
        return (h_small, h_big)
    except Exception:
        return (0, 0)


def apply_native_win32_icon(widget: QWidget, *, force_native_handle: bool = False) -> bool:
    """Applica esplicitamente `WM_SETICON` e `GCLP_HICON` sull'`HWND` Windows di una finestra PyQt6 (`apply_native_win32_icon`).

    Impedisce a Windows di ripiegare sull'icona embedded di `pythonw.exe` nella barra del titolo,
    nella barra delle applicazioni e nello switcher Alt+Tab.

    Args:
        widget (QWidget): Finestra o dialogo PyQt6 top-level.
        force_native_handle (bool): Se `True`, forza la creazione dell'`HWND` anche prima di `show()`.

    Returns:
        bool: `True` se gli handle `HICON` sono stati applicati all'`HWND`, `False` altrimenti.
    """
    if sys.platform != "win32" or widget is None:
        return False
    if not force_native_handle and not widget.testAttribute(Qt.WidgetAttribute.WA_WState_Created):
        return False
    ico_path = get_app_icon_ico_path()
    h_small, h_big = _load_win32_hicons(ico_path)
    if not h_small and not h_big:
        return False
    try:
        from ctypes import wintypes

        hwnd = int(widget.winId())
        if not hwnd:
            return False

        user32 = ctypes.windll.user32
        send_msg = user32.SendMessageW
        send_msg.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        send_msg.restype = ctypes.c_ssize_t

        wm_seticon = 0x0080
        icon_small = 0
        icon_big = 1
        if h_small:
            send_msg(hwnd, wm_seticon, icon_small, h_small)
        if h_big:
            send_msg(hwnd, wm_seticon, icon_big, h_big)

        if hasattr(user32, "SetClassLongPtrW") and ctypes.sizeof(ctypes.c_void_p) == 8:
            set_class_long = user32.SetClassLongPtrW
            set_class_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_class_long.restype = ctypes.c_ssize_t
        else:
            set_class_long = user32.SetClassLongW
            set_class_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            set_class_long.restype = ctypes.c_long

        gclp_hicon = -14
        gclp_hiconsm = -34
        if h_big:
            set_class_long(hwnd, gclp_hicon, h_big)
        if h_small:
            set_class_long(hwnd, gclp_hiconsm, h_small)
        return True
    except Exception:
        return False


def apply_window_app_icon(widget: QWidget, *, force_native_handle: bool = False) -> None:
    """Imposta sia `QWidget.setWindowIcon` sia gli handle Win32 nativi sull'`HWND` della finestra (`apply_window_app_icon`).

    Args:
        widget (QWidget): Finestra o dialog PyQt6 su cui applicare l'icona di PaoloSoft.
        force_native_handle (bool): Se `True`, forza la creazione dell'`HWND` su Windows se non ancora creato.
    """
    icon = load_app_icon()
    if not icon.isNull():
        widget.setWindowIcon(icon)
    apply_native_win32_icon(widget, force_native_handle=force_native_handle)


class _AppWindowIconEventFilter(QObject):
    """Filtro eventi globale su `QApplication` che garantisce l'icona Win32 nativa su ogni finestra mostrata (`_AppWindowIconEventFilter`)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Intercetta `QEvent.Type.Show` sulle finestre top-level applicando l'icona Win32 se non sovrascritta (`eventFilter`).

        Args:
            watched (QObject): Oggetto Qt osservato dal filtro.
            event (QEvent): Evento Qt intercettato.

        Returns:
            bool: Sempre `False` per non bloccare la propagazione dell'evento.
        """
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow():
            try:
                app = QApplication.instance()
                app_icon_key = app.windowIcon().cacheKey() if isinstance(app, QApplication) else 0
                cur_icon = watched.windowIcon()
                if cur_icon.isNull() or (app_icon_key and cur_icon.cacheKey() == app_icon_key):
                    apply_native_win32_icon(watched, force_native_handle=False)
            except Exception:
                pass
        return False


def install_app_icon_event_filter(app: QApplication) -> QObject:
    """Installa in modo idempotente il filtro globale dell'icona finestra su `QApplication` (`install_app_icon_event_filter`).

    Args:
        app (QApplication): Istanza Qt principale dell'applicazione.

    Returns:
        QObject: Istanza del filtro installato e agganciato a `app`.
    """
    existing = getattr(app, "_paolosoft_icon_filter", None)
    if isinstance(existing, _AppWindowIconEventFilter):
        return existing
    flt = _AppWindowIconEventFilter(app)
    app.installEventFilter(flt)
    setattr(app, "_paolosoft_icon_filter", flt)
    return flt
