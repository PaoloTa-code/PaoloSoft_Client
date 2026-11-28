"""Modulo `ui/email_preview_dialog.py` dedicato a email anteprima finestra di dialogo (dell'interfaccia grafica PyQt6)."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path


class EmailPreviewDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `EmailPreviewDialog` per la gestione di email anteprima finestra di dialogo (dell'interfaccia grafica PyQt6).

    Attributes:
        _use_lightweight_preview (bool): Parametro relativo a utilizzo leggero anteprima (`_use_lightweight_preview`).
        html_content: Contenuto del messaggio o del documento formattato in HTML.
        preview_tabs: Parametro relativo a anteprima schede UI (`preview_tabs`).
        web_view: Parametro relativo a web vista (`web_view`).
        source_edit: Parametro relativo a sorgente campo di modifica (`source_edit`).
        cancel_btn: Parametro relativo a annullamento pulsante (`cancel_btn`).
        apply_btn: Parametro relativo a applicazione pulsante (`apply_btn`).
    """

    _use_lightweight_preview: bool = False

    def __init__(self, html_content: str, parent=None) -> None:
        """Inizializza una nuova istanza di `EmailPreviewDialog` configurando lo stato interno e le dipendenze.

        Args:
            html_content (str): Contenuto del messaggio o del documento formattato in HTML.
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.html_content = html_content or ""
        self.setWindowTitle(self.tr("Anteprima Dettagliata Messaggio Email"))
        self.resize(1050, 820)
        self.setMinimumSize(850, 600)
        self.setWindowIcon(QIcon(resource_path("assets/icons/email.svg")))

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(18, 18, 18, 18)

        header_bar = QHBoxLayout()
        header_icon = QLabel()
        header_icon.setPixmap(QIcon(resource_path("assets/icons/email.svg")).pixmap(28, 28))
        header_bar.addWidget(header_icon)

        header_texts = QVBoxLayout()
        header_title = QLabel(self.tr("<b>Anteprima Messaggio Email a Schermo Intero</b>"))
        header_title.setStyleSheet("font-size: 16px; color: #0284c7;")
        header_sub = QLabel(
            self.tr(
                "Visualizza il layout completo con logo, dettagli offerta, firma e conversazione citata, "
                "oppure modifica liberamente il codice HTML prima dell'invio."
            )
        )
        header_sub.setStyleSheet("color: #475569; font-size: 11px;")
        header_texts.addWidget(header_title)
        header_texts.addWidget(header_sub)
        header_bar.addLayout(header_texts)
        header_bar.addStretch()
        layout.addLayout(header_bar)

        self.preview_tabs = QTabWidget()

        self.web_view = self._create_web_view()
        self.web_view.setHtml(self.html_content)
        self.preview_tabs.addTab(self.web_view, self.tr("Anteprima Grafica (HTML)"))

        self.source_edit = QPlainTextEdit(self.html_content)
        self.source_edit.setStyleSheet(
            "font-family: Consolas, 'Courier New', monospace; font-size: 11px; "
            "border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px;"
        )
        self.preview_tabs.addTab(self.source_edit, self.tr("Modifica Sorgente HTML"))

        self.preview_tabs.currentChanged.connect(self._on_tab_switched)
        layout.addWidget(self.preview_tabs)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        self.cancel_btn = QPushButton(self.tr("Chiudi"))
        self.cancel_btn.setStyleSheet("padding: 8px 18px; border-radius: 6px; color: #475569;")
        self.cancel_btn.clicked.connect(self.reject)

        self.apply_btn = QPushButton(self.tr("Salva Modifiche e Torna all'Invio"))
        self.apply_btn.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; font-size: 12px; "
            "padding: 8px 22px; border-radius: 6px; border: none;"
        )
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self._on_apply_clicked)

        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.apply_btn)
        layout.addLayout(btn_layout)

    def _create_web_view(self) -> QWidget:
        """Costruisce e restituisce web vista (`_create_web_view`) di `EmailPreviewDialog`.

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        if self._use_lightweight_preview:
            view = QTextEdit()
            view.setReadOnly(True)
            return view
        try:
            from PyQt6.QtWebEngineCore import QWebEngineSettings
            from PyQt6.QtWebEngineWidgets import QWebEngineView

            view = QWebEngineView()
            settings = view.settings()
            if settings is not None:
                settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, False)
                settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
                settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
                settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
            return view
        except Exception:
            view = QTextEdit()
            view.setReadOnly(True)
            return view

    def _on_tab_switched(self, index: int) -> None:
        """Gestisce l'evento o il callback relativo a scheda UI switched (`_on_tab_switched`) di `EmailPreviewDialog`.

        Args:
            index (int): Parametro relativo a indice (`index`).
        """
        if index == 0:
            self.html_content = self.source_edit.toPlainText()
            self.web_view.setHtml(self.html_content)
        else:
            self.source_edit.setPlainText(self.html_content)

    def _on_apply_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a applicazione cliccato (`_on_apply_clicked`) di `EmailPreviewDialog`.
        """
        if self.preview_tabs.currentIndex() == 1:
            self.html_content = self.source_edit.toPlainText()
        self.accept()
