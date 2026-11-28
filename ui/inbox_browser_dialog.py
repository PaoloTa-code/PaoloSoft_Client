"""Modulo `ui/inbox_browser_dialog.py` dedicato a casella Posta in Arrivo browser finestra di dialogo (dell'interfaccia grafica PyQt6)."""
from __future__ import annotations

import html
from typing import List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from microservices.clients.email_client import EmailServiceClient
from services.email import (
    EmailConfig,
    IncomingEmailMessage,
    format_inbox_list_item_text,
    sanitize_incoming_html,
)
from ui.shell.async_runner import BackgroundTask


class InboxBrowserDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `InboxBrowserDialog` per la gestione di casella Posta in Arrivo browser finestra di dialogo (dell'interfaccia grafica PyQt6).

    Attributes:
        _default_async_fetch (bool): Parametro relativo a predefinito asincrono recupero (`_default_async_fetch`).
        config: Oggetto di configurazione del servizio (Email, PMS, Teya o App).
        folder: Parametro relativo a cartella (`folder`).
        messages (List[IncomingEmailMessage]): Parametro relativo a messaggi (`messages`).
        selected_message (Optional[IncomingEmailMessage]): Parametro relativo a selezionato messaggio (`selected_message`).
        _fetch_worker (Optional[BackgroundTask]): Parametro relativo a recupero thread worker (`_fetch_worker`).
    """

    _default_async_fetch: bool = True

    def __init__(
        self,
        config: EmailConfig,
        initial_query: str = "",
        folder: str = "INBOX",
        parent=None,
    ) -> None:
        """Inizializza una nuova istanza di `InboxBrowserDialog` configurando lo stato interno e le dipendenze.

        Args:
            config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            initial_query (str): Parametro relativo a iniziale query (`initial_query`).
            folder (str): Parametro relativo a cartella (`folder`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.config = config
        self.folder = folder or "INBOX"
        self.messages: List[IncomingEmailMessage] = []
        self.selected_message: Optional[IncomingEmailMessage] = None
        self._fetch_worker: Optional[BackgroundTask] = None

        self.setWindowTitle(self.tr("Seleziona Email da Posta in Arrivo (Rispondi a Conversazione)"))
        self.resize(980, 650)
        self.setMinimumSize(780, 500)
        self.setWindowIcon(QIcon(resource_path("assets/icons/email.svg")))

        self._build_ui(initial_query)
        self.fetch_messages(self.search_input.text().strip())

    def _build_ui(self, initial_query: str) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `InboxBrowserDialog`.

        Args:
            initial_query (str): Parametro relativo a iniziale query (`initial_query`).
        """
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(16, 16, 16, 16)

        header_layout = QHBoxLayout()
        icon_lbl = QLabel()
        icon_lbl.setPixmap(QIcon(resource_path("assets/icons/email.svg")).pixmap(28, 28))
        header_layout.addWidget(icon_lbl)

        header_texts = QVBoxLayout()
        title_lbl = QLabel(self.tr("<b>Posta in Arrivo (IMAP) — Scegli il Messaggio a cui Rispondere</b>"))
        title_lbl.setStyleSheet("font-size: 15px; color: #0284c7;")
        sub_lbl = QLabel(
            self.tr(
                "Seleziona l'email ricevuta dall'ospite per collegare la risposta alla stessa conversazione "
                "e includere lo storico completo dei messaggi."
            )
        )
        sub_lbl.setStyleSheet("font-size: 11px; color: #475569;")
        header_texts.addWidget(title_lbl)
        header_texts.addWidget(sub_lbl)
        header_layout.addLayout(header_texts)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        search_bar = QHBoxLayout()
        search_bar.setSpacing(8)
        self.search_input = QLineEdit((initial_query or "").strip())
        self.search_input.setPlaceholderText(
            self.tr("Cerca per indirizzo email, nome ospite, oggetto o parole nel testo...")
        )
        self.search_input.setStyleSheet(
            "padding: 7px 10px; font-size: 12px; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        self.search_input.returnPressed.connect(self._on_search_clicked)
        search_bar.addWidget(self.search_input, 1)

        self.search_btn = QPushButton(self.tr("🔍 Cerca"))
        self.search_btn.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; padding: 7px 14px; border-radius: 6px;"
        )
        self.search_btn.clicked.connect(self._on_search_clicked)
        search_bar.addWidget(self.search_btn)

        self.show_all_btn = QPushButton(self.tr("📋 Mostra Ultime Email (Tutte)"))
        self.show_all_btn.setStyleSheet(
            "background-color: #f1f5f9; color: #334155; font-weight: bold; border: 1px solid #cbd5e1; padding: 7px 12px; border-radius: 6px;"
        )
        self.show_all_btn.clicked.connect(self._on_show_all_clicked)
        search_bar.addWidget(self.show_all_btn)
        layout.addLayout(search_bar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 4, 0)
        left_layout.setSpacing(4)
        list_caption = QLabel(
            self.tr("<b>Messaggi Ricevuti (con anteprima prime righe del testo):</b>")
        )
        list_caption.setStyleSheet("font-size: 11px; color: #334155;")
        left_layout.addWidget(list_caption)

        self.message_list = QListWidget()
        self.message_list.setWordWrap(True)
        self.message_list.setSpacing(4)
        self.message_list.setStyleSheet(
            "QListWidget { border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff; padding: 4px; font-size: 12px; } "
            "QListWidget::item { border-bottom: 1px solid #e2e8f0; padding: 8px; border-radius: 4px; color: #1e293b; } "
            "QListWidget::item:selected { background-color: #e0f2fe; color: #0369a1; border: 1px solid #7dd3fc; }"
        )
        self.message_list.currentItemChanged.connect(self._on_list_selection_changed)
        self.message_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        left_layout.addWidget(self.message_list, 1)
        splitter.addWidget(left_widget)

        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(4, 0, 0, 0)
        right_layout.setSpacing(6)

        detail_caption = QLabel(self.tr("<b>Contenuto Completo del Messaggio Selezionato:</b>"))
        detail_caption.setStyleSheet("font-size: 11px; color: #334155;")
        right_layout.addWidget(detail_caption)

        self.detail_header_lbl = QLabel(self.tr("Seleziona un messaggio dall'elenco a sinistra per leggerlo."))
        self.detail_header_lbl.setWordWrap(True)
        self.detail_header_lbl.setStyleSheet(
            "background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; padding: 8px; font-size: 12px; color: #1e293b;"
        )
        right_layout.addWidget(self.detail_header_lbl)

        self.detail_body_view = QTextEdit()
        self.detail_body_view.setReadOnly(True)
        self.detail_body_view.setStyleSheet(
            "border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff; padding: 8px; font-size: 12px;"
        )
        right_layout.addWidget(self.detail_body_view, 1)
        splitter.addWidget(right_widget)

        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 5)
        layout.addWidget(splitter, 1)

        bottom_bar = QHBoxLayout()
        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet("font-size: 11px; color: #0284c7; font-weight: bold;")
        bottom_bar.addWidget(self.status_lbl)
        bottom_bar.addStretch()

        self.cancel_btn = QPushButton(self.tr("Annulla"))
        self.cancel_btn.setStyleSheet("padding: 8px 16px; border-radius: 6px; color: #475569;")
        self.cancel_btn.clicked.connect(self.reject)
        bottom_bar.addWidget(self.cancel_btn)

        self.select_btn = QPushButton(self.tr("✅ Rispondi a questo Messaggio"))
        self.select_btn.setEnabled(False)
        self.select_btn.setStyleSheet(
            "QPushButton { background-color: #0284c7; color: #ffffff; font-weight: bold; padding: 8px 20px; border-radius: 6px; border: none; } "
            "QPushButton:disabled { background-color: #94a3b8; color: #f8fafc; }"
        )
        self.select_btn.clicked.connect(self._on_confirm_selection)
        bottom_bar.addWidget(self.select_btn)
        layout.addLayout(bottom_bar)

    @staticmethod
    def format_list_item_text(msg: IncomingEmailMessage) -> str:
        """Formatta e genera l'output per elenco elemento testo (`format_list_item_text`) di `InboxBrowserDialog`.

        Args:
            msg (IncomingEmailMessage): Messaggio descrittivo o payload da inviare/registrare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return format_inbox_list_item_text(msg)

    def _on_search_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a ricerca cliccato (`_on_search_clicked`) di `InboxBrowserDialog`.
        """
        self.fetch_messages(self.search_input.text().strip())

    def _on_show_all_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a visualizzazione tutti gli elementi cliccato (`_on_show_all_clicked`) di `InboxBrowserDialog`.
        """
        self.search_input.clear()
        self.fetch_messages("")

    def fetch_messages(self, query: str = "") -> None:
        """Recupera e restituisce messaggi (`fetch_messages`) di `InboxBrowserDialog`.

        Args:
            query (str): Oggetto query contenente i criteri di ricerca, importo o stato pagamento.
        """
        if self._fetch_worker is not None and self._fetch_worker.isRunning():
            return
        self.status_lbl.setText(self.tr("Lettura messaggi da Posta in Arrivo (IMAP) in corso..."))
        self.search_btn.setEnabled(False)
        self.show_all_btn.setEnabled(False)

        client = EmailServiceClient()
        if not self._default_async_fetch:
            ok, msg, items = client.fetch_inbox(
                search_query=query,
                folder=self.folder,
                limit=25,
                config_override=self.config,
            )
            self._on_fetch_finished(ok, msg, items)
            return

        cfg = self.config
        folder = self.folder
        worker = BackgroundTask(
            lambda: client.fetch_inbox(
                search_query=query,
                folder=folder,
                limit=25,
                config_override=cfg,
            ),
            error_fallback=lambda exc: (False, str(exc), []),
            parent=None,
        )
        worker.result_ready.connect(
            lambda res: self._on_fetch_finished(res[0], res[1], list(res[2] or []))
        )
        worker.finished.connect(worker.deleteLater)
        self._fetch_worker = worker
        worker.start()

    def _cleanup_worker(self) -> None:
        """Rimuove o azzera thread worker (`_cleanup_worker`) di `InboxBrowserDialog`."""
        if self._fetch_worker is not None:
            try:
                self._fetch_worker.result_ready.disconnect()
            except Exception:
                pass
            if self._fetch_worker.isRunning():
                self._fetch_worker.wait(1500)
            self._fetch_worker = None

    def done(self, r: int) -> None:
        """Esegue l'operazione di done (`done`) di `InboxBrowserDialog`.

        Args:
            r (int): Parametro relativo a r (`r`).
        """
        self._cleanup_worker()
        super().done(r)

    def reject(self) -> None:
        """Esegue l'operazione di rifiuto (`reject`) di `InboxBrowserDialog`."""
        self._cleanup_worker()
        super().reject()

    def closeEvent(self, event) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `InboxBrowserDialog` arrestando eventuali task attivi.

        Args:
            event: Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._cleanup_worker()
        super().closeEvent(event)

    def _on_fetch_finished(self, ok: bool, status_msg: str, items: list) -> None:
        """Gestisce l'evento o il callback relativo a recupero completato (`_on_fetch_finished`) di `InboxBrowserDialog`.

        Args:
            ok (bool): Parametro relativo a esito positivo (`ok`).
            status_msg (str): Parametro relativo a stato messaggio (`status_msg`).
            items (list): Parametro relativo a elementi (`items`).
        """
        self._fetch_worker = None
        self.search_btn.setEnabled(True)
        self.show_all_btn.setEnabled(True)
        self.message_list.clear()
        self.messages = list(items or [])

        if not ok:
            self.status_lbl.setText(f"⚠️ {status_msg}")
            self.status_lbl.setStyleSheet("font-size: 11px; color: #dc2626; font-weight: bold;")
            self.detail_header_lbl.setText(status_msg)
            self.detail_body_view.clear()
            self.select_btn.setEnabled(False)
            return

        self.status_lbl.setStyleSheet("font-size: 11px; color: #16a34a; font-weight: bold;")
        self.status_lbl.setText(
            self.tr("Trovati {count} messaggi nella Posta in Arrivo.").format(count=len(self.messages))
        )

        for msg in self.messages:
            item = QListWidgetItem(self.format_list_item_text(msg))
            item.setData(Qt.ItemDataRole.UserRole, msg)
            if msg.snippet:
                item.setToolTip(msg.snippet)
            self.message_list.addItem(item)

        if self.message_list.count() > 0:
            self.message_list.setCurrentRow(0)
        else:
            self.detail_header_lbl.setText(self.tr("Nessun messaggio corrispondente trovato."))
            self.detail_body_view.clear()
            self.select_btn.setEnabled(False)

    def _on_list_selection_changed(
        self, current: Optional[QListWidgetItem], _previous: Optional[QListWidgetItem]
    ) -> None:
        """Gestisce l'evento o il callback relativo a elenco selezione modificato (`_on_list_selection_changed`) di `InboxBrowserDialog`.

        Args:
            current (Optional[QListWidgetItem]): Parametro relativo a corrente (`current`).
            _previous (Optional[QListWidgetItem]): Parametro relativo a precedente (`_previous`).
        """
        if not current:
            self.selected_message = None
            self.select_btn.setEnabled(False)
            return
        msg: IncomingEmailMessage = current.data(Qt.ItemDataRole.UserRole)
        self.selected_message = msg
        self.select_btn.setEnabled(msg is not None)
        if not msg:
            return

        header_html = (
            f"<b>Da:</b> {html.escape(msg.display_sender)}<br>"
            f"<b>Data:</b> {html.escape(msg.formatted_date or msg.date_str)}<br>"
            f"<b>Oggetto:</b> {html.escape(msg.subject)}"
        )
        snippet_lines = [l.strip() for l in (msg.snippet or "").splitlines() if l.strip()]
        if snippet_lines:
            header_html += (
                f"<br><span style='color: #0369a1;'><b>Prime righe:</b> "
                f"<i>{html.escape(snippet_lines[0])}</i></span>"
            )
        self.detail_header_lbl.setText(header_html)

        if msg.plain_body and msg.plain_body.strip():
            self.detail_body_view.setPlainText(msg.plain_body)
        elif msg.html_body and msg.html_body.strip():
            try:
                self.detail_body_view.setHtml(sanitize_incoming_html(msg.html_body))
            except Exception:
                self.detail_body_view.setPlainText(msg.snippet or "")
        else:
            self.detail_body_view.setPlainText(msg.snippet or "")

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        """Gestisce l'evento o il callback relativo a elemento doppio cliccato (`_on_item_double_clicked`) di `InboxBrowserDialog`.

        Args:
            item (QListWidgetItem): Elemento singolo della collezione in elaborazione.
        """
        if item:
            self.selected_message = item.data(Qt.ItemDataRole.UserRole)
            if self.selected_message is not None:
                self.accept()

    def _on_confirm_selection(self) -> None:
        """Gestisce l'evento o il callback relativo a conferma selezione (`_on_confirm_selection`) di `InboxBrowserDialog`.
        """
        if self.selected_message is not None:
            self.accept()
