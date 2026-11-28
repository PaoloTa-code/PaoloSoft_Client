"""Modulo `ui/shell/option_expiration_coordinator.py` dedicato a opzione scadenza coordinatore (della shell principale PyQt6)."""
from __future__ import annotations

import logging
from typing import Any

from PyQt6.QtWidgets import QMessageBox

from microservices.clients import CoreApiClient
from ui.shell.async_runner import BackgroundTask, stop_background_task
from ui.shell.protocols import AppShellProtocol

logger = logging.getLogger(__name__)

# Hook opzionale per test isolati legacy (senza dipendenze dirette da core.db)
read_system_settings_fields: Any = None


def _resolve_notify_on_expiration() -> bool:
    """Individua e risolve notifica su scadenza via HTTP Server (`_resolve_notify_on_expiration`) (della shell principale PyQt6).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    try:
        if callable(read_system_settings_fields):
            row = read_system_settings_fields("pms_option_notify_on_expiration")
            val = row.get("pms_option_notify_on_expiration")
            return True if val is None else bool(val)
        settings = CoreApiClient().get_system_settings()
        val = settings.get("pms_option_notify_on_expiration")
        return True if val is None else bool(val)
    except Exception:
        return True


def format_options_check_feedback(result: dict[str, Any], *, default_title_msg: str) -> tuple[bool, str]:
    """Formatta e genera l'output per opzioni verifica messaggio di riscontro (`format_options_check_feedback`) (della shell principale PyQt6).

    Args:
        result (dict[str, Any]): Parametro relativo a risultato (`result`).
        default_title_msg (str): Parametro relativo a predefinito titolo messaggio (`default_title_msg`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    ok = bool(result.get("ok", False))
    status = str(result.get("status") or ("SUCCESS" if ok else "ERROR")).upper()
    summary = str(result.get("summary") or "").strip() or default_title_msg
    err_msg = str(result.get("error_message") or "").strip()
    details = result.get("details") if isinstance(result.get("details"), dict) else {}
    notif_errors = list(details.get("notification_errors") or [])

    message = summary
    if notif_errors:
        message += "\n\nAttenzione — alcune notifiche di rilascio ai clienti non sono state inviate:\n" + "\n".join(
            f"- {item}" for item in notif_errors
        )
    elif err_msg and err_msg not in summary:
        message += f"\n\nDettagli:\n{err_msg}"

    is_warning = (not ok) or status in ("WARNING", "ERROR") or bool(notif_errors)
    return is_warning, message


class OptionExpirationCoordinator:
    """Coordinatore operativo `OptionExpirationCoordinator` responsabile di opzione scadenza coordinatore (della shell principale PyQt6).

    Attributes:
        _window: Parametro relativo a finestra (`_window`).
        _worker: Parametro relativo a thread worker (`_worker`).
    """

    def __init__(self, window: AppShellProtocol) -> None:
        """Inizializza una nuova istanza di `OptionExpirationCoordinator` configurando lo stato interno e le dipendenze.

        Args:
            window (AppShellProtocol): Parametro relativo a finestra (`window`).
        """
        self._window = window
        self._worker = None

    def stop(self) -> None:
        """Esegue l'operazione di arresto (`stop`) di `OptionExpirationCoordinator`."""
        self._worker = stop_background_task(self._worker)

    @staticmethod
    def _execute_via_core_api() -> dict[str, Any]:
        """Esegue la procedura di tramite nucleo API (`_execute_via_core_api`) di `OptionExpirationCoordinator`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        notify_enabled = _resolve_notify_on_expiration()
        return CoreApiClient().run_options_check_expired(
            notify=notify_enabled,
            trigger_source="manual_ui",
        )

    def run_check(self, silent: bool = True) -> None:
        """Esegue la procedura di verifica (`run_check`) di `OptionExpirationCoordinator`.

        Args:
            silent (bool): Parametro relativo a silenzioso (`silent`).
        """
        if self._worker is not None and self._worker.isRunning():
            return

        run_async = getattr(self._window, "_run_option_expiration_async", True)
        if not run_async:
            try:
                res = self._execute_via_core_api()
            except Exception as exc:
                logger.exception("Manual option expiration check failed: %s", exc)
                res = {
                    "ok": False,
                    "status": "ERROR",
                    "summary": f"Errore durante il controllo scadenza opzioni:\n{exc}",
                    "error_message": str(exc),
                }
            self._on_finished(res, silent=silent)
            return

        worker = BackgroundTask(
            self._execute_via_core_api,
            error_fallback=lambda exc: {
                "ok": False,
                "status": "ERROR",
                "summary": f"Errore durante il controllo scadenza opzioni:\n{exc}",
                "error_message": str(exc),
            },
            parent=self._window,
        )
        worker.result_ready.connect(lambda res, s=silent: self._on_finished(res, silent=s))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_finished(self, result: dict[str, Any] | None, silent: bool = True) -> None:
        """Gestisce l'evento o il callback relativo a completato (`_on_finished`) di `OptionExpirationCoordinator`.

        Args:
            result (dict[str, Any] | None): Parametro relativo a risultato (`result`).
            silent (bool): Parametro relativo a silenzioso (`silent`).
        """
        self._worker = None
        self._window.notify_option_expirations_updated()

        if silent or result is None:
            return

        is_warning, message = format_options_check_feedback(
            result,
            default_title_msg=self._window.tr("Controllo scadenza opzioni completato."),
        )
        title = self._window.tr("Controllo Scadenza Opzioni PMS")
        if is_warning:
            QMessageBox.warning(self._window, title, message)
        else:
            QMessageBox.information(self._window, title, message)
