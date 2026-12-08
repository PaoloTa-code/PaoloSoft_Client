"""Test unitari e di integrazione Win32 per l'icona applicativa e l'AppUserModelID di PaoloSoft Client (`tests/test_app_icon.py`)."""
from __future__ import annotations

import ctypes
import os
import sys

import pytest
from PyQt6.QtWidgets import QApplication, QWidget

from ui.shell.app_icon import (
    APP_USER_MODEL_ID,
    apply_native_win32_icon,
    apply_window_app_icon,
    configure_windows_app_id,
    get_app_icon_ico_path,
    get_app_icon_png_path,
    install_app_icon_event_filter,
    load_app_icon,
)


@pytest.fixture(scope="module")
def qt_app() -> QApplication:
    """Restituisce l'istanza `QApplication` condivisa per i test dell'icona (`qt_app`).

    Returns:
        QApplication: Istanza Qt attiva nel processo di test.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


def test_app_icon_assets_exist_and_ico_contains_all_taskbar_resolutions(qt_app: QApplication) -> None:
    """Verifica la presenza di `icon.ico`, `icon.png`, `app_icon.svg` e delle risoluzioni multi-DPI taskbar (`test_app_icon_assets_exist_and_ico_contains_all_taskbar_resolutions`).

    Args:
        qt_app (QApplication): Fixture `QApplication` attiva.
    """
    _ = qt_app
    ico_path = get_app_icon_ico_path()
    png_path = get_app_icon_png_path()
    assert ico_path and os.path.isfile(ico_path)
    assert png_path and os.path.isfile(png_path)
    svg_path = os.path.join(os.path.dirname(ico_path), "icons", "app_icon.svg")
    assert os.path.isfile(svg_path)

    icon = load_app_icon()
    assert not icon.isNull()
    sizes = {(s.width(), s.height()) for s in icon.availableSizes()}
    for required in ((16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)):
        assert required in sizes, f"Risoluzione {required} mancante in assets/icon.ico: {sorted(sizes)}"


@pytest.mark.skipif(sys.platform != "win32", reason="Verifica Win32 Shell AppUserModelID e WM_SETICON solo su Windows")
def test_windows_app_user_model_id_and_native_hicon_binding(qt_app: QApplication) -> None:
    """Verifica che Windows registri `PaoloSoft.Hospitality.Client` e applichi gli handle `WM_SETICON` small e big (`test_windows_app_user_model_id_and_native_hicon_binding`).

    Args:
        qt_app (QApplication): Fixture `QApplication` attiva.
    """
    assert configure_windows_app_id(APP_USER_MODEL_ID) is True

    # Verifica tramite API Windows GetCurrentProcessExplicitAppUserModelID
    app_id_ptr = ctypes.c_wchar_p()
    hr = ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(app_id_ptr))
    assert hr == 0
    try:
        assert app_id_ptr.value == APP_USER_MODEL_ID
    finally:
        if app_id_ptr:
            ctypes.windll.ole32.CoTaskMemFree(app_id_ptr)

    flt1 = install_app_icon_event_filter(qt_app)
    flt2 = install_app_icon_event_filter(qt_app)
    assert flt1 is flt2

    widget = QWidget()
    try:
        apply_window_app_icon(widget, force_native_handle=True)
        assert not widget.windowIcon().isNull()
        assert apply_native_win32_icon(widget, force_native_handle=True) is True

        from ctypes import wintypes

        hwnd = int(widget.winId())
        send_msg = ctypes.windll.user32.SendMessageW
        send_msg.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        send_msg.restype = ctypes.c_ssize_t

        wm_geticon = 0x007F
        h_small = send_msg(hwnd, wm_geticon, 0, 0)  # ICON_SMALL
        h_big = send_msg(hwnd, wm_geticon, 1, 0)  # ICON_BIG
        assert h_small != 0, "ICON_SMALL (barra del titolo) non impostata sull'HWND"
        assert h_big != 0, "ICON_BIG (barra delle applicazioni / Alt+Tab) non impostata sull'HWND"
    finally:
        widget.close()
