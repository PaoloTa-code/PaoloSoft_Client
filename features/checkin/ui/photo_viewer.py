"""Widget PyQt6 visualizzatore foto documenti e garanzia con anteprima ampia, zoom fluido, pan e finestra ingrandita (`features/checkin/ui/photo_viewer.py`)."""
from __future__ import annotations

from typing import Any, Callable, Optional

from PyQt6.QtCore import QEvent, QPoint, Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QPixmap, QTransform
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import CheckinServicePort
from core.ui_ports import create_task_manager

_MEDIA_ROLE_LABELS: dict[str, str] = {
    "DOC_FRONT": "Documento — Fronte",
    "DOC_BACK": "Documento — Retro",
    "GUARANTEE_FRONT": "Carta Garanzia — Fronte",
    "GUARANTEE_BACK": "Carta Garanzia — Retro",
    "AUTH_FORM_SIGNED": "Modulo Autorizzazione Firmato",
}


class _ZoomPanImageScrollArea(QScrollArea):
    """Area scrollabile con trascinamento (pan) a mano libera, zoom con rotella e doppio clic per ingrandire (`_ZoomPanImageScrollArea`).

    Attributes:
        _on_wheel_zoom (Optional[Callable[[float], None]]): Callback invocata su zoom con rotella (`Ctrl+Rotella` o rotella senza scroll verticale).
        _on_double_click (Optional[Callable[[], None]]): Callback opzionale su doppio clic sull'immagine.
        _on_viewport_resized (Optional[Callable[[], None]]): Callback invocata al ridimensionamento del viewport.
        _panning (bool): Indica se è in corso un trascinamento con il tasto sinistro del mouse.
        _pan_start_pos (QPoint): Posizione iniziale globale del cursore durante il trascinamento.
        _pan_start_h (int): Valore iniziale della scrollbar orizzontale.
        _pan_start_v (int): Valore iniziale della scrollbar verticale.
    """

    def __init__(
        self,
        *,
        on_wheel_zoom: Optional[Callable[[float], None]] = None,
        on_double_click: Optional[Callable[[], None]] = None,
        on_viewport_resized: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza l'area immagine interattiva con supporto pan e zoom (`__init__`).

        Args:
            on_wheel_zoom (Optional[Callable[[float], None]]): Callback moltiplicatore zoom (`1.2` / `0.83`).
            on_double_click (Optional[Callable[[], None]]): Callback su doppio clic sull'anteprima.
            on_viewport_resized (Optional[Callable[[], None]]): Callback al cambio dimensioni del viewport.
            parent (Optional[QWidget]): Widget padre PyQt6.
        """
        super().__init__(parent)
        self._on_wheel_zoom = on_wheel_zoom
        self._on_double_click = on_double_click
        self._on_viewport_resized = on_viewport_resized
        self._panning: bool = False
        self._pan_start_pos = QPoint()
        self._pan_start_h: int = 0
        self._pan_start_v: int = 0
        self.setWidgetResizable(True)
        self.viewport().installEventFilter(self)
        self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)

    def eventFilter(self, watched: Any, event: Any) -> bool:
        """Intercetta resize, rotella zoom, doppio clic e trascinamento sul viewport (`eventFilter`).

        Args:
            watched (Any): Oggetto Qt osservato.
            event (Any): Evento Qt in ingresso.

        Returns:
            bool: `True` se l'evento è stato gestito interamente, `False` per propagarlo.
        """
        if watched is self.viewport() and event is not None:
            etype = event.type()
            if etype == QEvent.Type.Resize:
                if self._on_viewport_resized is not None:
                    self._on_viewport_resized()
            elif etype == QEvent.Type.MouseButtonDblClick:
                if event.button() == Qt.MouseButton.LeftButton and self._on_double_click is not None:
                    self._on_double_click()
                    return True
            elif etype == QEvent.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._panning = True
                    self._pan_start_pos = event.globalPosition().toPoint()
                    self._pan_start_h = self.horizontalScrollBar().value()
                    self._pan_start_v = self.verticalScrollBar().value()
                    self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                    return True
            elif etype == QEvent.Type.MouseMove and self._panning:
                delta = event.globalPosition().toPoint() - self._pan_start_pos
                self.horizontalScrollBar().setValue(self._pan_start_h - delta.x())
                self.verticalScrollBar().setValue(self._pan_start_v - delta.y())
                return True
            elif etype == QEvent.Type.MouseButtonRelease and self._panning:
                self._panning = False
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
                return True
            elif etype == QEvent.Type.Wheel and self._on_wheel_zoom is not None:
                mods = event.modifiers()
                vbar = self.verticalScrollBar()
                hbar = self.horizontalScrollBar()
                can_scroll = (vbar.maximum() > 0) or (hbar.maximum() > 0)
                if (mods & Qt.KeyboardModifier.ControlModifier) or not can_scroll:
                    angle = event.angleDelta().y()
                    if angle != 0:
                        self._on_wheel_zoom(1.2 if angle > 0 else (1.0 / 1.2))
                        return True
        return super().eventFilter(watched, event)


class FullscreenPhotoDialog(QDialog):
    """Finestra ingrandita (~92% schermo) per ispezionare in dettaglio documenti e caratteri piccoli con zoom, pan, rotazione e cambio facciata (`FullscreenPhotoDialog`).

    Attributes:
        _items (list[tuple[str, QPixmap, str]]): Elenco `(titolo, pixmap, metadati)` navigabile nella finestra.
        _index (int): Indice della foto attualmente visualizzata.
        _zoom_factor (float): Fattore di ingrandimento rispetto alla larghezza finestra (`1.0` = Adatta).
        _rotation_deg (int): Angolo di rotazione corrente (`0`, `90`, `180`, `270`).
    """

    def __init__(
        self,
        *,
        items: list[tuple[str, QPixmap, str]],
        initial_index: int = 0,
        initial_rotation: int = 0,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la finestra di ispezione documento ad alta leggibilità (`__init__`).

        Args:
            items (list[tuple[str, QPixmap, str]]): Foto disponibili come `(etichetta, pixmap, dettagli)`.
            initial_index (int): Indice della foto da mostrare all'apertura.
            initial_rotation (int): Rotazione iniziale in gradi ereditata dal pannello laterale.
            parent (Optional[QWidget]): Widget padre PyQt6.
        """
        super().__init__(parent)
        self._items = list(items)
        self._index = max(0, min(initial_index, max(0, len(self._items) - 1)))
        self._zoom_factor: float = 1.0
        self._rotation_deg: int = int(initial_rotation) % 360
        self._last_render_key: Optional[tuple[int, int, int, int]] = None

        self.setWindowTitle("PaoloSoft — Anteprima Documento Ingrandita")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(6)

        bar = QHBoxLayout()
        bar.setSpacing(6)

        self.btn_prev = QPushButton("◀ Precedente")
        self.btn_prev.clicked.connect(lambda: self._step_item(-1))
        self.btn_next = QPushButton("Successiva ▶")
        self.btn_next.clicked.connect(lambda: self._step_item(1))

        self.title_label = QLabel("")
        self.title_label.setStyleSheet("font-weight: 700; font-size: 13px; color: #0F172A; padding: 0 6px;")

        self.btn_zoom_out = QPushButton("−")
        self.btn_zoom_out.setFixedWidth(36)
        self.btn_zoom_out.setToolTip("Riduci zoom")
        self.btn_zoom_out.clicked.connect(lambda: self._adjust_zoom(0.8))

        self.btn_zoom_fit = QPushButton("Adatta")
        self.btn_zoom_fit.setToolTip("Adatta alla finestra")
        self.btn_zoom_fit.clicked.connect(self._reset_view)

        self.btn_zoom_150 = QPushButton("150%")
        self.btn_zoom_150.setToolTip("Ingrandisci al 150% per leggere caratteri piccoli")
        self.btn_zoom_150.clicked.connect(lambda: self._set_zoom(1.5))

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setFixedWidth(36)
        self.btn_zoom_in.setToolTip("Aumenta zoom")
        self.btn_zoom_in.clicked.connect(lambda: self._adjust_zoom(1.25))

        self.btn_rot_l = QPushButton("↺ 90°")
        self.btn_rot_l.clicked.connect(lambda: self._rotate(-90))

        self.btn_rot_r = QPushButton("↻ 90°")
        self.btn_rot_r.clicked.connect(lambda: self._rotate(90))

        self.btn_close = QPushButton("Chiudi (Esc)")
        self.btn_close.setStyleSheet("font-weight: 600; padding: 4px 12px;")
        self.btn_close.clicked.connect(self.accept)

        for w in (
            self.btn_prev,
            self.btn_next,
            self.title_label,
        ):
            bar.addWidget(w)
        bar.addStretch()
        for w in (
            self.btn_zoom_out,
            self.btn_zoom_fit,
            self.btn_zoom_150,
            self.btn_zoom_in,
            self.btn_rot_l,
            self.btn_rot_r,
            self.btn_close,
        ):
            bar.addWidget(w)
        root.addLayout(bar)

        self.scroll = _ZoomPanImageScrollArea(
            on_wheel_zoom=self._adjust_zoom,
            on_viewport_resized=self._render_current,
        )
        self.scroll.setStyleSheet("background: #0F172A; border: 1px solid #CBD5E1; border-radius: 8px;")
        self.image_label = QLabel()
        self.image_label.setMinimumSize(1, 1)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.image_label)
        root.addWidget(self.scroll, 1)

        self.meta_label = QLabel("")
        self.meta_label.setStyleSheet("color: #475569; font-size: 12px;")
        root.addWidget(self.meta_label)

        self._apply_large_geometry(parent)
        self._update_controls_and_render()

    def _apply_large_geometry(self, parent: Optional[QWidget] = None) -> None:
        """Ridimensiona la finestra ingrandita a circa il 92% del monitor attivo (`_apply_large_geometry`).

        Args:
            parent (Optional[QWidget]): Eventuale finestra genitore da cui ricavare lo schermo.
        """
        screen = None
        if parent is not None:
            try:
                screen = parent.screen()
            except Exception:
                screen = None
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = max(860, int(avail.width() * 0.92))
            h = max(600, int(avail.height() * 0.90))
            self.resize(w, h)
            self.move(
                avail.x() + max(0, (avail.width() - w) // 2),
                avail.y() + max(0, (avail.height() - h) // 2),
            )
        else:
            self.resize(1400, 880)

    def showEvent(self, event: Any) -> None:
        """Ri-renderizza la foto a risoluzione piena subito dopo la visualizzazione iniziale (`showEvent`).

        Args:
            event (Any): Evento Qt `QShowEvent`.
        """
        super().showEvent(event)
        QTimer.singleShot(0, self._render_current)

    def _step_item(self, delta: int) -> None:
        """Passa alla foto precedente o successiva (es. Fronte ↔ Retro) (`_step_item`).

        Args:
            delta (int): Spostamento di indice (`-1` o `+1`).
        """
        if len(self._items) <= 1:
            return
        self._index = (self._index + delta) % len(self._items)
        self._zoom_factor = 1.0
        self._rotation_deg = 0
        self._update_controls_and_render()

    def _set_zoom(self, factor: float) -> None:
        """Imposta un fattore di zoom esplicito (`_set_zoom`).

        Args:
            factor (float): Nuovo moltiplicatore zoom (`1.0` = adatta alla finestra).
        """
        self._zoom_factor = max(0.4, min(6.0, float(factor)))
        self._render_current()

    def _adjust_zoom(self, mult: float) -> None:
        """Modifica il livello di ingrandimento entro `[0.4x, 6.0x]` (`_adjust_zoom`).

        Args:
            mult (float): Moltiplicatore di zoom.
        """
        self._zoom_factor = max(0.4, min(6.0, self._zoom_factor * mult))
        self._render_current()

    def _reset_view(self) -> None:
        """Ripristina l'adattamento automatico e la rotazione a 0° (`_reset_view`)."""
        self._zoom_factor = 1.0
        self._rotation_deg = 0
        self._render_current()

    def _rotate(self, delta_deg: int) -> None:
        """Ruota l'immagine di `delta_deg` gradi (`_rotate`).

        Args:
            delta_deg (int): Delta angolare in gradi (`90` o `-90`).
        """
        self._rotation_deg = (self._rotation_deg + delta_deg) % 360
        self._render_current()

    def _update_controls_and_render(self) -> None:
        """Aggiorna etichette, pulsanti di navigazione e rendering corrente (`_update_controls_and_render`)."""
        has_multi = len(self._items) > 1
        self.btn_prev.setVisible(has_multi)
        self.btn_next.setVisible(has_multi)
        if not self._items:
            self.title_label.setText("Nessuna foto disponibile")
            self.meta_label.setText("")
            return
        title, _pix, meta = self._items[self._index]
        counter = f" ({self._index + 1}/{len(self._items)})" if has_multi else ""
        self.title_label.setText(f"{title}{counter}")
        self.meta_label.setText(f"{meta}  ·  Trascina per spostare · Ctrl+Rotella per zoom · Esc per chiudere")
        self._render_current()

    def _render_current(self) -> None:
        """Ridimensiona in alta qualità il `QPixmap` corrente rispetto al viewport ingrandito (`_render_current`)."""
        if not self._items:
            return
        _title, pix, _meta = self._items[self._index]
        if pix is None or pix.isNull():
            return
        transformed = pix
        if self._rotation_deg % 360 != 0:
            transformed = pix.transformed(QTransform().rotate(self._rotation_deg), Qt.TransformationMode.SmoothTransformation)
        vp = self.scroll.viewport()
        vp_w = max(500, vp.width() - 16)
        vp_h = max(360, vp.height() - 16)
        # Fit iniziale che sfrutta tutta l'area disponibile senza uscire dai margini
        scale_w = vp_w / max(1, transformed.width())
        scale_h = vp_h / max(1, transformed.height())
        fit_scale = min(scale_w, scale_h, 2.5)
        target_w = max(120, int(transformed.width() * fit_scale * self._zoom_factor))
        zoom_pct = int(round(self._zoom_factor * 100))
        if (
            self._last_render_key is not None
            and self._last_render_key[0] == self._index
            and self._last_render_key[1] == (self._rotation_deg % 360)
            and self._last_render_key[2] == zoom_pct
            and abs(self._last_render_key[3] - target_w) <= 22
        ):
            return
        self._last_render_key = (self._index, self._rotation_deg % 360, zoom_pct, target_w)
        scaled = transformed.scaledToWidth(target_w, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(scaled)
        self.btn_zoom_fit.setText("Adatta" if abs(self._zoom_factor - 1.0) < 0.03 else f"{zoom_pct}%")


class CheckinPhotoViewerWidget(QWidget):
    """Visualizzatore affiancato ad alta leggibilità per ispezionare, zoomare, ruotare, ingrandire o eliminare manualmente le foto acquisite (`CheckinPhotoViewerWidget`).

    Attributes:
        _client (CheckinServicePort): Client HTTP per il download autenticato dei media.
        _on_delete_media (Optional[Callable[[str], None]]): Callback invocata quando l'operatore elimina una foto.
        _media_items (list[dict[str, Any]]): Metadati delle foto attualmente caricate.
        _pixmap_cache (dict[str, QPixmap]): Cache in memoria dei `QPixmap` scaricati per `media_id`.
        _current_media_id (Optional[str]): ID della foto attualmente visualizzata.
        _zoom_factor (float): Fattore di ingrandimento corrente (`1.0` = adatta alla larghezza pannello).
        _rotation_deg (int): Angolo di rotazione corrente in gradi (`0`, `90`, `180`, `270`).
    """

    _run_async: bool = True

    def __init__(
        self,
        *,
        client: CheckinServicePort,
        on_delete_media: Optional[Callable[[str], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il visualizzatore foto con barra strumenti zoom/rotazione/ingrandimento ed elenco compatto miniature (`__init__`).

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
        self._last_render_key: Optional[tuple[str, int, int, int]] = None
        try:
            self._tasks = create_task_manager(self)
        except Exception:
            self._tasks = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(5)

        # Toolbar azioni immagine
        bar = QHBoxLayout()
        bar.setSpacing(4)
        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_out.setToolTip("Riduci zoom")
        self.btn_zoom_out.setFixedWidth(32)
        self.btn_zoom_out.clicked.connect(lambda: self._adjust_zoom(0.8))

        self.btn_zoom_fit = QPushButton("Adatta")
        self.btn_zoom_fit.setToolTip("Adatta alla larghezza del pannello (reset zoom/rotazione)")
        self.btn_zoom_fit.clicked.connect(self._reset_view)

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setToolTip("Aumenta zoom (fino al 600% · anche Ctrl+Rotella)")
        self.btn_zoom_in.setFixedWidth(32)
        self.btn_zoom_in.clicked.connect(lambda: self._adjust_zoom(1.25))

        self.btn_rot_l = QPushButton("↺ 90°")
        self.btn_rot_l.clicked.connect(lambda: self._rotate(-90))

        self.btn_rot_r = QPushButton("↻ 90°")
        self.btn_rot_r.clicked.connect(lambda: self._rotate(90))

        self.btn_fullscreen = QPushButton("⛶ Ingrandisci")
        self.btn_fullscreen.setToolTip("Apri il documento in una finestra grande quasi a schermo intero (anche doppio clic sulla foto)")
        self.btn_fullscreen.setStyleSheet(
            "background: #1E3A8A; color: #FFFFFF; font-weight: 700; padding: 3px 9px; border-radius: 5px;"
        )
        self.btn_fullscreen.setEnabled(False)
        self.btn_fullscreen.clicked.connect(self.open_fullscreen_viewer)

        self.btn_delete = QPushButton("Elimina foto")
        self.btn_delete.setStyleSheet("color: #B91C1C; font-weight: 600;")
        self.btn_delete.setEnabled(False)
        self.btn_delete.clicked.connect(self._request_delete_current)

        for w in (
            self.btn_zoom_out,
            self.btn_zoom_fit,
            self.btn_zoom_in,
            self.btn_rot_l,
            self.btn_rot_r,
            self.btn_fullscreen,
        ):
            bar.addWidget(w)
        bar.addStretch()
        bar.addWidget(self.btn_delete)
        root.addLayout(bar)

        # Lista compatta foto disponibili per la camera / ospite (lascia massimo spazio verticale all'anteprima)
        self.media_list = QListWidget()
        self.media_list.setMinimumHeight(28)
        self.media_list.setMaximumHeight(56)
        self.media_list.currentRowChanged.connect(self._on_row_changed)
        root.addWidget(self.media_list)

        # Area scrollabile anteprima ad alta risoluzione con auto-resize live, pan e doppio clic
        self.scroll = _ZoomPanImageScrollArea(
            on_wheel_zoom=self._adjust_zoom,
            on_double_click=self.open_fullscreen_viewer,
            on_viewport_resized=self._render_current_pixmap,
        )
        self.scroll.setMinimumHeight(260)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.scroll.setStyleSheet("background: #0F172A; border: 1px solid #CBD5E1; border-radius: 8px;")
        self.image_label = QLabel("Nessuna foto acquisita.")
        self.image_label.setMinimumSize(1, 1)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("color: #94A3B8; padding: 8px;")
        self.scroll.setWidget(self.image_label)
        root.addWidget(self.scroll, 1)

        self.meta_label = QLabel("")
        self.meta_label.setStyleSheet("color: #64748B; font-size: 11.5px;")
        root.addWidget(self.meta_label)

    def showEvent(self, event: Any) -> None:
        """Ri-adatta subito l'immagine alla reale larghezza del pannello appena il widget diventa visibile (`showEvent`).

        Args:
            event (Any): Evento Qt `QShowEvent`.
        """
        super().showEvent(event)
        QTimer.singleShot(0, self._render_current_pixmap)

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

        # Altezza lista compatta proporzionata al numero di foto (1 foto = 30px, 2+ = 56px)
        self.media_list.setMaximumHeight(30 if len(self._media_items) <= 1 else 56)

        if self._media_items:
            self.media_list.setCurrentRow(select_idx)
            self._on_row_changed(select_idx)
        else:
            self._current_media_id = None
            self.btn_delete.setEnabled(False)
            self.btn_fullscreen.setEnabled(False)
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

    def _load_pixmap_for_media(self, media_id: str) -> Optional[QPixmap]:
        """Recupera dalla cache o scarica dal Server il `QPixmap` associato a `media_id` (`_load_pixmap_for_media`).

        Args:
            media_id (str): Identificativo univoco del media sul Server.

        Returns:
            Optional[QPixmap]: Immagine caricata oppure `None` se non disponibile.
        """
        pix = self._pixmap_cache.get(media_id)
        if pix is not None and not pix.isNull():
            return pix
        raw = self._client.download_media_bytes(media_id)
        loaded = QPixmap()
        if loaded.loadFromData(raw):
            self._pixmap_cache[media_id] = loaded
            return loaded
        return None

    def _format_media_title(self, meta: dict[str, Any]) -> str:
        """Compone l'etichetta leggibile di una foto per barra titolo e lista (`_format_media_title`).

        Args:
            meta (dict[str, Any]): Dizionario metadati del media.

        Returns:
            str: Etichetta leggibile (es. `'[Ospite 2] Documento — Retro'`).
        """
        role = str(meta.get("media_role") or "")
        label_base = _MEDIA_ROLE_LABELS.get(role, role)
        slot_prefix = f"[Ospite {meta['slot_index']}] " if meta.get("slot_index") else ""
        return f"{slot_prefix}{label_base}"

    def _format_media_meta(self, meta: dict[str, Any]) -> str:
        """Compone la riga metadati tecnica della foto corrente (`_format_media_meta`).

        Args:
            meta (dict[str, Any]): Dizionario metadati del media.

        Returns:
            str: Stringa informativa (ID breve, dimensioni pixel, KB, MIME).
        """
        mid = str(meta.get("id") or "")
        dims = f"{meta.get('width', 0)}×{meta.get('height', 0)} px"
        kb = max(1, int(meta.get("file_size_bytes") or 0) // 1024)
        return f"ID: {mid[:8]} · {dims} · {kb} KB · {meta.get('mime_type', 'image/jpeg')}"

    def shutdown_tasks(self) -> None:
        """Arresta senza blocco eventuali download immagine in corso in background (`shutdown_tasks`)."""
        if self._tasks is not None:
            self._tasks.shutdown()

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        """Arresta i task di download immagine alla chiusura del widget (`closeEvent`).

        Args:
            event (Any): Evento Qt `QCloseEvent`.
        """
        self.shutdown_tasks()
        super().closeEvent(event)

    def _on_row_changed(self, row: int) -> None:
        """Scarica (in background se non in cache) e renderizza la foto selezionata nella lista (`_on_row_changed`).

        Args:
            row (int): Indice riga selezionata in `media_list`.
        """
        if row < 0 or row >= len(self._media_items):
            self._current_media_id = None
            self.btn_delete.setEnabled(False)
            self.btn_fullscreen.setEnabled(False)
            return
        meta = self._media_items[row]
        mid = str(meta.get("id") or "")
        self._current_media_id = mid
        self._zoom_factor = 1.0
        self._rotation_deg = 0
        self.btn_delete.setEnabled(bool(mid))

        if not mid:
            self.btn_fullscreen.setEnabled(False)
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Immagine non decodificabile.")
            return

        cached = self._pixmap_cache.get(mid)
        if cached is not None and not cached.isNull():
            self._apply_loaded_pixmap(mid, cached, meta)
            return

        if not self._run_async or self._tasks is None:
            try:
                pix = self._load_pixmap_for_media(mid)
            except Exception as exc:
                self._apply_load_error(mid, exc)
                return
            self._apply_loaded_pixmap(mid, pix, meta)
            return

        self.btn_fullscreen.setEnabled(False)
        self.image_label.setPixmap(QPixmap())
        self.image_label.setText("Caricamento foto dal Server...")
        self.meta_label.setText(self._format_media_meta(meta))
        meta_copy = dict(meta)

        def _fetch(media_id: str = mid) -> tuple[bool, str, Any]:
            """Scarica i byte grezzi della foto nel worker thread (`_fetch`).

            Args:
                media_id (str): UUID del media da scaricare.

            Returns:
                tuple[bool, str, Any]: Tupla `(ok, media_id, raw_bytes)`.
            """
            return True, media_id, self._client.download_media_bytes(media_id)

        self._tasks.start(
            "download_media",
            _fetch,
            on_result=lambda res, m=meta_copy: self._on_media_downloaded(res, m),
            error_fallback=lambda exc, media_id=mid: (False, media_id, exc),
            replace_existing=True,
        )

    def _on_media_downloaded(self, result: tuple[bool, str, Any], meta: dict[str, Any]) -> None:
        """Decodifica nel thread UI il `QPixmap` ricevuto dal worker e aggiorna l'anteprima se ancora selezionata (`_on_media_downloaded`).

        Args:
            result (tuple[bool, str, Any]): Risultato `(ok, media_id, payload)` del worker.
            meta (dict[str, Any]): Metadati associati al media richiesto.
        """
        ok, mid, payload = result
        if not ok:
            self._apply_load_error(mid, payload)
            return
        loaded = QPixmap()
        pix = loaded if (isinstance(payload, (bytes, bytearray)) and loaded.loadFromData(bytes(payload))) else None
        if pix is not None and not pix.isNull():
            self._pixmap_cache[mid] = pix
        self._apply_loaded_pixmap(mid, pix, meta)

    def _apply_load_error(self, mid: str, exc: Any) -> None:
        """Mostra lo stato di errore caricamento immagine se `mid` è ancora il media selezionato (`_apply_load_error`).

        Args:
            mid (str): Identificativo del media fallito.
            exc (Any): Eccezione o descrizione errore.
        """
        if mid != self._current_media_id:
            return
        self.btn_fullscreen.setEnabled(False)
        self.image_label.setPixmap(QPixmap())
        self.image_label.setText(f"Impossibile caricare immagine:\n{exc}")
        self.meta_label.setText("")

    def _apply_loaded_pixmap(self, mid: str, pix: Optional[QPixmap], meta: dict[str, Any]) -> None:
        """Applica il `QPixmap` decodificato alla vista solo se corrisponde ancora al media selezionato (`_apply_loaded_pixmap`).

        Args:
            mid (str): Identificativo del media caricato.
            pix (Optional[QPixmap]): Immagine decodificata o `None`.
            meta (dict[str, Any]): Metadati descrittivi del media.
        """
        if mid != self._current_media_id:
            return
        if pix is None or pix.isNull():
            self.btn_fullscreen.setEnabled(False)
            self.image_label.setPixmap(QPixmap())
            self.image_label.setText("Immagine non decodificabile.")
            return
        self.btn_fullscreen.setEnabled(True)
        self.meta_label.setText(f"{self._format_media_meta(meta)}  ·  Doppio clic per ingrandire · Ctrl+Rotella zoom")
        self._render_current_pixmap()

    def _render_current_pixmap(self) -> None:
        """Applica rotazione e fattore zoom al `QPixmap` corrente adattandolo all'intera larghezza del pannello (`_render_current_pixmap`)."""
        if not self._current_media_id:
            return
        pix = self._pixmap_cache.get(self._current_media_id)
        if pix is None or pix.isNull():
            return
        transformed = pix
        if self._rotation_deg % 360 != 0:
            transformed = pix.transformed(QTransform().rotate(self._rotation_deg), Qt.TransformationMode.SmoothTransformation)
        # Sfrutta l'intera larghezza reale del pannello (evitando il vecchio blocco fisso a 260px!)
        viewport_w = max(360, self.scroll.viewport().width() - 14)
        base_scale = min(2.0, viewport_w / max(1, transformed.width()))
        target_w = max(120, int(transformed.width() * base_scale * self._zoom_factor))
        zoom_pct = int(round(self._zoom_factor * 100))
        if (
            self._last_render_key is not None
            and self._last_render_key[0] == self._current_media_id
            and self._last_render_key[1] == (self._rotation_deg % 360)
            and self._last_render_key[2] == zoom_pct
            and abs(self._last_render_key[3] - target_w) <= 22
        ):
            return
        self._last_render_key = (self._current_media_id, self._rotation_deg % 360, zoom_pct, target_w)
        scaled = transformed.scaledToWidth(target_w, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(scaled)
        self.btn_zoom_fit.setText("Adatta" if abs(self._zoom_factor - 1.0) < 0.03 else f"{zoom_pct}%")

    def build_fullscreen_dialog(self) -> Optional[FullscreenPhotoDialog]:
        """Costruisce la finestra `FullscreenPhotoDialog` con tutte le foto della selezione corrente (`build_fullscreen_dialog`).

        Returns:
            Optional[FullscreenPhotoDialog]: Istanza del dialogo pronto all'apertura oppure `None` se non vi sono foto valide.
        """
        if not self._current_media_id or not self._media_items:
            return None
        dialog_items: list[tuple[str, QPixmap, str]] = []
        initial_idx = 0
        for meta in self._media_items:
            mid = str(meta.get("id") or "")
            if not mid:
                continue
            try:
                pix = self._load_pixmap_for_media(mid)
            except Exception:
                pix = None
            if pix is None or pix.isNull():
                continue
            if mid == self._current_media_id:
                initial_idx = len(dialog_items)
            dialog_items.append((self._format_media_title(meta), pix, self._format_media_meta(meta)))
        if not dialog_items:
            return None
        return FullscreenPhotoDialog(
            items=dialog_items,
            initial_index=initial_idx,
            initial_rotation=self._rotation_deg,
            parent=self.window(),
        )

    def open_fullscreen_viewer(self) -> None:
        """Apre la foto corrente (con navigazione Fronte/Retro) nella finestra grande di ispezione (`open_fullscreen_viewer`)."""
        dlg = self.build_fullscreen_dialog()
        if dlg is not None:
            dlg.exec()

    def _adjust_zoom(self, mult: float) -> None:
        """Modifica il livello di ingrandimento entro `[0.4x, 6.0x]` (`_adjust_zoom`).

        Args:
            mult (float): Moltiplicatore di zoom (es. `1.25` o `0.8`).
        """
        self._zoom_factor = max(0.4, min(6.0, self._zoom_factor * mult))
        self._render_current_pixmap()

    def _reset_view(self) -> None:
        """Ripristina adattamento automatico (`1.0x`) e rotazione a 0° (`_reset_view`)."""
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
