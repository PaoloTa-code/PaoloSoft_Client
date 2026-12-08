"""Dialogo PyQt6 per associare e gestire più iPad e smartphone al Server Check-in via QR Code (`features/checkin/ui/pairing_dialog.py`)."""
from __future__ import annotations

from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import CheckinServicePort, get_checkin_service_client
from core.ui_ports import create_task_manager
from features.checkin.ui.qr_encoder import encode_qr_matrix


def render_qr_pixmap(text: str, *, pixel_size: int = 240) -> QPixmap:
    """Renderizza una stringa in `QPixmap` QR Code nitido ad alto contrasto (`render_qr_pixmap`).

    Args:
        text (str): URL o testo da codificare.
        pixel_size (int): Lato target dell'immagine finale in pixel.

    Returns:
        QPixmap: Immagine QR pronta per essere mostrata in una `QLabel`.
    """
    matrix = encode_qr_matrix(text, quiet_zone=4)
    dim = len(matrix)
    img = QImage(dim, dim, QImage.Format.Format_RGB32)
    black = QColor("#0F172A").rgb()
    white = QColor("#FFFFFF").rgb()
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            img.setPixel(c, r, black if dark else white)
    pix = QPixmap.fromImage(img)
    return pix.scaled(
        pixel_size,
        pixel_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


class SmartphonePairingDialog(QDialog):
    """Finestra modale per associare più iPad/smartphone via QR Code, rinominarli e revocarli singolarmente (`SmartphonePairingDialog`).

    Attributes:
        _client (CheckinServicePort): Client HTTP verso il Server Unificato.
        _remaining_sec (int): Secondi residui di validità del codice OTP corrente.
        _countdown_timer (QTimer): Timer per il conto alla rovescia del QR monouso.
        _devices_poll_timer (QTimer): Timer di aggiornamento live della tabella dispositivi associati.
        _devices (list[dict[str, Any]]): Elenco dispositivi associati caricati dal Server.
        status_label (QLabel): Etichetta con stato runtime AI GPU Ollama.
        device_label_edit (QLineEdit): Nome suggerito per il prossimo iPad/dispositivo da associare.
        qr_label (QLabel): Anteprima grafica del QR Code scansionabile.
        code_label (QLabel): Codice alfanumerico monouso leggibile ad occhio nudo.
        url_edit (QLineEdit): URL completo di pairing copiabile.
        pwa_url_label (QLabel): URL diretto `/checkin` da aggiungere alla Home dell'iPad/iPhone.
        ttl_label (QLabel): Etichetta scadenza del codice corrente.
        devices_table (QTableWidget): Tabella dei dispositivi attualmente associati sul Server.
    """

    _run_async: bool = True

    def __init__(
        self,
        *,
        client: Optional[CheckinServicePort] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il dialogo multi-dispositivo e genera subito il primo QR Code (`__init__`).

        Args:
            client (Optional[CheckinServicePort]): Client HTTP opzionale (se omesso creato tramite port esagonale).
            parent (Optional[QWidget]): Widget padre PyQt6 opzionale.
        """
        super().__init__(parent)
        self._client = client or get_checkin_service_client()
        self._remaining_sec = 0
        self._devices: list[dict[str, Any]] = []

        self.setWindowTitle("Associa & Gestisci iPad / Smartphone — Check-in Mobile")
        self.setMinimumSize(920, 560)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel("Associa e Gestisci più iPad / Smartphone in Reception")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #0F2942;")
        root.addWidget(title)

        desc = QLabel(
            "Ogni iPad associato riceve un'identità univoca e può operare in parallelo su camere diverse senza "
            "conflitti. Assegna un nome al dispositivo, genera il QR Code e inquadralo con la Fotocamera dell'iPad."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #475569; font-size: 12.5px;")
        root.addWidget(desc)

        self.status_label = QLabel("Verifica stato AI locale su Server...")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "padding: 8px 10px; border-radius: 8px; background: #F1F5F9; color: #334155; font-weight: 600;"
        )
        root.addWidget(self.status_label)

        panes = QHBoxLayout()
        panes.setSpacing(16)

        # ---- Pannello Sinistro: Generazione QR per nuovo iPad ----
        left_col = QVBoxLayout()
        left_col.setSpacing(10)

        lbl_row = QHBoxLayout()
        lbl_row.addWidget(QLabel("Nome dispositivo:"))
        self.device_label_edit = QLineEdit()
        self.device_label_edit.setPlaceholderText("Es. iPad Bancone 1")
        self.device_label_edit.setMaxLength(64)
        lbl_row.addWidget(self.device_label_edit, 1)
        left_col.addLayout(lbl_row)

        qr_frame = QFrame()
        qr_frame.setStyleSheet("QFrame { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 12px; }")
        qr_layout = QVBoxLayout(qr_frame)
        qr_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_layout.setContentsMargins(14, 14, 14, 14)
        qr_layout.setSpacing(8)

        self.qr_label = QLabel("Generazione QR...")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setMinimumSize(220, 220)
        qr_layout.addWidget(self.qr_label)

        self.code_label = QLabel("---- ----")
        self.code_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.code_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.code_label.setStyleSheet(
            "font-size: 22px; font-weight: 800; letter-spacing: 3px; color: #0F2942;"
        )
        qr_layout.addWidget(self.code_label)

        self.ttl_label = QLabel("")
        self.ttl_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ttl_label.setStyleSheet("color: #64748B; font-size: 12px;")
        qr_layout.addWidget(self.ttl_label)
        left_col.addWidget(qr_frame)

        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setReadOnly(True)
        self.url_edit.setPlaceholderText("URL pairing QR...")
        url_row.addWidget(self.url_edit, 1)

        btn_copy = QPushButton("Copia Link")
        btn_copy.clicked.connect(self._copy_url)
        url_row.addWidget(btn_copy)
        left_col.addLayout(url_row)

        self.pwa_url_label = QLabel("")
        self.pwa_url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.pwa_url_label.setWordWrap(True)
        self.pwa_url_label.setStyleSheet("color: #475569; font-size: 11.5px;")
        left_col.addWidget(self.pwa_url_label)

        btn_regen = QPushButton("Genera QR per questo iPad")
        btn_regen.setStyleSheet(
            "background: #0F2942; color: white; font-weight: 600; padding: 7px 14px; border-radius: 6px;"
        )
        btn_regen.clicked.connect(self.refresh_pairing)
        left_col.addWidget(btn_regen)
        panes.addLayout(left_col, 4)

        # ---- Pannello Destro: Tabella Dispositivi Associati ----
        right_col = QVBoxLayout()
        right_col.setSpacing(8)

        right_hdr = QHBoxLayout()
        right_title = QLabel("Dispositivi Associati")
        right_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F2942;")
        right_hdr.addWidget(right_title)
        right_hdr.addStretch()
        self.btn_refresh_devices = QPushButton("Aggiorna")
        self.btn_refresh_devices.clicked.connect(self.refresh_devices)
        right_hdr.addWidget(self.btn_refresh_devices)
        right_col.addLayout(right_hdr)

        self.devices_table = QTableWidget(0, 4)
        self.devices_table.setHorizontalHeaderLabels(
            ["Nome", "Piattaforma", "Camera attiva", "Ultimo accesso"]
        )
        self.devices_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.devices_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.devices_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.devices_table.verticalHeader().setVisible(False)
        hdr = self.devices_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        right_col.addWidget(self.devices_table, 1)

        dev_actions = QHBoxLayout()
        self.btn_rename_device = QPushButton("Rinomina")
        self.btn_rename_device.clicked.connect(self._on_rename_device)
        dev_actions.addWidget(self.btn_rename_device)

        self.btn_revoke_device = QPushButton("Revoca / Disconnetti")
        self.btn_revoke_device.setStyleSheet("color: #B91C1C; font-weight: 600;")
        self.btn_revoke_device.clicked.connect(self._on_revoke_device)
        dev_actions.addWidget(self.btn_revoke_device)
        dev_actions.addStretch()
        right_col.addLayout(dev_actions)
        panes.addLayout(right_col, 6)

        root.addLayout(panes, 1)

        footer_row = QHBoxLayout()
        footer_row.addStretch()
        btn_close = QPushButton("Chiudi")
        btn_close.clicked.connect(self.accept)
        footer_row.addWidget(btn_close)
        root.addLayout(footer_row)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._on_tick)

        self._devices_poll_timer = QTimer(self)
        self._devices_poll_timer.setInterval(4000)
        self._devices_poll_timer.timeout.connect(self.refresh_devices)

        try:
            self._tasks = create_task_manager(self)
        except Exception:
            self._tasks = None

        self.refresh_devices()
        self._suggest_next_device_label()
        self.refresh_pairing()
        self._devices_poll_timer.start()

    def _run_bg(
        self,
        key: str,
        fn: Callable[[], Any],
        on_ok: Callable[[Any], None],
        *,
        on_err: Optional[Callable[[Exception], None]] = None,
        replace_existing: bool = True,
        skip_if_running: bool = False,
    ) -> None:
        """Esegue `fn` in background via `TaskManager` (o in modo sincrono se `_run_async=False`) (`_run_bg`).

        Args:
            key (str): Chiave identificativa del task.
            fn (Callable[[], Any]): Funzione bloccante HTTP da eseguire.
            on_ok (Callable[[Any], None]): Callback eseguita sul thread UI in caso di successo.
            on_err (Optional[Callable[[Exception], None]]): Callback eseguita sul thread UI in caso di errore.
            replace_existing (bool): Se `True`, sostituisce un task precedente con la stessa chiave.
            skip_if_running (bool): Se `True`, salta la chiamata quando `key` è già in esecuzione.
        """
        if not self._run_async or self._tasks is None:
            try:
                res = fn()
            except Exception as exc:
                if on_err is not None:
                    on_err(exc)
                return
            on_ok(res)
            return

        if skip_if_running and self._tasks.is_running(key):
            return

        def _dispatch(outcome: tuple[bool, Any]) -> None:
            ok, payload = outcome
            if ok:
                on_ok(payload)
            elif on_err is not None:
                on_err(payload)

        self._tasks.start(
            key,
            lambda: (True, fn()),
            on_result=_dispatch,
            error_fallback=lambda exc: (False, exc),
            replace_existing=replace_existing,
        )

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        """Arresta i timer periodici e i task HTTP alla chiusura della finestra (`closeEvent`).

        Args:
            event (Any): Evento di chiusura Qt.
        """
        self._countdown_timer.stop()
        self._devices_poll_timer.stop()
        if self._tasks is not None:
            self._tasks.shutdown()
        super().closeEvent(event)

    def _suggest_next_device_label(self) -> None:
        """Popola un nome progressivo libero (`iPad 1`, `iPad 2`, ...) se il campo è vuoto (`_suggest_next_device_label`)."""
        if self.device_label_edit.text().strip():
            return
        existing = {str(d.get("label") or "").strip().lower() for d in self._devices}
        idx = 1
        while f"ipad {idx}" in existing:
            idx += 1
        self.device_label_edit.setText(f"iPad {idx}")

    def refresh_devices(self) -> None:
        """Carica dal Server (in background) la lista aggiornata dei dispositivi associati e delle camere attive (`refresh_devices`)."""
        if not hasattr(self._client, "list_devices"):
            return
        selected_id = self._selected_device_id()

        def _apply(devices: list[dict[str, Any]]) -> None:
            self._devices = list(devices)
            self.devices_table.setRowCount(len(self._devices))
            row_to_select = -1
            for row_idx, dev in enumerate(self._devices):
                dev_id = str(dev.get("device_id") or "")
                if selected_id and dev_id == selected_id:
                    row_to_select = row_idx
                label_item = QTableWidgetItem(str(dev.get("label") or "iPad"))
                label_item.setData(Qt.ItemDataRole.UserRole, dev_id)
                plat_item = QTableWidgetItem(str(dev.get("platform") or "-"))

                lease = dev.get("active_lease")
                if isinstance(lease, dict):
                    room_num = str(lease.get("room_number") or "?")
                    mode_lbl = "In firma" if lease.get("mode") == "GUEST_SIGNING" else "In uso"
                    lease_txt = f"Cam. {room_num} ({mode_lbl})"
                else:
                    lease_txt = "Libero"
                lease_item = QTableWidgetItem(lease_txt)

                last_seen = str(dev.get("last_seen_at") or "")
                if len(last_seen) >= 19 and "T" in last_seen:
                    last_seen = last_seen[11:19]
                seen_item = QTableWidgetItem(last_seen or "-")

                self.devices_table.setItem(row_idx, 0, label_item)
                self.devices_table.setItem(row_idx, 1, plat_item)
                self.devices_table.setItem(row_idx, 2, lease_item)
                self.devices_table.setItem(row_idx, 3, seen_item)
            if row_to_select >= 0:
                self.devices_table.selectRow(row_to_select)
            self._suggest_next_device_label()

        self._run_bg(
            "devices_list",
            lambda: list(self._client.list_devices()),
            _apply,
            skip_if_running=True,
            replace_existing=False,
        )

    def _selected_device_id(self) -> Optional[str]:
        """Restituisce il `device_id` della riga selezionata nella tabella dispositivi (`_selected_device_id`).

        Returns:
            Optional[str]: ID del dispositivo selezionato oppure `None`.
        """
        row = self.devices_table.currentRow()
        if row < 0:
            return None
        item = self.devices_table.item(row, 0)
        if item is None:
            return None
        val = item.data(Qt.ItemDataRole.UserRole)
        return str(val) if val else None

    def _on_rename_device(self) -> None:
        """Gestisce la rinomina del dispositivo selezionato nella tabella (`_on_rename_device`)."""
        dev_id = self._selected_device_id()
        if not dev_id:
            QMessageBox.information(self, "Seleziona dispositivo", "Seleziona un dispositivo dalla tabella.")
            return
        cur_row = self.devices_table.currentRow()
        cur_name = self.devices_table.item(cur_row, 0).text() if cur_row >= 0 else ""
        new_name, ok = QInputDialog.getText(
            self,
            "Rinomina Dispositivo",
            "Nuovo nome per questo iPad / smartphone:",
            text=cur_name,
        )
        if not ok or not new_name.strip():
            return
        cleaned = new_name.strip()
        self._run_bg(
            "rename_device",
            lambda: self._client.rename_device(dev_id, cleaned),
            lambda _res: self.refresh_devices(),
            on_err=lambda exc: QMessageBox.critical(self, "Errore rinomina", str(exc)),
        )

    def _on_revoke_device(self) -> None:
        """Gestisce la revoca singola del dispositivo selezionato (`_on_revoke_device`)."""
        dev_id = self._selected_device_id()
        if not dev_id:
            QMessageBox.information(self, "Seleziona dispositivo", "Seleziona un dispositivo dalla tabella.")
            return
        cur_row = self.devices_table.currentRow()
        cur_name = self.devices_table.item(cur_row, 0).text() if cur_row >= 0 else dev_id
        ans = QMessageBox.question(
            self,
            "Revoca Dispositivo",
            f"Disconnettere '{cur_name}'?\n\n"
            "Questo iPad dovrà inquadrare un nuovo QR Code per accedere nuovamente, "
            "mentre tutti gli altri iPad continueranno a funzionare normalmente.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._run_bg(
            "revoke_device",
            lambda: self._client.revoke_device(dev_id),
            lambda _res: self.refresh_devices(),
            on_err=lambda exc: QMessageBox.critical(self, "Errore revoca", str(exc)),
        )

    def refresh_pairing(self) -> None:
        """Interroga lo stato AI del Server e richiede un nuovo codice QR monouso in background (`refresh_pairing`)."""
        chosen_lbl = self.device_label_edit.text().strip() or None

        def _fetch() -> dict[str, Any]:
            out: dict[str, Any] = {"status": None, "status_err": None, "pair": None, "pair_err": None}
            try:
                out["status"] = self._client.get_status()
            except Exception as exc:
                out["status_err"] = exc
            try:
                out["pair"] = self._client.create_pairing_code(ttl_seconds=300, device_label=chosen_lbl)
            except Exception as exc:
                out["pair_err"] = exc
            return out

        def _apply(payload: dict[str, Any]) -> None:
            st = payload.get("status")
            st_err = payload.get("status_err")
            if st_err is not None:
                if getattr(st_err, "status_code", None) == 404:
                    self.status_label.setText(
                        "Modulo Check-in non attivo sul Server in esecuzione (HTTP 404): riavvia o aggiorna PaoloSoft Server."
                    )
                else:
                    self.status_label.setText(f"Server PaoloSoft non raggiungibile: {st_err}")
                self.status_label.setStyleSheet(
                    "padding: 8px 10px; border-radius: 8px; background: #FEE2E2; color: #991B1B; font-weight: 600;"
                )
            elif isinstance(st, dict):
                model = st.get("vlm_model") or "qwen2.5vl:7b"
                if st.get("ollama_reachable") and st.get("vlm_model_available"):
                    self.status_label.setText(f"AI GPU Locale Pronta — Ollama attivo con modello {model}")
                    self.status_label.setStyleSheet(
                        "padding: 8px 10px; border-radius: 8px; background: #DCFCE7; color: #166534; font-weight: 600;"
                    )
                elif st.get("ollama_reachable"):
                    self.status_label.setText(
                        f"Ollama attivo ma modello '{model}' non scaricato. Esegui Install-Checkin-AI.ps1 sul Server."
                    )
                    self.status_label.setStyleSheet(
                        "padding: 8px 10px; border-radius: 8px; background: #FEF3C7; color: #92400E; font-weight: 600;"
                    )
                else:
                    err = st.get("ocr_error") or "servizio Ollama non raggiungibile"
                    self.status_label.setText(f"AI GPU Offline sul Server ({err}). La compilazione manuale resta disponibile.")
                    self.status_label.setStyleSheet(
                        "padding: 8px 10px; border-radius: 8px; background: #FEF3C7; color: #92400E; font-weight: 600;"
                    )

            pair = payload.get("pair")
            pair_err = payload.get("pair_err")
            if pair_err is not None or not isinstance(pair, dict):
                self._countdown_timer.stop()
                if getattr(pair_err, "status_code", None) == 404:
                    self.qr_label.setText(
                        "Il Server connesso non espone ancora le rotte Check-in (HTTP 404).\n"
                        "Riavvia o aggiorna PaoloSoft Server ('Aggiorna-Server.bat' / 'Avvia-Server.bat').\n\n"
                        f"{pair_err}"
                    )
                else:
                    self.qr_label.setText(f"Errore generazione QR:\n{pair_err}")
                self.code_label.setText("ERRORE")
                return

            code = str(pair.get("code") or "")
            pairing_url = str(pair.get("pairing_url") or "")
            checkin_url = str(pair.get("checkin_url") or "")
            ttl = int(pair.get("ttl_seconds") or 300)

            self.code_label.setText(code)
            self.url_edit.setText(pairing_url)
            self.pwa_url_label.setText(f"Indirizzo diretto PWA (per 'Aggiungi a Home'): {checkin_url}")
            self.qr_label.setPixmap(render_qr_pixmap(pairing_url, pixel_size=220))

            self._remaining_sec = ttl
            self._update_ttl_label()
            self._countdown_timer.start()

        self._run_bg("pairing_refresh", _fetch, _apply)

    def _on_tick(self) -> None:
        """Aggiorna ogni secondo il conto alla rovescia di validità del codice OTP (`_on_tick`)."""
        if self._remaining_sec > 0:
            self._remaining_sec -= 1
            self._update_ttl_label()
        else:
            self._countdown_timer.stop()
            self.ttl_label.setText("Codice scaduto — premi 'Genera QR per questo iPad'.")

    def _update_ttl_label(self) -> None:
        """Formatta l'etichetta di scadenza residua in minuti e secondi (`_update_ttl_label`)."""
        mins, secs = divmod(max(0, self._remaining_sec), 60)
        self.ttl_label.setText(f"Codice monouso valido per altri {mins:02d}:{secs:02d}")

    def _copy_url(self) -> None:
        """Copia l'URL di pairing negli appunti di sistema (`_copy_url`)."""
        cb = QApplication.clipboard()
        if cb is not None and self.url_edit.text():
            cb.setText(self.url_edit.text())
            self.ttl_label.setText("Link copiato negli appunti!")
