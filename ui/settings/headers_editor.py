"""Widget PyQt6 riutilizzabile per visualizzare e modificare gli header HTTP delle richieste Playwright e API (`ui/settings/headers_editor.py`)."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from core.browser_headers import (
    COMMON_HEADER_PRESETS,
    compute_headers_fingerprint,
    normalize_and_validate_headers,
)
from core.exceptions import ConfigurationFormatError
from core.paths import resource_path
from .theme import (
    SettingsInfoBanner,
    SettingsSectionCard,
    apply_status_pill_style,
    configure_responsive_combo,
    tinted_svg_icon,
)


class BrowserHeadersEditorWidget(SettingsSectionCard):
    """Pannello tabellare PyQt6 collassabile per gestire gli header HTTP personalizzati di un provider browser (`BrowserHeadersEditorWidget`).

    Attributes:
        provider_label (str): Nome leggibile del provider (es. `'TeamSystem PMS'` o `'Teya Business'`).
        header_count_badge (QLabel): Pillola in testata con conteggio header attivi o stato default.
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
        self.provider_label = str(provider_label or "Browser").strip()
        self.header_count_badge = QLabel("Default Playwright")
        apply_status_pill_style(self.header_count_badge, "neutral", compact=True)
        super().__init__(
            f"Header HTTP Avanzati ({self.provider_label})",
            accent_color="#475569",
            subtitle=(
                f"Opzioni avanzate Playwright e API per {self.provider_label}. "
                "Lascia vuoto per usare il profilo browser predefinito."
            ),
            badge_widget=self.header_count_badge,
            collapsible=True,
            collapsed=True,
            parent=parent,
        )

        self._updating_table = False
        self._build_ui()
        self._refresh_validation_label()

    def _build_ui(self) -> None:
        """Costruisce il layout della tabella, barra strumenti preset e stato validazione (`_build_ui`)."""
        root = self.body_layout

        desc_banner = SettingsInfoBanner(
            self.tr(
                "Personalizza gli header HTTP inviati da Playwright (inclusi User-Agent e Accept-Language) e dalle "
                "chiamate API dirette verso {provider}. Gli header di sessione (Cookie, Authorization, Host, Content-Length) "
                "sono gestiti automaticamente senza perdere i cookie SSO."
            ).format(provider=self.provider_label),
            tone="neutral",
        )
        root.addWidget(desc_banner)

        self.headers_table = QTableWidget(0, 2, self)
        self.headers_table.setHorizontalHeaderLabels([self.tr("Nome Header"), self.tr("Valore")])
        self.headers_table.setAlternatingRowColors(True)
        self.headers_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.headers_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.headers_table.verticalHeader().setVisible(False)
        self.headers_table.verticalHeader().setDefaultSectionSize(32)
        self.headers_table.setMinimumHeight(120)
        self.headers_table.setMaximumHeight(220)
        hdr = self.headers_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.headers_table.setColumnWidth(0, 220)
        self.headers_table.itemChanged.connect(self._on_item_changed)
        root.addWidget(self.headers_table)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.add_btn = QPushButton(self.tr("Aggiungi Header"), self)
        self.add_btn.setObjectName("settingsSecondaryBtn")
        self.add_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#1E40AF", 13))
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.add_empty_row)
        toolbar.addWidget(self.add_btn)

        self.remove_btn = QPushButton(self.tr("Rimuovi"), self)
        self.remove_btn.setObjectName("settingsDangerBtn")
        self.remove_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 13))
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.clicked.connect(self.remove_selected_rows)
        toolbar.addWidget(self.remove_btn)

        toolbar.addSpacing(8)

        self.preset_combo = QComboBox(self)
        configure_responsive_combo(self.preset_combo, min_chars=12)
        for label, h_name, h_val in COMMON_HEADER_PRESETS:
            self.preset_combo.addItem(label, (h_name, h_val))
        toolbar.addWidget(self.preset_combo, 1)

        self.apply_preset_btn = QPushButton(self.tr("Inserisci Preset"), self)
        self.apply_preset_btn.setObjectName("settingsGhostBtn")
        self.apply_preset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_preset_btn.clicked.connect(self._apply_selected_preset)
        toolbar.addWidget(self.apply_preset_btn)

        self.reset_btn = QPushButton(self.tr("Ripristina Default"), self)
        self.reset_btn.setObjectName("settingsGhostBtn")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(self.clear_headers)
        toolbar.addWidget(self.reset_btn)

        root.addLayout(toolbar)

        self.validation_lbl = QLabel(self)
        self.validation_lbl.setWordWrap(True)
        self.validation_lbl.setStyleSheet("font-size: 11.5px; font-weight: normal; color: #475569;")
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
        self.set_expanded(True)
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
        self.set_expanded(True)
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
        if self.headers_table.rowCount() > 0:
            self.set_expanded(True)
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
        """Aggiorna l'etichetta di stato live e la pillola in testata con conteggio, fingerprint o errore (`_refresh_validation_label`)."""
        try:
            clean = self.validate_and_get_headers()
        except ConfigurationFormatError as exc:
            self.validation_lbl.setText(f"❌ {exc}")
            self.validation_lbl.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #B91C1C;")
            self.header_count_badge.setText(self.tr("Errore header"))
            apply_status_pill_style(self.header_count_badge, "danger", compact=True)
            return

        if not clean:
            self.validation_lbl.setText(
                self.tr("Nessun header personalizzato attivo (verrà usato il profilo Chrome/Playwright predefinito).")
            )
            self.validation_lbl.setStyleSheet("font-size: 11.5px; font-weight: normal; color: #64748B;")
            self.header_count_badge.setText(self.tr("Default Playwright"))
            apply_status_pill_style(self.header_count_badge, "neutral", compact=True)
            return

        fp = compute_headers_fingerprint(clean)
        self.validation_lbl.setText(
            self.tr("✅ {count} header personalizzati pronti (impronta sessione: {fp}).").format(
                count=len(clean),
                fp=fp,
            )
        )
        self.validation_lbl.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #15803D;")
        self.header_count_badge.setText(
            self.tr("1 header attivo") if len(clean) == 1 else self.tr("{n} header attivi").format(n=len(clean))
        )
        apply_status_pill_style(self.header_count_badge, "success", compact=True)


__all__ = ["BrowserHeadersEditorWidget"]
