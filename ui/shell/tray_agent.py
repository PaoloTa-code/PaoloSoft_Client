"""Modulo `ui/shell/tray_agent.py` dedicato a System Tray agente (della shell principale PyQt6)."""
from __future__ import annotations

import os
import subprocess
import sys

from PyQt6.QtWidgets import QApplication

from core.paths import app_dir, data_path, resource_path
from ui.shell.tray_notifier import TrayNotificationController


def _is_pid_running(pid: int) -> bool:
    """Verifica se un PID Windows/POSIX risulta ancora attivo senza importare `services.scheduler` (`_is_pid_running`).

    Args:
        pid (int): Identificativo numerico del processo.

    Returns:
        bool: `True` se il processo esiste.
    """
    if pid <= 0:
        return False
    try:
        from services.scheduler.supervisor import _is_pid_running as _sup_pid

        return _sup_pid(pid)
    except ImportError:
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False


def _open_full_gui() -> None:
    """Avvia, configura o prepara completo interfaccia grafica (`_open_full_gui`) (della shell principale PyQt6).
    """
    subprocess.Popen([sys.executable, os.path.join(app_dir(), "main.py")], cwd=app_dir())


def _tray_pid_file() -> str:
    """Esegue l'operazione di System Tray PID di processo file (`_tray_pid_file`) (della shell principale PyQt6).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return data_path("tray_agent.pid")


def _acquire_tray_single_instance_lock(pid_file: str | None = None) -> bool:
    """Avvia, configura o prepara System Tray singolo istanza lock di concorrenza (`_acquire_tray_single_instance_lock`) (della shell principale PyQt6).

    Args:
        pid_file (str | None): Percorso sul filesystem per PID di processo file (`pid_file`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    target = pid_file or _tray_pid_file()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    current_pid = os.getpid()
    if os.path.isfile(target):
        try:
            with open(target, "r", encoding="utf-8") as fh:
                existing_pid = int((fh.read() or "").strip())
            if existing_pid != current_pid and _is_pid_running(existing_pid):
                return False
        except Exception:
            pass
    tmp_path = f"{target}.tmp.{current_pid}"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(str(current_pid))
    os.replace(tmp_path, target)
    return True


def _release_tray_single_instance_lock(pid_file: str | None = None) -> None:
    """Chiude, arresta o rilascia System Tray singolo istanza lock di concorrenza (`_release_tray_single_instance_lock`) (della shell principale PyQt6).

    Args:
        pid_file (str | None): Percorso sul filesystem per PID di processo file (`pid_file`).
    """
    target = pid_file or _tray_pid_file()
    try:
        if os.path.isfile(target):
            with open(target, "r", encoding="utf-8") as fh:
                owner = int((fh.read() or "").strip())
            if owner == os.getpid():
                os.remove(target)
    except Exception:
        pass


def launch_tray_agent() -> int:
    """Avvia, configura o prepara System Tray agente (`launch_tray_agent`) (della shell principale PyQt6).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    if not _acquire_tray_single_instance_lock():
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName("PaoloSoft")
    app.setApplicationDisplayName("PaoloSoft")
    app.setQuitOnLastWindowClosed(False)

    from PyQt6.QtGui import QIcon

    app.setWindowIcon(QIcon(resource_path("assets/icon.jpg")))

    controller = TrayNotificationController(
        on_open_app=_open_full_gui,
        on_open_scheduler=_open_full_gui,
        on_open_microservices=_open_full_gui,
        on_exit=app.quit,
        parent=app,
    )
    controller.start()
    controller.poll_async()
    try:
        return app.exec()
    finally:
        controller.stop()
        _release_tray_single_instance_lock()


if __name__ == "__main__":
    sys.exit(launch_tray_agent())
