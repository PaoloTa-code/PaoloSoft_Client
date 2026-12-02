"""Widget PyQt6 riutilizzabile per visualizzare e modificare gli header HTTP delle richieste Playwright e API (`ui/settings/headers_editor.py`)."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.browser_headers import (
    COMMON_HEADER_PRESETS,
    compute_headers_fingerprint,
    normalize_and_validate_headers,
)
from core.exceptions import ConfigurationFormatError
from ui.button_styles import apply_button_style


class BrowserHeadersEditorWidget(QGroupBox):
    """Pannello tabellare PyQt6 per gestire gli header HTTP personalizzati di un provider browser (`BrowserHeadersEditorWidget`).

    Attributes:
        provider_label (str): Nome leggibile del provider (es. `'TeamSystem PMS'` o `'Teya Business'`).
        headers_table (QTableWidget): Tabella editabile a due colonne (`Nome Header`, `Valore`).
        preset_combo (QComboBox): Menu a tendina con i preset di header più usati (`User-Agent`, `Accept-Language`, `Sec-CH-UA`, ...).
        add_btn (QPushButton): Pulsante per aggiungere una nuova riga header vuota.
        remove_btn (QPushButton): Pulsante per rimuovere le righe selezionate.
        apply_preset_btn (QPushButton): Pulsante per inserire o aggiornare l'header del preset selezionato.
        reset_btn (QPushButton): Pulsante per svuotare tutti gli header personalizzati e tornare al default Playwright.
        validation_lbl (QLabel): Etichetta di stato/validazione in tempo reale con conteggio e fingerprint.
        headers_changed (pyqtSignal): Segnale emesso a ogni modifica della tabella header.
    """

    headers_changed = pyqtSignal()

    def __init__(
        self,
        provider_label: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza l'editor degli header HTTP personalizzati per il provider indicato (`BrowserHeadersEditorWidget`).

        Args:
            provider_label (str): Etichetta leggibile del provider target (es. `'TeamSystem PMS'` o `'Teya Business'`).
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(parent)
        self.provider_label = str(provider_label or "Browser").strip()
        self.setTitle(self.tr("Header HTTP Richieste Playwright & API ({provider})").format(provider=self.provider_label))
        self.setStyleSheet("QGroupBox { font-weight: bold; }")

        self._updating_table = False
        self._build_ui()
        self._refresh_validation_label()

    def _build_ui(self) -> None:
        """Costruisce il layout della tabella, barra strumenti preset e stato validazione (`_build_ui`)."""
        root = QVBoxLayout(self)
        root.setSpacing(8)
        root.setContentsMargins(12, 12, 12, 12)

        desc = QLabel(
            self.tr(
                "Personalizza gli header HTTP inviati da Playwright (inclusi User-Agent e Accept-Language) e dalle "
                "chiamate API dirette verso {provider}. Gli header di sessione e sicurezza (Cookie, Authorization, "
                "Host, Content-Length) sono gestiti automaticamente dal motore di autenticazione. "
                "Al cambio degli header la sessione viene riallineata automaticamente senza perdere i cookie SSO."
            ).format(provider=self.provider_label)
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("font-size: 11px; font-weight: normal; color: #475569;")
        root.addWidget(desc)

        self.headers_table = QTableWidget(0, 2, self)
        self.headers_table.setHorizontalHeaderLabels([self.tr("Nome Header"), self.tr("Valore")])
        self.headers_table.setAlternatingRowColors(True)
        self.headers_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.headers_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.headers_table.verticalHeader().setVisible(False)
        self.headers_table.setMinimumHeight(130)
        self.headers_table.setMaximumHeight(230)
        hdr = self.headers_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.headers_table.setColumnWidth(0, 210)
        self.headers_table.setStyleSheet(
            "QTableWidget { font-weight: normal; font-size: 12px; background: #ffffff; "
            "alternate-background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 4px; }"
        )
        self.headers_table.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.headers_table)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.add_btn = QPushButton(self.tr("+ Aggiungi Header"), self)
        apply_button_style(
            self.add_btn,
            "#f1f5f9",
            fg="#0f172a",
            border="#cbd5e1",
            padding_v=5,
            padding_h=10,
            radius=4,
        )
        self.add_btn.clicked.connect(self.add_empty_row)
        toolbar.addWidget(self.add_btn)

        self.remove_btn = QPushButton(self.tr("Rimuovi"), self)
        apply_button_style(
            self.remove_btn,
            "#fef2f2",
            fg="#b91c1c",
            border="#fecaca",
            padding_v=5,
            padding_h=10,
            radius=4,
        )
        self.remove_btn.clicked.connect(self.remove_selected_rows)
        toolbar.addWidget(self.remove_btn)

        toolbar.addSpacing(8)

        self.preset_combo = QComboBox(self)
        self.preset_combo.setStyleSheet("font-weight: normal; font-size: 11px;")
        for label, h_name, h_val in COMMON_HEADER_PRESETS:
            self.preset_combo.addItem(label, (h_name, h_val))
        toolbar.addWidget(self.preset_combo, 1)

        self.apply_preset_btn = QPushButton(self.tr("Inserisci Preset"), self)
        apply_button_style(
            self.apply_preset_btn,
            "#eff6ff",
            fg="#1d4ed8",
            border="#bfdbfe",
            padding_v=5,
            padding_h=10,
            radius=4,
        )
        self.apply_preset_btn.clicked.connect(self._apply_selected_preset)
        toolbar.addWidget(self.apply_preset_btn)

        self.reset_btn = QPushButton(self.tr("Ripristina Default"), self)
        apply_button_style(
            self.reset_btn,
            "#f8fafc",
            fg="#475569",
            border="#cbd5e1",
            padding_v=5,
            padding_h=10,
            radius=4,
        )
        self.reset_btn.clicked.connect(self.clear_headers)
        toolbar.addWidget(self.reset_btn)

        root.addLayout(toolbar)

        self.validation_lbl = QLabel(self)
        self.validation_lbl.setWordWrap(True)
        self.validation_lbl.setStyleSheet("font-size: 11px; font-weight: normal; color: #475569;")
        root.addWidget(self.validation_lbl)

    def _on_item_changed(self, _item: QTableWidgetItem) -> None:
        """Aggiorna lo stato di validazione live ed emette `headers_changed` (`_on_item_changed`).

        Args:
            _item (QTableWidgetItem): Cella modificata nella tabella header.
        """
        if self._updating_table:
            return
        self._refresh_validation_label()
        self.headers_changed.emit()

    def _apply_selected_preset(self) -> None:
        """Inserisce o aggiorna nella tabella la coppia header scelta nella combo preset (`_apply_selected_preset`)."""
        data = self.preset_combo.currentData()
        if isinstance(data, tuple) and len(data) == 2:
            self.add_or_update_header(str(data[0]), str(data[1]))

    def add_empty_row(self) -> int:
        """Aggiunge una riga vuota in fondo alla tabella header e restituisce il suo indice (`add_empty_row`).

        Returns:
            int: Indice 0-based della nuova riga inserita.
        """
        self._updating_table = True
        try:
            row = self.headers_table.rowCount()
            self.headers_table.insertRow(row)
            self.headers_table.setItem(row, 0, QTableWidgetItem(""))
            self.headers_table.setItem(row, 1, QTableWidgetItem(""))
        finally:
            self._updating_table = False
        self.headers_table.setCurrentCell(row, 0)
        self._refresh_validation_label()
        self.headers_changed.emit()
        return row

    def add_or_update_header(self, name: str, value: str) -> None:
        """Inserisce un header o aggiorna la riga esistente con nome case-insensitive equivalente (`add_or_update_header`).

        Args:
            name (str): Nome dell'header HTTP (es. `'User-Agent'`).
            value (str): Valore da assegnare all'header.
        """
        target_low = str(name or "").strip().lower()
        self._updating_table = True
        try:
            for row in range(self.headers_table.rowCount()):
                name_item = self.headers_table.item(row, 0)
                cur_name = (name_item.text() if name_item is not None else "").strip().lower()
                if cur_name == target_low:
                    self.headers_table.setItem(row, 0, QTableWidgetItem(str(name).strip()))
                    self.headers_table.setItem(row, 1, QTableWidgetItem(str(value).strip()))
                    break
            else:
                row = self.headers_table.rowCount()
                self.headers_table.insertRow(row)
                self.headers_table.setItem(row, 0, QTableWidgetItem(str(name).strip()))
                self.headers_table.setItem(row, 1, QTableWidgetItem(str(value).strip()))
        finally:
            self._updating_table = False
        self._refresh_validation_label()
        self.headers_changed.emit()

    def remove_selected_rows(self) -> None:
        """Rimuove dalla tabella le righe attualmente selezionate dall'operatore (`remove_selected_rows`)."""
        selected = sorted({idx.row() for idx in self.headers_table.selectedIndexes()}, reverse=True)
        if not selected:
            cur_row = self.headers_table.currentRow()
            if cur_row >= 0:
                selected = [cur_row]
        if not selected:
            return
        self._updating_table = True
        try:
            for row in selected:
                self.headers_table.removeRow(row)
        finally:
            self._updating_table = False
        self._refresh_validation_label()
        self.headers_changed.emit()

    def clear_headers(self) -> None:
        """Svuota tutti gli header personalizzati ripristinando il profilo predefinito Playwright (`clear_headers`)."""
        self._updating_table = True
        try:
            self.headers_table.setRowCount(0)
        finally:
            self._updating_table = False
        self._refresh_validation_label()
        self.headers_changed.emit()

    def set_headers(self, headers: Optional[Mapping[str, str]]) -> None:
        """Popola la tabella con la mappa degli header HTTP salvati (`set_headers`).

        Args:
            headers (Optional[Mapping[str, str]]): Dizionario `{Nome-Header: Valore}` oppure `None`/vuoto.
        """
        self._updating_table = True
        try:
            self.headers_table.setRowCount(0)
            if isinstance(headers, Mapping):
                for raw_k, raw_v in headers.items():
                    row = self.headers_table.rowCount()
                    self.headers_table.insertRow(row)
                    self.headers_table.setItem(row, 0, QTableWidgetItem(str(raw_k)))
                    self.headers_table.setItem(row, 1, QTableWidgetItem("" if raw_v is None else str(raw_v)))
        finally:
            self._updating_table = False
        self._refresh_validation_label()

    def get_raw_pairs(self) -> list[tuple[str, str]]:
        """Legge tutte le coppie `(nome, valore)` non completamente vuote presenti in tabella (`get_raw_pairs`).

        Returns:
            list[tuple[str, str]]: Lista ordinata di coppie grezze inserite dall'operatore.
        """
        pairs: list[tuple[str, str]] = []
        for row in range(self.headers_table.rowCount()):
            k_item = self.headers_table.item(row, 0)
            v_item = self.headers_table.item(row, 1)
            k_txt = (k_item.text() if k_item is not None else "").strip()
            v_txt = (v_item.text() if v_item is not None else "").strip()
            if not k_txt and not v_txt:
                continue
            pairs.append((k_txt, v_txt))
        return pairs

    def validate_and_get_headers(self) -> dict[str, str]:
        """Valida rigorosamente gli header inseriti in tabella e restituisce la mappa normalizzata (`validate_and_get_headers`).

        Returns:
            dict[str, str]: Mappa `{Nome-Header: Valore}` pronta per il salvataggio o la verifica.

        Raises:
            ConfigurationFormatError: Se una riga ha nome/valore mancante, sintassi invalida o un header vietato.
        """
        pairs = self.get_raw_pairs()
        for idx, (k_txt, v_txt) in enumerate(pairs, start=1):
            if not k_txt:
                raise ConfigurationFormatError(
                    f"Riga header {idx} priva di Nome Header (valore '{v_txt}' senza nome)."
                )
            if not v_txt:
                raise ConfigurationFormatError(
                    f"L'header '{k_txt}' alla riga {idx} ha un valore vuoto."
                )
        return normalize_and_validate_headers(pairs)

    def _refresh_validation_label(self) -> None:
        """Aggiorna l'etichetta di stato live con conteggio, fingerprint o messaggio di errore (`_refresh_validation_label`)."""
        try:
            clean = self.validate_and_get_headers()
        except ConfigurationFormatError as exc:
            self.validation_lbl.setText(f"❌ {exc}")
            self.validation_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #dc2626;")
            return

        if not clean:
            self.validation_lbl.setText(
                self.tr("ℹ️ Nessun header personalizzato attivo (verrà usato il profilo Chrome/Playwright predefinito).")
            )
            self.validation_lbl.setStyleSheet("font-size: 11px; font-weight: normal; color: #64748b;")
            return

        fp = compute_headers_fingerprint(clean)
        self.validation_lbl.setText(
            self.tr("✅ {count} header personalizzati pronti (impronta sessione: {fp}).").format(
                count=len(clean),
                fp=fp,
            )
        )
        self.validation_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #15803d;")


__all__ = ["BrowserHeadersEditorWidget"]
