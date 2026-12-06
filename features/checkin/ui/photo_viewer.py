"""Widget PyQt6 visualizzatore foto documenti e garanzia con zoom, rotazione ed eliminazione manuale (`features/checkin/ui/photo_viewer.py`)."""
from __future__ import annotations

from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QTransform
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import CheckinServicePort

_MEDIA_ROLE_LABELS: dict[str, str] = {
    "DOC_FRONT": "Documento — Fronte",
    "DOC_BACK": "Documento — Retro",
    "GUARANTEE_FRONT": "Carta Garanzia — Fronte",
    "GUARANTEE_BACK": "Carta Garanzia — Retro",
    "AUTH_FORM_SIGNED": "Modulo Autorizzazione Firmato",
}


class CheckinPhotoViewerWidget(QWidget):
    """Visualizzatore affiancato per ispezionare, zoomare, ruotare o eliminare manualmente le foto acquisite (`CheckinPhotoViewerWidget`).

    Attributes:
        _client (CheckinServicePort): Client HTTP per il download autenticato dei media.
        _on_delete_media (Optional[Callable[[str], None]]): Callback invocata quando l'operatore elimina una foto.
        _media_items (list[dict[str, Any]]): Metadati delle foto attualmente caricate.
        _pixmap_cache (dict[str, QPixmap]): Cache in memoria dei `QPixmap` scaricati per `media_id`.
        _current_media_id (Optional[str]): ID della foto attualmente visualizzata.
        _zoom_factor (float): Fattore di ingrandimento corrente.
        _rotation_deg (int): Angolo di rotazione corrente in gradi (`0`, `90`, `180`, `270`).
    """

    def __init__(
        self,
        *,
        client: CheckinServicePort,
        on_delete_media: Optional[Callable[[str], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il visualizzatore foto con barra strumenti zoom/rotazione ed elenco miniature (`__init__`).

        Args:
            client (CheckinServicePort): Client HTTP del servizio check-in.
            on_delete_media (Optional[Callable[[str], None]]): Callback opzionale su richiesta eliminazione manuale foto.
            parent (Optional[QWidget]): Widget padre PyQt6.
        """
        super().__init__(parent)
        self._client = client
        self._on_delete_media = on_delete_media
        self._media_items: list[dict[str, Any]] = []
        self._pixmap_cache: dict[str, QPixmap] = {}
        self._current_media_id: Optional[str] = None
        self._zoom_factor: float = 1.0
        self._rotation_deg: int = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)

        # Toolbar azioni immagine
        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_out.setToolTip("Riduci zoom")
        self.btn_zoom_out.setFixedWidth(34)
        self.btn_zoom_out.clicked.connect(lambda: self._adjust_zoom(0.8))

        self.btn_zoom_fit = QPushButton("100%")
        self.btn_zoom_fit.setToolTip("Adatta alla finestra")
        self.btn_zoom_fit.clicked.connect(self._reset_view)

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setToolTip("Aumenta zoom")
        self.btn_zoom_in.setFixedWidth(34)
        self.btn_zoom_in.clicked.connect(lambda: self._adjust_zoom(1.25))

        self.btn_rot_l = QPushButton("↺ 90°")
        self.btn_rot_l.clicked.connect(lambda: self._rotate(-90))

        self.btn_rot_r = QPushButton("↻ 90°")
        self.btn_rot_r.clicked.connect(lambda: self._rotate(90))

        self.btn_delete = QPushButton("Elimina foto")
        self.btn_delete.setStyleSheet("color: #B91C1C; font-weight: 600;")
        self.btn_delete.setEnabled(False)
        self.btn_delete.clicked.connect(self._request_delete_current)

        for w in (self.btn_zoom_out, self.btn_zoom_fit, self.btn_zoom_in, self.btn_rot_l, self.btn_rot_r):
            bar.addWidget(w)
        bar.addStretch()
        bar.addWidget(self.btn_delete)
        root.addLayout(bar)

        # Lista foto disponibili per la camera / ospite
        self.media_list = QListWidget()
        self.media_list.setMinimumHeight(44)
        self.media_list.setMaximumHeight(76)
        self.media_list.currentRowChanged.connect(self._on_row_changed)
        root.addWidget(self.media_list)

        # Area scrollabile anteprima ad alta risoluzione
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(140)
        self.scroll.setStyleSheet("background: #0F172A; border: 1px solid #CBD5E1; border-radius: 8px;")
        self.image_label = QLabel("Nessuna foto acquisita.")
        self.image_label.setMinimumSize(1, 1)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("color: #94A3B8; padding: 12px;")
        self.scroll.setWidget(self.image_label)
        root.addWidget(self.scroll, 1)

        self.meta_label = QLabel("")
        self.meta_label.setStyleSheet("color: #64748B; font-size: 11.5px;")
        root.addWidget(self.meta_label)

    def set_media_items(self, items: list[dict[str, Any]], *, prefer_media_id: Optional[str] = None) -> None:
        """Aggiorna l'elenco delle foto visibili nel visualizzatore (`set_media_items`).

        Args:
            items (list[dict[str, Any]]): Elenco metadati media (documenti ospite + garanzia camera).
            prefer_media_id (Optional[str]): Eventuale ID media da selezionare subito.
        """
        self._media_items = list(items or [])
        self.media_list.blockSignals(True)
        self.media_list.clear()
        select_idx = 0
        for idx, m in enumerate(self._media_items):
            role = str(m.get("media_role") or "")
            label_base = _MEDIA_ROLE_LABELS.get(role, role)
            slot_prefix = f"[Ospite {m['slot_index']}] " if m.get("slot_index") else ""
            size_kb = max(1, int(m.get("file_size_bytes") or 0) // 1024)
            pms_tag = " · Allegata PMS" if m.get("pms_attachment_id") else ""
            item = QListWidgetItem(f"{slot_prefix}{label_base} ({size_kb} KB{pms_tag})")
            item.setData(Qt.ItemDataRole.UserRole, m.get("id"))
            self.media_list.addItem(item)
            if prefer_media_id and m.get("id") == prefer_media_id:
                select_idx = idx
        self.media_list.blockSignals(False)

        if self._media_items:
            self.media_list.setCurrentRow(select_idx)
            self._on_row_changed(select_idx)
        else:
            self._current_media_id = None
            self.btn_delete.setEnabled(False)
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Nessuna foto attiva su server per questa selezione.")
            self.meta_label.setText("")

    def clear_cache(self, media_id: Optional[str] = None) -> None:
        """Invalida la cache `QPixmap` per una singola foto o per tutte le foto (`clear_cache`).

        Args:
            media_id (Optional[str]): UUID media specifico o `None` per svuotare tutta la cache.
        """
        if media_id:
            self._pixmap_cache.pop(media_id, None)
        else:
            self._pixmap_cache.clear()

    def _on_row_changed(self, row: int) -> None:
        """Scarica (se necessario) e renderizza la foto selezionata nella lista (`_on_row_changed`).

        Args:
            row (int): Indice riga selezionata in `media_list`.
        """
        if row < 0 or row >= len(self._media_items):
            self._current_media_id = None
            self.btn_delete.setEnabled(False)
            return
        meta = self._media_items[row]
        mid = str(meta.get("id") or "")
        self._current_media_id = mid
        self._zoom_factor = 1.0
        self._rotation_deg = 0
        self.btn_delete.setEnabled(bool(mid))

        pix = self._pixmap_cache.get(mid)
        if pix is None:
            try:
                raw = self._client.download_media_bytes(mid)
                loaded = QPixmap()
                if loaded.loadFromData(raw):
                    pix = loaded
                    self._pixmap_cache[mid] = pix
            except Exception as exc:
                self.image_label.setPixmap(QPixmap())
                self.image_label.setText(f"Impossibile caricare immagine:\n{exc}")
                self.meta_label.setText("")
                return

        if pix is None or pix.isNull():
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Immagine non decodificabile.")
            return

        dims = f"{meta.get('width', 0)}×{meta.get('height', 0)} px"
        kb = max(1, int(meta.get("file_size_bytes") or 0) // 1024)
        self.meta_label.setText(f"ID: {mid[:8]} · {dims} · {kb} KB · {meta.get('mime_type', 'image/jpeg')}")
        self._render_current_pixmap()

    def _render_current_pixmap(self) -> None:
        """Applica rotazione e fattore zoom al `QPixmap` corrente (`_render_current_pixmap`)."""
        if not self._current_media_id:
            return
        pix = self._pixmap_cache.get(self._current_media_id)
        if pix is None or pix.isNull():
            return
        transformed = pix
        if self._rotation_deg % 360 != 0:
            transformed = pix.transformed(QTransform().rotate(self._rotation_deg), Qt.TransformationMode.SmoothTransformation)
        viewport_w = max(260, self.scroll.viewport().width() - 20)
        base_scale = min(1.0, viewport_w / max(1, transformed.width()))
        target_w = max(80, int(transformed.width() * base_scale * self._zoom_factor))
        scaled = transformed.scaledToWidth(target_w, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(scaled)

    def _adjust_zoom(self, mult: float) -> None:
        """Modifica il livello di ingrandimento entro limiti sicuri (`_adjust_zoom`).

        Args:
            mult (float): Moltiplicatore di zoom (es. `1.25` o `0.8`).
        """
        self._zoom_factor = max(0.4, min(4.0, self._zoom_factor * mult))
        self._render_current_pixmap()

    def _reset_view(self) -> None:
        """Ripristina zoom al 100% e rotazione a 0° (`_reset_view`)."""
        self._zoom_factor = 1.0
        self._rotation_deg = 0
        self._render_current_pixmap()

    def _rotate(self, delta_deg: int) -> None:
        """Ruota la foto corrente di `delta_deg` gradi (`_rotate`).

        Args:
            delta_deg (int): Delta angolare in gradi (`90` o `-90`).
        """
        self._rotation_deg = (self._rotation_deg + delta_deg) % 360
        self._render_current_pixmap()

    def _request_delete_current(self) -> None:
        """Notifica al dialogo genitore la richiesta esplicita di eliminazione manuale della foto corrente (`_request_delete_current`)."""
        if self._current_media_id and self._on_delete_media is not None:
            self._on_delete_media(self._current_media_id)
