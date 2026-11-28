"""Modulo `ui/shell/status_monitor.py` dedicato a stato monitor di stato (della shell principale PyQt6)."""
from __future__ import annotations

import os
import socket
from typing import Any, Optional
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QLabel

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import (
    ensure_remote_session_identity as _shared_ensure_remote_session_identity,
    get_active_server_profile,
    get_remote_client_session_id,
    is_http_thin_client,
    set_remote_client_session_id,
)
from core.config import is_local_service_url
from ui.shell.async_runner import BackgroundTask, stop_background_task
from ui.shell.protocols import AppShellProtocol

_REMOTE_SESSION_ID: Optional[str] = None


def reset_remote_session_identity() -> None:
    """Azzera l'ID sessione remoto locale al cambio di profilo Server (`reset_remote_session_identity`)."""
    global _REMOTE_SESSION_ID
    _REMOTE_SESSION_ID = None
    set_remote_client_session_id(None)


def get_remote_session_id() -> Optional[str]:
    """Restituisce l'ID sessione HTTP registrato sul Server (`get_remote_session_id`).

    Returns:
        Optional[str]: ID sessione attivo oppure `None`.
    """
    return _REMOTE_SESSION_ID if _REMOTE_SESSION_ID is not None else get_remote_client_session_id()


def ensure_remote_session_identity() -> tuple[str, str, str]:
    """Restituisce `(session_id, machine_name, user_name)` per lock/operazioni HTTP (`ensure_remote_session_identity`).

    Returns:
        tuple[str, str, str]: Identificativo sessione Client, hostname e nominativo operatore.
    """
    if _REMOTE_SESSION_ID:
        set_remote_client_session_id(_REMOTE_SESSION_ID)
    return _shared_ensure_remote_session_identity()


def get_active_database_path() -> str:
    """Wrapper lazy per compatibilità test locali (`get_active_database_path`).

    Returns:
        str: Percorso database locale attivo.
    """
    from core.db.engine import get_active_database_path as _fn

    return _fn()


def is_using_custom_database() -> bool:
    """Wrapper lazy per compatibilità test locali (`is_using_custom_database`).

    Returns:
        bool: `True` se è configurato un target DB personalizzato.
    """
    from core.db.engine import is_using_custom_database as _fn

    return _fn()


def get_concurrency_manager():
    """Wrapper lazy per il gestore sessioni DB locale (`get_concurrency_manager`).

    Returns:
        Any: Istanza concurrency manager.
    """
    from core.db.engine import get_concurrency_manager as _fn

    return _fn()


def checkpoint_active_database() -> None:
    """Wrapper lazy per checkpoint database locale (`checkpoint_active_database`)."""
    from core.db.engine import checkpoint_active_database as _fn

    _fn()


def get_engine():
    """Wrapper lazy per ottenere l'engine SQLAlchemy locale (`get_engine`).

    Returns:
        Any: Engine SQLAlchemy attivo.
    """
    from core.db.engine import get_engine as _fn

    return _fn()


def launch_background_backup(active_db: str) -> None:
    """Wrapper lazy per il backup locale in uscita (`launch_background_backup`).

    Args:
        active_db (str): Percorso o target DB attivo.
    """
    from core.db.backup import launch_background_backup as _fn

    _fn(active_db)


class StatusMonitor:
    """Classe `StatusMonitor` che rappresenta e gestisce stato monitor di stato (della shell principale PyQt6).

    Attributes:
        HEARTBEAT_INTERVAL_MS: Parametro relativo a heartbeat di sessione intervallo millisecondi (`HEARTBEAT_INTERVAL_MS`).
        _window: Parametro relativo a finestra (`_window`).
        _refresh_worker (Optional[BackgroundTask]): Parametro relativo a aggiornamento thread worker (`_refresh_worker`).
        _shut_down: Parametro relativo a shut giù (`_shut_down`).
        status_bar: Parametro relativo a stato barra (`status_bar`).
        db_status_label: Stringa o testo per database stato etichetta (`db_status_label`).
        users_status_label: Stringa o testo per utenti stato etichetta (`users_status_label`).
        heartbeat_timer: Parametro relativo a heartbeat di sessione timer (`heartbeat_timer`).
    """

    HEARTBEAT_INTERVAL_MS = 30000

    def __init__(self, window: AppShellProtocol) -> None:
        """Inizializza una nuova istanza di `StatusMonitor` configurando lo stato interno e le dipendenze.

        Args:
            window (AppShellProtocol): Parametro relativo a finestra (`window`).
        """
        self._window = window
        self._refresh_worker: Optional[BackgroundTask] = None
        self._shut_down = False
        self.status_bar = window.statusBar()
        self.db_status_label = QLabel()
        self.db_status_label.setStyleSheet("padding: 2px 8px; color: #475569;")
        self.users_status_label = QLabel()
        self.users_status_label.setStyleSheet("padding: 2px 8px; font-weight: bold; color: #1e293b;")

        self.status_bar.addPermanentWidget(self.db_status_label)
        self.status_bar.addPermanentWidget(self.users_status_label)

        self.heartbeat_timer = QTimer(window)
        self.heartbeat_timer.timeout.connect(self.on_tick)

        # Expose expected attributes on MainWindow for compatibility
        window.status_bar = self.status_bar
        window.db_status_label = self.db_status_label
        window.users_status_label = self.users_status_label
        window.heartbeat_timer = self.heartbeat_timer

    @staticmethod
    def _collect_status_snapshot(send_heartbeat: bool = False) -> tuple[str, bool, str, list[dict]]:
        """Analizza ed estrae stato snapshot da locale o da Server HTTP remoto (`_collect_status_snapshot`).

        Args:
            send_heartbeat (bool): Parametro relativo a invio heartbeat di sessione (`send_heartbeat`).

        Returns:
            tuple[str, bool, str, list[dict]]: Percorso/endpoint, flag remoto, utente e sessioni attive.
        """
        global _REMOTE_SESSION_ID
        profile = get_active_server_profile()
        if is_http_thin_client():
            sdk = PaoloSoftApiClient.from_profile(profile)
            try:
                compat = sdk.check_compatibility(timeout=3.0)
                machine = socket.gethostname()
                user_name = os.environ.get("USERNAME") or os.environ.get("USER") or "Client"
                if _REMOTE_SESSION_ID is None:
                    existing_sid = get_remote_client_session_id()
                    reg = sdk.core.register_session(
                        machine_name=machine,
                        user_name=user_name,
                        session_id=existing_sid,
                    )
                    _REMOTE_SESSION_ID = str(reg.get("session_id") or existing_sid or "")
                    set_remote_client_session_id(_REMOTE_SESSION_ID)
                elif send_heartbeat and _REMOTE_SESSION_ID:
                    sdk.core.heartbeat_session(_REMOTE_SESSION_ID)
                sessions = sdk.core.list_active_sessions()
                hotel = str(compat.get("hotel_name") or "").strip() or profile.server_url
                backend = str(compat.get("db_backend") or "firebird")
                return f"http://{hotel} ({backend})", True, f"{machine} ({user_name})", sessions
            finally:
                sdk.close()

        active_path = get_active_database_path()
        using_custom = is_using_custom_database()
        cm = get_concurrency_manager()
        if send_heartbeat:
            cm.heartbeat()
        active_sessions = cm.get_active_sessions()
        return active_path, using_custom, cm.user_display, active_sessions

    def _on_refresh_finished(self, snapshot: Any) -> None:
        """Gestisce l'evento o il callback relativo a aggiornamento completato (`_on_refresh_finished`) di `StatusMonitor`.

        Args:
            snapshot (Any): Snapshot grezzo dei dati estratti dal PMS TeamSystem.
        """
        self._refresh_worker = None
        if self._shut_down:
            return
        if isinstance(snapshot, tuple) and len(snapshot) == 4:
            self.refresh(_snapshot=snapshot)

    def _on_refresh_error(self, _err: str) -> None:
        """Gestisce l'evento o il callback relativo a aggiornamento errore (`_on_refresh_error`) di `StatusMonitor`.

        Args:
            _err (str): Parametro relativo a errore (`_err`).
        """
        self._refresh_worker = None

    def refresh_async(self, send_heartbeat: bool = False) -> None:
        """Aggiorna e sincronizza asincrono (`refresh_async`) di `StatusMonitor`.

        Args:
            send_heartbeat (bool): Parametro relativo a invio heartbeat di sessione (`send_heartbeat`).
        """
        if self._shut_down:
            return
        if self._refresh_worker is not None:
            try:
                if self._refresh_worker.isRunning():
                    return
            except RuntimeError:
                self._refresh_worker = None

        worker = BackgroundTask(
            self._collect_status_snapshot,
            send_heartbeat=send_heartbeat,
            parent=self._window,
        )
        worker.result_ready.connect(self._on_refresh_finished)
        worker.error.connect(self._on_refresh_error)
        worker.finished.connect(worker.deleteLater)
        self._refresh_worker = worker
        worker.start()

    def start(self) -> None:
        """Esegue l'operazione di avvio (`start`) di `StatusMonitor`."""
        self.heartbeat_timer.start(self.HEARTBEAT_INTERVAL_MS)
        self.refresh_async(send_heartbeat=False)

    def refresh(self, _snapshot: Optional[tuple[str, bool, str, list[dict]]] = None) -> None:
        """Esegue l'operazione di aggiornamento (`refresh`) di `StatusMonitor`.

        Args:
            _snapshot (Optional[tuple[str, bool, str, list[dict]]]): Parametro relativo a snapshot (`_snapshot`).
        """
        tr = self._window.tr
        try:
            if _snapshot is not None:
                active_path, using_custom, user_display, active_sessions = _snapshot
            else:
                active_path, using_custom, user_display, active_sessions = self._collect_status_snapshot(
                    send_heartbeat=False
                )
            filename = os.path.basename(active_path)
            if "backup" in active_path.lower():
                badge = tr("🛡️ Backup attivo: {filename}").format(filename=filename)
            elif using_custom:
                badge = tr("🌐 DB Condiviso: {filename}").format(filename=filename)
            else:
                badge = tr("💾 DB Locale: {filename}").format(filename=filename)

            self.db_status_label.setText(badge)
            self.db_status_label.setToolTip(
                tr("Percorso database attivo:\n{path}").format(path=active_path)
            )

            user_count = len(active_sessions)
            if user_count <= 1:
                self.users_status_label.setText(tr("🟢 1 utente attivo (tu)"))
                self.users_status_label.setToolTip(
                    tr("Sessione locale: {user}").format(user=user_display)
                )
                return

            users_list = "\n".join(
                f"• {s['machine_name']} ({s['user_name']})" for s in active_sessions
            )
            self.users_status_label.setText(
                tr("👥 {count} utenti connessi").format(count=user_count)
            )
            self.users_status_label.setToolTip(
                tr("Utenti attualmente connessi al database:\n{users}").format(users=users_list)
            )
        except Exception:
            pass

    def on_tick(self) -> None:
        """Gestisce l'evento o il callback relativo a ciclo di controllo (tick) (`on_tick`) di `StatusMonitor`.
        """
        try:
            self.refresh_async(send_heartbeat=True)
        except Exception:
            pass

    def shutdown(self) -> None:
        """Esegue l'operazione di arresto (`shutdown`) di `StatusMonitor`."""
        self._shut_down = True
        try:
            self.heartbeat_timer.stop()
        except Exception:
            pass

        self._refresh_worker = stop_background_task(self._refresh_worker)

        global _REMOTE_SESSION_ID
        profile = get_active_server_profile()
        if is_http_thin_client():
            if _REMOTE_SESSION_ID:
                try:
                    sdk = PaoloSoftApiClient.from_profile(profile)
                    try:
                        sdk.core.unregister_session(_REMOTE_SESSION_ID)
                    finally:
                        sdk.close()
                except Exception:
                    pass
                _REMOTE_SESSION_ID = None
                set_remote_client_session_id(None)
            return

        try:
            active_db = get_active_database_path()
        except Exception:
            active_db = ""

        try:
            cm = get_concurrency_manager()
            cm.release_all_locks()
            cm.unregister()
        except Exception:
            pass

        try:
            checkpoint_active_database()
            get_engine().dispose()
        except Exception:
            pass

        if active_db:
            try:
                launch_background_backup(active_db)
            except Exception:
                pass
