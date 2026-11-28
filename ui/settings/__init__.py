"""Modulo `ui/settings/__init__.py` dedicato a inizializzazione (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from .tab import SettingsTab
from .crud_dialog import CrudDialog
from .layout_dialog import LayoutEditDialog
from .meeting_dialog import MeetingRoomDialog
from .signature_dialog import EmailSignatureDialog
from .signatures_widget import EmailSignaturesWidget
from .basic_crud_widget import BasicCrudWidget
from .common import _get_supported_languages, _notify_generator_refresh

__all__ = [
    "SettingsTab",
    "CrudDialog",
    "LayoutEditDialog",
    "MeetingRoomDialog",
    "EmailSignatureDialog",
    "EmailSignaturesWidget",
    "BasicCrudWidget",
    "_get_supported_languages",
    "_notify_generator_refresh",
]
