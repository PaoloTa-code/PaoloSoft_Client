"""Componenti PyQt6 per la revisione Desktop, pairing QR Code e gestione foto del Check-in Mobile (`features/checkin/ui`)."""
from __future__ import annotations

from features.checkin.ui.checkin_dialog import CheckinDesktopDialog, ManualMediaPurgeDialog
from features.checkin.ui.pairing_dialog import SmartphonePairingDialog, render_qr_pixmap
from features.checkin.ui.photo_viewer import CheckinPhotoViewerWidget
from features.checkin.ui.qr_encoder import encode_qr_matrix

__all__ = [
    "CheckinDesktopDialog",
    "CheckinPhotoViewerWidget",
    "ManualMediaPurgeDialog",
    "SmartphonePairingDialog",
    "encode_qr_matrix",
    "render_qr_pixmap",
]
