"""Modulo `ui/settings/signatures_widget.py` dedicato alla gestione delle firme email operatori in stile lista moderna."""
from __future__ import annotations

import logging
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from microservices.clients.email_client import EmailServiceClient
from .signature_dialog import EmailSignatureDialog
from .theme import (
    SETTINGS_SECTION_META,
    apply_status_pill_style,
    build_settings_page_shell,
    tinted_svg_icon,
)

logger = logging.getLogger(__name__)


def _operator_initials(name: str) -> str:
    """Calcola le iniziali (max 2 caratteri) del nome operatore per il badge avatar (`_operator_initials`).

    Args:
        name (str): Nome completo dell'operatore.

    Returns:
        str: Iniziali maiuscole (es. `'MR'` per `'Mario Rossi'`).
    """
    parts = [p for p in str(name or "").strip().split() if p]
    if not parts:
        return "OP"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


class EmailSignaturesWidget(QWidget):
    """Lista moderna delle firme HTML degli operatori senza griglia DB né colonne numeriche (`EmailSignaturesWidget`).

    Attributes:
        table (QTableWidget): Lista visuale moderna delle firme configurate.
        count_badge (QLabel): Pillola contatore delle firme presenti.
        add_btn (QPushButton): Pulsante primario creazione nuova firma.
        edit_btn (QPushButton): Pulsante modifica firma selezionata.
        set_default_btn (QPushButton): Pulsante imposta firma predefinita.
        delete_btn (QPushButton): Pulsante elimina firma selezionata.
        refresh_btn (QPushButton): Pulsante ricarica elenco dal Server.
    """

    def __init__(self, parent=None):
        """Inizializza la pagina Firme Email Operatori (`__init__`).

        Args:
            parent: Widget o finestra PyQt6 genitore.
        """
        super().__init__(parent)
        root_lay = QVBoxLayout(self)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        meta = SETTINGS_SECTION_META.get("signatures")
        self.count_badge = QLabel(self.tr("0 firme"))
        apply_status_pill_style(self.count_badge, "info", compact=True)

        self.refresh_btn = QPushButton(self.tr("Aggiorna"))
        self.refresh_btn.setObjectName("settingsGhostBtn")
        self.refresh_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 14))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.load_data)

        self.add_btn = QPushButton(self.tr("Nuova Firma"))
        self.add_btn.setObjectName("settingsBlueBtn")
        self.add_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#FFFFFF", 14))
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.add_signature)

        page_shell, body_layout, _title_lbl = build_settings_page_shell(
            self.tr("Firme Email Operatori"),
            meta.subtitle if meta else self.tr(
                "Configura le firme HTML professionali per ogni operatore. La firma predefinita viene selezionata automaticamente."
            ),
            accent_color=meta.accent_color if meta else "#0284C7",
            badge_widget=self.count_badge,
            actions=[self.refresh_btn, self.add_btn],
            scrollable=False,
        )
        root_lay.addWidget(page_shell)

        card = QFrame()
        card.setObjectName("settingsCard")
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(16, 14, 16, 14)
        card_lay.setSpacing(10)

        self.table = QTableWidget()
        self.table.setObjectName("settingsCatalogList")
        self.table.setColumnCount(1)
        self.table.horizontalHeader().setVisible(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(60)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.edit_signature)
        self.table.itemSelectionChanged.connect(self._update_selection_buttons)
        card_lay.addWidget(self.table, 1)

        self.empty_state_lbl = QLabel(
            self.tr("Nessuna firma configurata. Clicca '+ Nuova Firma' in alto a destra per creare la prima.")
        )
        self.empty_state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_lbl.setStyleSheet(
            "color: #64748B; font-size: 13px; padding: 36px 16px; "
            "background-color: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 8px;"
        )
        self.empty_state_lbl.setVisible(False)
        card_lay.addWidget(self.empty_state_lbl, 1)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: #E2E8F0; max-height: 1px; border: none;")
        card_lay.addWidget(divider)

        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 2, 0, 0)
        btn_layout.setSpacing(8)

        self.edit_btn = QPushButton(self.tr("Modifica"))
        self.edit_btn.setObjectName("settingsSecondaryBtn")
        self.edit_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/edit.svg"), "#1E40AF", 14))
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.edit_signature)

        self.set_default_btn = QPushButton(self.tr("★ Imposta Predefinita"))
        self.set_default_btn.setObjectName("settingsGhostBtn")
        self.set_default_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_default_btn.clicked.connect(self.set_default_signature)

        self.delete_btn = QPushButton(self.tr("Elimina"))
        self.delete_btn.setObjectName("settingsDangerBtn")
        self.delete_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 14))
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self.delete_signature)

        btn_layout.addWidget(self.edit_btn)
        btn_layout.addWidget(self.set_default_btn)
        btn_layout.addStretch(1)
        btn_layout.addWidget(self.delete_btn)
        card_lay.addLayout(btn_layout)

        body_layout.addWidget(card, 1)

        self.load_data()

    def _build_signature_row(self, sig) -> QWidget:
        """Costruisce una riga moderna con avatar iniziali, nome operatore, reparto e azioni rapide (`_build_signature_row`).

        Args:
            sig: Record firma email restituito dal Server.

        Returns:
            QWidget: Widget riga stilizzato.
        """
        row_w = QWidget()
        row_w.setObjectName("settingsTransparentBox")
        lay = QHBoxLayout(row_w)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(12)

        avatar = QLabel(_operator_initials(sig.operator_name or ""))
        avatar.setFixedSize(36, 36)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar_bg = "#0F766E" if sig.is_default else "#0F2942"
        avatar.setStyleSheet(
            f"background-color: {avatar_bg}; color: #FFFFFF; border-radius: 18px; "
            "font-size: 12.5px; font-weight: 700;"
        )
        avatar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(avatar, 0, Qt.AlignmentFlag.AlignVCenter)

        text_box = QWidget()
        text_box.setObjectName("settingsTransparentBox")
        text_box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_lay = QVBoxLayout(text_box)
        text_lay.setContentsMargins(0, 0, 0, 0)
        text_lay.setSpacing(2)

        top_line = QHBoxLayout()
        top_line.setContentsMargins(0, 0, 0, 0)
        top_line.setSpacing(8)
        name_lbl = QLabel(sig.operator_name or self.tr("Operatore"))
        name_lbl.setStyleSheet("color: #0F172A; font-size: 13px; font-weight: 700; background-color: transparent;")
        name_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        top_line.addWidget(name_lbl)

        if sig.is_default:
            def_pill = QLabel(self.tr("★ Predefinita"))
            apply_status_pill_style(def_pill, "teal", compact=True)
            def_pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            top_line.addWidget(def_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        top_line.addStretch(1)
        text_lay.addLayout(top_line)

        if sig.department:
            dept_lbl = QLabel(sig.department)
            dept_lbl.setStyleSheet("color: #64748B; font-size: 11.5px; background-color: transparent;")
            dept_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            text_lay.addWidget(dept_lbl)

        lay.addWidget(text_box, 1, Qt.AlignmentFlag.AlignVCenter)

        if not sig.is_default:
            btn_def = QPushButton(self.tr("★ Predefinita"))
            btn_def.setObjectName("settingsGhostBtn")
            btn_def.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_def.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            btn_def.clicked.connect(lambda _c=False, sid=sig.id: self._set_default_by_id(sid))
            lay.addWidget(btn_def, 0, Qt.AlignmentFlag.AlignVCenter)

        btn_edit = QPushButton(self.tr("Modifica"))
        btn_edit.setObjectName("settingsRowActionBtn")
        btn_edit.setIcon(tinted_svg_icon(resource_path("assets/icons/edit.svg"), "#1E40AF", 13))
        btn_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_edit.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_edit.clicked.connect(lambda _c=False, sid=sig.id: self._edit_by_id(sid))
        lay.addWidget(btn_edit, 0, Qt.AlignmentFlag.AlignVCenter)

        btn_del = QPushButton()
        btn_del.setObjectName("settingsRowDangerBtn")
        btn_del.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 13))
        btn_del.setToolTip(self.tr("Elimina firma"))
        btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_del.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        btn_del.clicked.connect(lambda _c=False, sid=sig.id: self._delete_by_id(sid))
        lay.addWidget(btn_del, 0, Qt.AlignmentFlag.AlignVCenter)

        return row_w

    def _select_by_id(self, sig_id: int) -> bool:
        """Seleziona la riga corrispondente a `sig_id` nella lista (`_select_by_id`).

        Args:
            sig_id (int): Identificativo univoco della firma.

        Returns:
            bool: `True` se la riga è stata trovata e selezionata.
        """
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it is not None and it.data(Qt.ItemDataRole.UserRole) == sig_id:
                self.table.selectRow(r)
                return True
        return False

    def _edit_by_id(self, sig_id: int) -> None:
        """Seleziona e apre in modifica la firma indicata (`_edit_by_id`).

        Args:
            sig_id (int): Identificativo della firma.
        """
        if self._select_by_id(sig_id):
            self.edit_signature()

    def _set_default_by_id(self, sig_id: int) -> None:
        """Seleziona e imposta come predefinita la firma indicata (`_set_default_by_id`).

        Args:
            sig_id (int): Identificativo della firma.
        """
        if self._select_by_id(sig_id):
            self.set_default_signature()

    def _delete_by_id(self, sig_id: int) -> None:
        """Seleziona e avvia la conferma eliminazione della firma indicata (`_delete_by_id`).

        Args:
            sig_id (int): Identificativo della firma.
        """
        if self._select_by_id(sig_id):
            self.delete_signature()

    def _update_selection_buttons(self) -> None:
        """Abilita i pulsanti contestuali solo quando una firma è selezionata (`_update_selection_buttons`)."""
        has_sel = self._get_selected_signature_id() is not None
        self.edit_btn.setEnabled(has_sel)
        self.set_default_btn.setEnabled(has_sel)
        self.delete_btn.setEnabled(has_sel)

    def load_data(self):
        """Carica l'elenco delle firme operatori dal Server e aggiorna le righe moderne (`load_data`)."""
        try:
            sigs = EmailServiceClient().list_signatures()
        except Exception as exc:
            logger.warning("Email service unreachable during signatures load: %s", exc)
            sigs = []
        self.table.clearContents()
        self.table.setRowCount(len(sigs))
        count = len(sigs)
        self.count_badge.setText(self.tr("1 firma") if count == 1 else self.tr("{n} firme").format(n=count))
        apply_status_pill_style(self.count_badge, "info" if count else "neutral", compact=True)

        for row, sig in enumerate(sigs):
            cell = QTableWidgetItem("")
            cell.setData(Qt.ItemDataRole.UserRole, sig.id)
            self.table.setItem(row, 0, cell)
            self.table.setCellWidget(row, 0, self._build_signature_row(sig))
            self.table.setRowHeight(row, 62)

        is_empty = count == 0
        self.table.setVisible(not is_empty)
        self.empty_state_lbl.setVisible(is_empty)
        self._update_selection_buttons()

    def _get_selected_signature_id(self) -> Optional[int]:
        """Recupera l'ID della firma attualmente selezionata nella lista (`_get_selected_signature_id`).

        Returns:
            Optional[int]: Identificativo numerico della firma selezionata oppure `None`.
        """
        selected_rows = self.table.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        item = self.table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def add_signature(self):
        """Apre il dialogo di creazione di una nuova firma operatore (`add_signature`)."""
        dlg = EmailSignatureDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.load_data()

    def edit_signature(self):
        """Apre il dialogo di modifica per la firma operatore selezionata (`edit_signature`)."""
        sig_id = self._get_selected_signature_id()
        if not sig_id:
            QMessageBox.information(self, self.tr("Nessuna Selezione"), self.tr("Seleziona una firma da modificare."))
            return
        dlg = EmailSignatureDialog(signature_id=sig_id, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.load_data()

    def set_default_signature(self):
        """Imposta sul Server la firma selezionata come predefinita (`set_default_signature`)."""
        sig_id = self._get_selected_signature_id()
        if not sig_id:
            QMessageBox.information(
                self,
                self.tr("Nessuna Selezione"),
                self.tr("Seleziona una firma da impostare come predefinita."),
            )
            return
        try:
            EmailServiceClient().set_default_signature(sig_id)
            self.load_data()
        except Exception as e:
            QMessageBox.critical(self, self.tr("Errore"), str(e))

    def delete_signature(self):
        """Elimina previa conferma la firma operatore selezionata (`delete_signature`)."""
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
