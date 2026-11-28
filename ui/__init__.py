"""Modulo `ui/__init__.py` dedicato a inizializzazione (dell'interfaccia grafica PyQt6)."""
from ui.ports_adapter import register_ui_ports_defaults

register_ui_ports_defaults()

__all__ = ["register_ui_ports_defaults"]
