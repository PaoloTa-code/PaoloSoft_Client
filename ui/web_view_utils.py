"""Helper condiviso per anteprime HTML sandboxed con `QWebEngineView` o fallback `QTextEdit` (`ui/web_view_utils.py`)."""
from __future__ import annotations

from PyQt6.QtWidgets import QTextEdit, QWidget


def create_sandboxed_html_view(*, lightweight: bool = False) -> QWidget:
    """Costruisce un widget di anteprima HTML isolato (JavaScript e accesso remoto/file disabilitati) (`create_sandboxed_html_view`).

    Args:
        lightweight (bool): Se `True`, restituisce direttamente un `QTextEdit` in sola lettura
            senza inizializzare Chromium `QWebEngineView` (utile nei test headless).

    Returns:
        QWidget: Istanza di `QWebEngineView` configurata in sandbox oppure `QTextEdit` di fallback.
    """
    if lightweight:
        view = QTextEdit()
        view.setReadOnly(True)
        return view
    try:
        from PyQt6.QtWebEngineCore import QWebEngineSettings
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        view = QWebEngineView()
        settings = view.settings()
        if settings is not None:
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, False)
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
            settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
        return view
    except Exception:
        view = QTextEdit()
        view.setReadOnly(True)
        return view
