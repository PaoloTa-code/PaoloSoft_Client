"""Dialogo PyQt6 per associare uno smartphone (iPhone/Android) al Server Check-in via QR Code (`features/checkin/ui/pairing_dialog.py`)."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QImage, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import CheckinServicePort, get_checkin_service_client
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
    """Finestra modale per generare il QR Code 1-click e verificare lo stato della GPU Ollama (`SmartphonePairingDialog`).

    Attributes:
        _client (CheckinServicePort): Client HTTP verso il Server Unificato.
        _remaining_sec (int): Secondi residui di validità del codice OTP corrente.
        _countdown_timer (QTimer): Timer per il conto alla rovescia del QR monouso.
        status_label (QLabel): Etichetta con stato runtime AI GPU Ollama.
        qr_label (QLabel): Anteprima grafica del QR Code scansionabile.
        code_label (QLabel): Codice alfanumerico monouso leggibile ad occhio nudo.
        url_edit (QLineEdit): URL completo di pairing copiabile.
        pwa_url_label (QLabel): URL diretto `/checkin` da aggiungere alla Home dell'iPhone.
        ttl_label (QLabel): Etichetta scadenza del codice corrente.
    """

    def __init__(
        self,
        *,
        client: Optional[CheckinServicePort] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il dialogo di pairing smartphone e genera subito il primo QR Code (`__init__`).

        Args:
            client (Optional[CheckinServicePort]): Client HTTP opzionale (se omesso creato tramite port esagonale).
            parent (Optional[QWidget]): Widget padre PyQt6 opzionale.
        """
        super().__init__(parent)
        self._client = client or get_checkin_service_client()
        self._remaining_sec = 0

        self.setWindowTitle("Associa Smartphone — Check-in Mobile")
        self.setMinimumWidth(460)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel("Associa iPhone o Android alla Reception")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #0F2942;")
        root.addWidget(title)

        desc = QLabel(
            "Connetti lo smartphone al Wi-Fi operativo dell'hotel e inquadra questo QR Code con la "
            "Fotocamera (iOS/Android). Il dispositivo resterà autenticato con cookie sicuro HttpOnly."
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

        qr_frame = QFrame()
        qr_frame.setStyleSheet("QFrame { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 12px; }")
        qr_layout = QVBoxLayout(qr_frame)
        qr_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_layout.setContentsMargins(16, 16, 16, 16)
        qr_layout.setSpacing(8)

        self.qr_label = QLabel("Generazione QR...")
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.qr_label.setMinimumSize(244, 244)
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
        root.addWidget(qr_frame)

        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setReadOnly(True)
        self.url_edit.setPlaceholderText("URL pairing QR...")
        url_row.addWidget(self.url_edit, 1)

        btn_copy = QPushButton("Copia Link")
        btn_copy.clicked.connect(self._copy_url)
        url_row.addWidget(btn_copy)
        root.addLayout(url_row)

        self.pwa_url_label = QLabel("")
        self.pwa_url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.pwa_url_label.setStyleSheet("color: #475569; font-size: 12px;")
        root.addWidget(self.pwa_url_label)

        btn_row = QHBoxLayout()
        btn_regen = QPushButton("Rigenera QR Code")
        btn_regen.clicked.connect(self.refresh_pairing)
        btn_row.addWidget(btn_regen)
        btn_row.addStretch()
        btn_close = QPushButton("Chiudi")
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._on_tick)

        self.refresh_pairing()

    def refresh_pairing(self) -> None:
        """Interroga lo stato AI del Server e richiede un nuovo codice QR monouso (`refresh_pairing`)."""
        try:
            st = self._client.get_status()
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
        except Exception as exc:
            if getattr(exc, "status_code", None) == 404:
                self.status_label.setText(
                    "Modulo Check-in non attivo sul Server in esecuzione (HTTP 404): riavvia o aggiorna PaoloSoft Server."
                )
            else:
                self.status_label.setText(f"Server PaoloSoft non raggiungibile: {exc}")
            self.status_label.setStyleSheet(
                "padding: 8px 10px; border-radius: 8px; background: #FEE2E2; color: #991B1B; font-weight: 600;"
            )

        try:
            pair = self._client.create_pairing_code(ttl_seconds=300)
            code = str(pair.get("code") or "")
            pairing_url = str(pair.get("pairing_url") or "")
            checkin_url = str(pair.get("checkin_url") or "")
            ttl = int(pair.get("ttl_seconds") or 300)

            self.code_label.setText(code)
            self.url_edit.setText(pairing_url)
            self.pwa_url_label.setText(f"Indirizzo diretto PWA (per 'Aggiungi a Home'): {checkin_url}")
            self.qr_label.setPixmap(render_qr_pixmap(pairing_url, pixel_size=240))

            self._remaining_sec = ttl
            self._update_ttl_label()
            self._countdown_timer.start()
        except Exception as exc:
            self._countdown_timer.stop()
            if getattr(exc, "status_code", None) == 404:
                self.qr_label.setText(
                    "Il Server connesso non espone ancora le rotte Check-in (HTTP 404).\n"
                    "Riavvia o aggiorna PaoloSoft Server ('Aggiorna-Server.bat' / 'Avvia-Server.bat').\n\n"
                    f"{exc}"
                )
            else:
                self.qr_label.setText(f"Errore generazione QR:\n{exc}")
            self.code_label.setText("ERRORE")

    def _on_tick(self) -> None:
        """Aggiorna ogni secondo il conto alla rovescia di validità del codice OTP (`_on_tick`)."""
        if self._remaining_sec > 0:
            self._remaining_sec -= 1
            self._update_ttl_label()
        else:
            self._countdown_timer.stop()
            self.ttl_label.setText("Codice scaduto — premi 'Rigenera QR Code'.")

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
