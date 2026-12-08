"""Entrypoint Thin Client PyQt6 di PaoloSoft Client (`main.py`)."""
from __future__ import annotations

import ctypes
import os
import sys
import traceback

os.environ.setdefault("PAOLOSOFT_FORCE_HTTP_CLIENT", "1")


def _report_startup_failure(exc: BaseException) -> int:
    """Salva traccia diagnostica in caso di errore irreversibile all'avvio (`_report_startup_failure`).

    Args:
        exc (BaseException): Eccezione catturata durante il bootstrap GUI.

    Returns:
        int: Codice di uscita `1`.
    """
    details = traceback.format_exc()
    log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "startup_error.log")
    try:
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(details)
    except OSError:
        pass
    msg = f"Impossibile avviare PaoloSoft Client:\n\n{exc}\n\nDettagli in:\n{log_path}"
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(None, msg, "PaoloSoft Client - Errore Avvio", 0x10)
        except Exception:
            pass
    return 1


def _should_launch_tray_only(argv: list[str]) -> bool:
    """Verifica se l'avvio richiede il solo agente System Tray (`_should_launch_tray_only`).

    Args:
        argv (list[str]): Argomenti passati al processo.

    Returns:
        bool: `True` se è stato passato unicamente `--tray`.
    """
    return len(argv) == 1 and argv[0].strip().lower() == "--tray"


def _dispatch_tray() -> int:
    """Avvia l'agente leggero System Tray Client (`_dispatch_tray`).

    Returns:
        int: Codice di uscita del processo Tray.
    """
    from ui.shell.tray_agent import launch_tray_agent

    return launch_tray_agent()


def __getattr__(name: str):
    """Espone in modalità lazy i simboli GUI principali per compatibilità import (`__getattr__`).

    Args:
        name (str): Nome dell'attributo richiesto.

    Returns:
        object: Classe `MainWindow` o funzione `launch_application`.

    Raises:
        AttributeError: Se il nome richiesto non è esposto.
    """
    if name == "MainWindow":
        from ui.shell.main_window import MainWindow

        return MainWindow
    if name == "launch_application":
        from ui.shell.bootstrap import launch_application

        return launch_application
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["MainWindow", "launch_application"]


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PaoloSoft.Hospitality.Client")
        except Exception:
            pass
    raw_args = sys.argv[1:]
    try:
        if _should_launch_tray_only(raw_args):
            sys.exit(_dispatch_tray())
        from ui.shell.bootstrap import launch_application

        sys.exit(launch_application())
    except SystemExit:
        raise
    except Exception as _run_exc:
        sys.exit(_report_startup_failure(_run_exc))
