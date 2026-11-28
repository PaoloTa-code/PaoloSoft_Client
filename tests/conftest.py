"""Configurazione pytest Thin Client (`tests/conftest.py`) priva di dipendenze Server/Firebird."""
from __future__ import annotations

import os
import shutil
import tempfile

import pytest

_CLIENT_TEMP_DIR: str = ""


def pytest_configure(config) -> None:
    """Inizializza directory temporanea e porte HTTP per i test Thin Client (`pytest_configure`).

    Args:
        config: Oggetto configurazione pytest corrente.
    """
    global _CLIENT_TEMP_DIR
    _CLIENT_TEMP_DIR = tempfile.mkdtemp(prefix="paolosoft_client_pytest_")
    os.environ["PAOLOSOFT_FORCE_HTTP_CLIENT"] = "1"
    os.environ["PAOLOSOFT_CLIENT_DATA_DIR"] = _CLIENT_TEMP_DIR
    os.environ["PAOLOSOFT_CLIENT_CONFIG_PATH"] = os.path.join(_CLIENT_TEMP_DIR, "client_config.json")

    from microservices.clients.ports_wiring import register_microservice_client_ports
    from ui.ports_adapter import register_ui_ports_defaults
    from ui.shell.ports_wiring import register_qt_print_port_adapters
    from ui.shell.settings_wiring import register_settings_page_adapters

    register_microservice_client_ports()
    register_ui_ports_defaults()
    register_qt_print_port_adapters()
    register_settings_page_adapters()


def pytest_unconfigure(config) -> None:
    """Rimuove la directory temporanea Thin Client a fine sessione (`pytest_unconfigure`).

    Args:
        config: Oggetto configurazione pytest corrente.
    """
    if _CLIENT_TEMP_DIR and os.path.isdir(_CLIENT_TEMP_DIR):
        shutil.rmtree(_CLIENT_TEMP_DIR, ignore_errors=True)
