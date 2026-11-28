"""Modulo `ui/settings/signatures_widget.py` dedicato a firme email widget grafico (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import logging
from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QLabel,
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QHBoxLayout,
    QPushButton,
    QMessageBox,
    QTableWidgetItem,
    QDialog,
)
from microservices.clients.email_client import EmailServiceClient
from .signature_dialog import EmailSignatureDialog

logger = logging.getLogger(__name__)


class EmailSignaturesWidget(QWidget):
    """Componente grafico PyQt6 `EmailSignaturesWidget` dedicato a email firme email widget grafico (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        table: Parametro relativo a tabella (`table`).
        add_btn: Parametro relativo a aggiunta pulsante (`add_btn`).
        edit_btn: Parametro relativo a campo di modifica pulsante (`edit_btn`).
        set_default_btn: Parametro relativo a impostazione predefinito pulsante (`set_default_btn`).
        delete_btn: Parametro relativo a eliminazione pulsante (`delete_btn`).
        refresh_btn: Parametro relativo a aggiornamento pulsante (`refresh_btn`).
    """

    def __init__(self, parent=None):
        """Inizializza una nuova istanza di `EmailSignaturesWidget` configurando lo stato interno e le dipendenze.

        Args:
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 15, 15, 15)
        layout.setSpacing(10)

        header_lbl = QLabel(
            self.tr(
                "<b>Gestione Firme Email Operatori</b><br>"
                "<span style='color: #475569; font-size: 11px;'>"
                "Configura le firme HTML professionali per ogni operatore (Booking, Front Office, Direzione). "
                "La firma predefinita verrà selezionata automaticamente all'apertura dell'invio email."
                "</span>"
            )
        )
        header_lbl.setWordWrap(True)
        layout.addWidget(header_lbl)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels([
            self.tr("Predefinita"),
            self.tr("Operatore"),
            self.tr("Reparto / Ruolo"),
            self.tr("Ordine"),
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.edit_signature)
        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        self.add_btn = QPushButton(self.tr("➕ Aggiungi Firma..."))
        self.add_btn.clicked.connect(self.add_signature)
        self.edit_btn = QPushButton(self.tr("✏️ Modifica..."))
        self.edit_btn.clicked.connect(self.edit_signature)
        self.set_default_btn = QPushButton(self.tr("⭐ Imposta come Predefinita"))
        self.set_default_btn.clicked.connect(self.set_default_signature)
        self.delete_btn = QPushButton(self.tr("🗑️ Elimina"))
        self.delete_btn.clicked.connect(self.delete_signature)
        self.refresh_btn = QPushButton(self.tr("🔄 Ricarica"))
        self.refresh_btn.clicked.connect(self.load_data)

        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addWidget(self.set_default_btn)
        btn_layout.addWidget(self.delete_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.refresh_btn)
        layout.addLayout(btn_layout)

        self.load_data()

    def load_data(self):
        """Carica e inizializza dati (`load_data`) di `EmailSignaturesWidget`."""
        try:
            sigs = EmailServiceClient().list_signatures()
        except Exception as exc:
            logger.warning("Email service unreachable during signatures load: %s", exc)
            sigs = []
        self.table.setRowCount(len(sigs))
        for row, sig in enumerate(sigs):
            star_item = QTableWidgetItem("⭐ Predefinita" if sig.is_default else "")
            star_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            star_item.setData(Qt.ItemDataRole.UserRole, sig.id)
            self.table.setItem(row, 0, star_item)

            name_item = QTableWidgetItem(sig.operator_name or "")
            name_item.setData(Qt.ItemDataRole.UserRole, sig.id)
            self.table.setItem(row, 1, name_item)

            dept_item = QTableWidgetItem(sig.department or "")
            dept_item.setData(Qt.ItemDataRole.UserRole, sig.id)
            self.table.setItem(row, 2, dept_item)

            order_item = QTableWidgetItem(str(sig.sort_order or 0))
            order_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            order_item.setData(Qt.ItemDataRole.UserRole, sig.id)
            self.table.setItem(row, 3, order_item)

    def _get_selected_signature_id(self) -> Optional[int]:
        """Recupera e restituisce selezionato firma email ID (`_get_selected_signature_id`) di `EmailSignaturesWidget`.

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def add_signature(self):
        """Esegue l'operazione di aggiunta firma email (`add_signature`) di `EmailSignaturesWidget`."""
        dlg = EmailSignatureDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.load_data()

    def edit_signature(self):
        """Esegue l'operazione di campo di modifica firma email (`edit_signature`) di `EmailSignaturesWidget`.
        """
        sig_id = self._get_selected_signature_id()
        if not sig_id:
            QMessageBox.information(self, self.tr("Nessuna Selezione"), self.tr("Seleziona una firma da modificare."))
            return
        dlg = EmailSignatureDialog(signature_id=sig_id, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.load_data()

    def set_default_signature(self):
        """Imposta e aggiorna predefinito firma email (`set_default_signature`) di `EmailSignaturesWidget`.
        """
        sig_id = self._get_selected_signature_id()
        if not sig_id:
            QMessageBox.information(self, self.tr("Nessuna Selezione"), self.tr("Seleziona una firma da impostare come predefinita."))
            return
        try:
            EmailServiceClient().set_default_signature(sig_id)
            self.load_data()
        except Exception as e:
            QMessageBox.critical(self, self.tr("Errore"), str(e))

    def delete_signature(self):
        """Rimuove o azzera firma email (`delete_signature`) di `EmailSignaturesWidget`."""
        sig_id = self._get_selected_signature_id()
        if not sig_id:
            QMessageBox.information(self, self.tr("Nessuna Selezione"), self.tr("Seleziona una firma da eliminare."))
            return

        reply = QMessageBox.question(
            self,
            self.tr("Conferma Eliminazione"),
            self.tr("Sei sicuro di voler eliminare questa firma operatore?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            EmailServiceClient().delete_signature(sig_id)
            self.load_data()
        except Exception as e:
            QMessageBox.critical(self, self.tr("Errore"), str(e))
