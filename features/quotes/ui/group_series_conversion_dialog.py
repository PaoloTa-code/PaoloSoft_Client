"""Dialogo checklist per la conversione Preventivo → Conferma di una Serie di Gruppi (`group_series_conversion_dialog.py`)."""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


class GroupSeriesConversionDialog(QDialog):
    """Dialogo modale con checklist gruppi per convertire una Serie di Gruppi da Preventivo a Conferma (`GroupSeriesConversionDialog`).

    Consente di confermare l'intera serie in un clic (tutti i gruppi preselezionati) oppure
    di deselezionare i gruppi scartati dal Tour Operator, mostrando in tempo reale il Grand Totale ricalcolato.

    Attributes:
        _groups (list[dict[str, Any]]): Elenco sintetico dei gruppi della serie da mostrare.
        selected_indices (list[int]): Indici 0-based dei gruppi confermati al termine del dialogo.
        table (QTableWidget): Tabella con checkbox per ciascun gruppo.
        summary_lbl (QLabel): Etichetta dinamica con conteggio selezionati e totale aggiornato.
    """

    def __init__(self, groups_summary: list[dict[str, Any]], parent=None) -> None:
        """Inizializza il dialogo di conversione Serie di Gruppi (`__init__`).

        Args:
            groups_summary (list[dict[str, Any]]): Lista di dizionari (`label`, `dates_str`, `nights`, `rooms_count`, `guests_count`, `group_total`).
            parent: Widget genitore PyQt6 opzionale.
        """
        super().__init__(parent)
        self._groups = list(groups_summary or [])
        self.selected_indices: list[int] = list(range(len(self._groups)))

        self.setWindowTitle(self.tr("Conferma Serie di Gruppi — Selezione Gruppi Confermati"))
        self.resize(740, 480)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        intro_lbl = QLabel(
            self.tr(
                "Seleziona i gruppi della serie confermati dal Tour Operator.\n"
                "Tutti i gruppi sono preselezionati: deseleziona eventuali date scartate per ricalcolare automaticamente il Grand Totale."
            )
        )
        intro_lbl.setWordWrap(True)
        intro_lbl.setStyleSheet("color: #334155; font-size: 11px;")
        layout.addWidget(intro_lbl)

        # Toolbar rapida selezione
        quick_bar = QHBoxLayout()
        sel_all_btn = QPushButton(self.tr("Seleziona Tutti"))
        sel_all_btn.clicked.connect(lambda: self._set_all_checked(True))
        desel_all_btn = QPushButton(self.tr("Deseleziona Tutti"))
        desel_all_btn.clicked.connect(lambda: self._set_all_checked(False))
        quick_bar.addWidget(sel_all_btn)
        quick_bar.addWidget(desel_all_btn)
        quick_bar.addStretch()
        layout.addLayout(quick_bar)

        # Tabella checklist
        self.table = QTableWidget(len(self._groups), 6)
        self.table.setHorizontalHeaderLabels(
            [
                self.tr("Conferma"),
                self.tr("#"),
                self.tr("Gruppo"),
                self.tr("Date (Notti)"),
                self.tr("Camere / Ospiti"),
                self.tr("Sottototale"),
            ]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)

        for idx, g in enumerate(self._groups):
            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk_item.setCheckState(Qt.CheckState.Checked)
            self.table.setItem(idx, 0, chk_item)

            num_item = QTableWidgetItem(str(idx + 1))
            num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(idx, 1, num_item)

            self.table.setItem(idx, 2, QTableWidgetItem(str(g.get("label") or f"Gruppo {idx + 1}")))
            self.table.setItem(idx, 3, QTableWidgetItem(str(g.get("dates_str") or "")))
            self.table.setItem(
                idx,
                4,
                QTableWidgetItem(f"{int(g.get('rooms_count') or 0)} cam. · {int(g.get('guests_count') or 0)} pax"),
            )

            tot_val = float(g.get("group_total") or 0.0)
            tot_item = QTableWidgetItem(f"{tot_val:,.2f} €")
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(idx, 5, tot_item)

        self.table.itemChanged.connect(self._update_summary)
        layout.addWidget(self.table, 1)

        self.summary_lbl = QLabel()
        self.summary_lbl.setStyleSheet(
            "background-color: #f0fdf4; border: 1px solid #86efac; border-radius: 6px; "
            "padding: 8px 12px; font-weight: bold; color: #166534; font-size: 12px;"
        )
        layout.addWidget(self.summary_lbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton(self.tr("Annulla"))
        cancel_btn.clicked.connect(self.reject)
        self.confirm_btn = QPushButton(self.tr("Conferma Gruppi Selezionati"))
        self.confirm_btn.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 6px 16px;"
        )
        self.confirm_btn.clicked.connect(self._on_accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.confirm_btn)
        layout.addLayout(btn_row)

        self._update_summary()

    def _set_all_checked(self, checked: bool) -> None:
        """Seleziona o deseleziona tutti i gruppi nella tabella (`_set_all_checked`).

        Args:
            checked (bool): Stato checkbox da applicare a tutte le righe.
        """
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        self.table.blockSignals(True)
        try:
            for idx in range(self.table.rowCount()):
                item = self.table.item(idx, 0)
                if item is not None:
                    item.setCheckState(state)
        finally:
            self.table.blockSignals(False)
        self._update_summary()

    def get_checked_indices(self) -> list[int]:
        """Restituisce gli indici 0-based dei gruppi attualmente spuntati (`get_checked_indices`).

        Returns:
            list[int]: Lista ordinata di indici spuntati.
        """
        out: list[int] = []
        for idx in range(self.table.rowCount()):
            item = self.table.item(idx, 0)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                out.append(idx)
        return out

    def _update_summary(self) -> None:
        """Aggiorna il banner riepilogativo con conteggio e totale dei gruppi spuntati (`_update_summary`)."""
        checked = self.get_checked_indices()
        tot = sum(float(self._groups[i].get("group_total") or 0.0) for i in checked)
        self.summary_lbl.setText(
            self.tr("Selezionati: {sel} / {tot_cnt} gruppi  —  Totale Gruppi Confermati: {amount:,.2f} €").format(
                sel=len(checked),
                tot_cnt=len(self._groups),
                amount=tot,
            )
        )

    def _on_accept(self) -> None:
        """Valida che almeno un gruppo sia selezionato e conferma il dialogo (`_on_accept`)."""
        checked = self.get_checked_indices()
        if not checked:
            QMessageBox.warning(
                self,
                self.tr("Selezione Obbligatoria"),
                self.tr("Seleziona almeno un gruppo da confermare."),
            )
            return
        self.selected_indices = checked
        self.accept()
