"""Test di affidabilità per `async_runner` non bloccante, `MainWindow.open_server_connection_dialog` e `create_sandboxed_html_view` (`tests/test_async_runner_and_main_window.py`)."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import Any, Optional

import pytest
from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QApplication, QDialog, QTextEdit

from ui.email_preview_dialog import EmailPreviewDialog
from ui.shell.async_runner import BackgroundTask, stop_background_task
from ui.shell.main_window import MainWindow
from ui.web_view_utils import create_sandboxed_html_view

_QAPP_REF: Optional[QApplication] = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza `QApplication` condivisa per i test PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


def test_stop_background_task_non_blocking_returns_immediately_on_hung_worker() -> None:
    """Verifica che `stop_background_task` (default `block=False`) non blocchi il thread UI su worker lento (`test_stop_background_task_non_blocking_returns_immediately_on_hung_worker`)."""
    _ensure_qapp()
    started = threading.Event()
    release = threading.Event()

    def _slow_job() -> str:
        started.set()
        release.wait(3.0)
        return "done"

    worker = BackgroundTask(_slow_job)
    worker.start()
    try:
        assert started.wait(2.0)
        t0 = time.monotonic()
        stop_background_task(worker, timeout_ms=2500)
        elapsed = time.monotonic() - t0
        assert elapsed < 0.35, f"stop_background_task ha bloccato il thread UI per {elapsed:.2f}s"
        assert worker.is_cancelled is True
    finally:
        release.set()
        worker.wait(2000)


def test_background_task_owner_destroyed_suppresses_signal_emission_thread_safely() -> None:
    """Verifica che `_emit_lock` e `_on_owner_destroyed` sopprimano i segnali verso un proprietario distrutto (`test_background_task_owner_destroyed_suppresses_signal_emission_thread_safely`)."""
    app = _ensure_qapp()
    owner = QObject()
    received: list[Any] = []
    gate = threading.Event()

    def _job() -> str:
        gate.wait(2.0)
        return "payload"

    worker = BackgroundTask(_job, parent=owner)
    worker.result_ready.connect(received.append)
    worker.start()
    try:
        worker._on_owner_destroyed()
        assert worker._should_emit() is False
        assert worker.is_cancelled is True
        gate.set()
        assert worker.wait(2000)
        app.processEvents()
        assert received == []
    finally:
        gate.set()
        worker.wait(2000)


def test_main_window_open_server_connection_dialog_refreshes_status_monitor_and_resets_clients(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che il cambio Server da `MainWindow` aggiorni `self._status_monitor` (fix refuso `status_monitor`) e azzeri tutti i pool HTTP (`test_main_window_open_server_connection_dialog_refreshes_status_monitor_and_resets_clients`)."""
    calls: list[str] = []

    class _FakeServerConnectionDialog:
        """Dialogo simulato che accetta sempre la nuova configurazione Server (`_FakeServerConnectionDialog`)."""

        class DialogCode:
            """Codici esito compatibili con `QDialog.DialogCode` (`DialogCode`)."""

            Accepted = QDialog.DialogCode.Accepted

        def __init__(self, parent: Any = None) -> None:
            """Inizializza il dialogo simulato (`__init__`).

            Args:
                parent (Any): Finestra genitore.
            """
            self.parent = parent

        def exec(self) -> int:
            """Simula conferma operatore (`exec`).

            Returns:
                int: Codice `Accepted`.
            """
            calls.append("dialog_exec")
            return self.DialogCode.Accepted

    monkeypatch.setattr("ui.shell.server_connection_dialog.ServerConnectionDialog", _FakeServerConnectionDialog)
    monkeypatch.setattr("api_sdk.remote_catalogs.CatalogHttpCache.invalidate", lambda: calls.append("catalog_invalidate"))
    monkeypatch.setattr("api_sdk.client.reset_shared_api_client", lambda: calls.append("reset_shared_api_client"))
    monkeypatch.setattr("microservices.common.http_client.close_all_active_http_clients", lambda: calls.append("close_http_clients"))
    monkeypatch.setattr("ui.shell.status_monitor.reset_remote_session_identity", lambda: calls.append("reset_identity"))

    fake_win = SimpleNamespace(
        _status_monitor=SimpleNamespace(refresh_async=lambda: calls.append("status_monitor_refresh_async")),
        dashboard_tab=SimpleNamespace(load_data=lambda: calls.append("dashboard_load_data")),
        generator_tab=SimpleNamespace(reload_settings_data=lambda: calls.append("generator_reload_settings")),
    )

    MainWindow.open_server_connection_dialog(fake_win)  # type: ignore[arg-type]

    assert calls == [
        "dialog_exec",
        "catalog_invalidate",
        "reset_shared_api_client",
        "close_http_clients",
        "reset_identity",
        "status_monitor_refresh_async",
        "dashboard_load_data",
        "generator_reload_settings",
    ]


def test_sandboxed_html_view_factory_and_email_preview_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica la factory condivisa `create_sandboxed_html_view` e il riuso in `EmailPreviewDialog` (`test_sandboxed_html_view_factory_and_email_preview_dialog`)."""
    _ensure_qapp()
    view = create_sandboxed_html_view(lightweight=True)
    assert isinstance(view, QTextEdit)
    assert view.isReadOnly() is True

    monkeypatch.setattr(EmailPreviewDialog, "_use_lightweight_preview", True)
    dlg = EmailPreviewDialog("<h1>Preventivo Test</h1>")
    try:
        assert isinstance(dlg.web_view, QTextEdit)
        assert "Preventivo Test" in dlg.web_view.toPlainText()
    finally:
        dlg.close()
