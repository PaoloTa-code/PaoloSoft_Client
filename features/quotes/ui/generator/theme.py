"""Sistema di design condiviso, foglio QSS WCAG e card riutilizzabili per `GeneratorTab` (`features/quotes/ui/generator/theme.py`).

Estende la stessa palette cromatica (`PMS_COLORS`), tipografia, spaziatura e accessibilità
introdotte in `pms_insert_theme.py` per garantire coerenza visiva totale tra Document Generator
e `PmsInsertDialog` (stile gestionale moderno PaoloSoft).
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from features.quotes.ui.pms_insert_theme import (
    PMS_COLORS,
    apply_field_validation_state,
    apply_status_pill_style,
    make_field_block,
    tinted_svg_icon,
)

__all__ = [
    "PMS_COLORS",
    "GeneratorSectionCard",
    "CheckableSectionCard",
    "apply_field_validation_state",
    "apply_status_pill_style",
    "build_generator_stylesheet",
    "configure_responsive_combo",
    "make_field_block",
    "tinted_svg_icon",
]


def configure_responsive_combo(combo: QComboBox, *, min_chars: int = 6) -> QComboBox:
    """Configura una `QComboBox` affinché testi lunghi negli item non allarghino mai il pannello sinistro (`configure_responsive_combo`).

    Args:
        combo (QComboBox): Menu a tendina da rendere responsivo.
        min_chars (int): Lunghezza minima suggerita in caratteri per il sizeHint.

    Returns:
        QComboBox: La stessa combobox configurata.
    """
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(min_chars)
    combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return combo


class GeneratorSectionCard(QFrame):
    """Card bianca elevata con barra d'accento laterale e titolo aggiornabile dinamicamente (`GeneratorSectionCard`).

    Replica fedelmente l'aspetto delle card di `PmsInsertDialog`, esponendo `setTitle()`/`title()`
    e `setLayout()`/`body_layout` così da mantenere piena compatibilità con `retranslate_ui()`.

    Attributes:
        title_lbl (QLabel): Etichetta titolo della card con barra d'accento sinistra.
        subtitle_lbl (Optional[QLabel]): Eventuale sottotitolo esplicativo sotto il titolo.
        body_widget (QWidget): Contenitore del corpo della card (comprimibile se richiesto).
        body_layout (QVBoxLayout): Layout verticale interno in cui aggiungere i controlli.
        collapse_btn (Optional[QPushButton]): Eventuale pulsante `Comprimi`/`Espandi` nell'intestazione.
    """

    def __init__(
        self,
        title: str,
        *,
        accent_color: str = "#0284C7",
        subtitle: Optional[str] = None,
        badge_widget: Optional[QWidget] = None,
        header_actions: Optional[list[QWidget]] = None,
        collapsible: bool = False,
        collapsed: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la card di sezione del Document Generator (`__init__`).

        Args:
            title (str): Titolo principale della sezione.
            accent_color (str): Colore esadecimale della barra laterale sinistra.
            subtitle (Optional[str]): Breve sottotitolo descrittivo opzionale.
            badge_widget (Optional[QWidget]): Pillola di stato opzionale accanto al titolo.
            header_actions (Optional[list[QWidget]]): Eventuali pulsanti allineati a destra nell'intestazione.
            collapsible (bool): Se `True`, aggiunge un pulsante compatto per comprimere/espandere il corpo.
            collapsed (bool): Stato iniziale compresso quando `collapsible=True`.
            parent (Optional[QWidget]): Eventuale widget genitore PyQt6.
        """
        super().__init__(parent)
        self.setObjectName("genCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._accent_color = accent_color

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 11, 14, 12)
        outer.setSpacing(8)

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(0, 0, 0, 0)
        hdr_row.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(2)

        title_line = QHBoxLayout()
        title_line.setContentsMargins(0, 0, 0, 0)
        title_line.setSpacing(8)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(
            f"color: #0F172A; font-size: 13.5px; font-weight: 700; "
            f"padding-left: 9px; border-left: 3px solid {accent_color}; background-color: transparent;"
        )
        title_line.addWidget(self.title_lbl)

        if badge_widget is not None:
            title_line.addWidget(badge_widget, 0, Qt.AlignmentFlag.AlignVCenter)
        title_line.addStretch()
        title_col.addLayout(title_line)

        self.subtitle_lbl: Optional[QLabel] = None
        if subtitle:
            self.subtitle_lbl = QLabel(subtitle)
            self.subtitle_lbl.setWordWrap(True)
            self.subtitle_lbl.setStyleSheet(
                "color: #475569; font-size: 11.5px; font-weight: normal; "
                "padding-left: 12px; background-color: transparent;"
            )
            title_col.addWidget(self.subtitle_lbl)

        hdr_row.addLayout(title_col, 1)

        for act in header_actions or ():
            hdr_row.addWidget(act, 0, Qt.AlignmentFlag.AlignVCenter)

        self.collapse_btn: Optional[QPushButton] = None
        if collapsible:
            self.collapse_btn = QPushButton()
            self.collapse_btn.setObjectName("genHeaderToggleBtn")
            self.collapse_btn.setCheckable(True)
            self.collapse_btn.setChecked(not collapsed)
            self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.collapse_btn.toggled.connect(self._on_collapse_toggled)
            hdr_row.addWidget(self.collapse_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        outer.addLayout(hdr_row)

        self._divider = QFrame()
        self._divider.setFrameShape(QFrame.Shape.HLine)
        self._divider.setStyleSheet("background-color: #E2E8F0; max-height: 1px; border: none;")
        outer.addWidget(self._divider)

        self.body_widget = QWidget()
        self.body_widget.setObjectName("genTransparentBox")
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)
        outer.addWidget(self.body_widget)

        if collapsible:
            self._on_collapse_toggled(not collapsed)

    def _on_collapse_toggled(self, expanded: bool) -> None:
        """Mostra o nasconde il corpo della card quando è configurata come comprimibile (`_on_collapse_toggled`).

        Args:
            expanded (bool): `True` per mostrare il contenuto, `False` per comprimerlo.
        """
        self._divider.setVisible(bool(expanded))
        self.body_widget.setVisible(bool(expanded))
        if self.collapse_btn is not None:
            self.collapse_btn.setText("▾ Comprimi" if expanded else "▸ Espandi")
            self.collapse_btn.setToolTip(
                "Comprimi sezione" if expanded else "Espandi sezione per compilare o verificare i campi"
            )

    def set_expanded(self, expanded: bool) -> None:
        """Imposta programmaticamente lo stato espanso della card comprimibile (`set_expanded`).

        Args:
            expanded (bool): Stato desiderato del corpo della card.
        """
        if self.collapse_btn is not None:
            self.collapse_btn.setChecked(bool(expanded))
        else:
            self._divider.setVisible(bool(expanded))
            self.body_widget.setVisible(bool(expanded))

    def setTitle(self, title: str) -> None:  # noqa: N802
        """Aggiorna il titolo visualizzato nell'intestazione della card (`setTitle`).

        Args:
            title (str): Nuovo titolo localizzato.
        """
        self.title_lbl.setText(title)

    def title(self) -> str:
        """Restituisce il titolo corrente della card (`title`).

        Returns:
            str: Testo del titolo corrente.
        """
        return self.title_lbl.text()


class CheckableSectionCard(QFrame):
    """Card bianca elevata con checkbox integrata nell'intestazione, compatibile con l'API `QGroupBox` (`CheckableSectionCard`).

    Utilizzata per sezioni attivabili/disattivabili come `Validità Offerta` (`exp_group`),
    esponendo `toggled`, `isChecked()`, `setChecked()` e `setTitle()` in modo identico a un `QGroupBox` checkable.

    Attributes:
        toggled (pyqtSignal): Segnale booleano emesso quando cambia lo stato della spunta.
        header_checkbox (QCheckBox): Casella di attivazione nell'intestazione della card.
        body_widget (QWidget): Contenitore del corpo abilitato solo quando la card è attiva.
        body_layout (QVBoxLayout): Layout interno del corpo della card.
    """

    toggled = pyqtSignal(bool)

    def __init__(
        self,
        title: str,
        *,
        accent_color: str = "#D97706",
        subtitle: Optional[str] = None,
        checked: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la card attivabile con checkbox in intestazione (`__init__`).

        Args:
            title (str): Titolo della sezione mostrato accanto alla checkbox.
            accent_color (str): Colore esadecimale della barra laterale sinistra.
            subtitle (Optional[str]): Breve sottotitolo opzionale.
            checked (bool): Stato iniziale della casella di attivazione.
            parent (Optional[QWidget]): Eventuale widget genitore PyQt6.
        """
        super().__init__(parent)
        self.setObjectName("genCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 11, 14, 12)
        outer.setSpacing(8)

        hdr_col = QVBoxLayout()
        hdr_col.setContentsMargins(0, 0, 0, 0)
        hdr_col.setSpacing(2)

        hdr_bar = QFrame()
        hdr_bar.setObjectName("genTransparentBox")
        hdr_bar.setStyleSheet(
            f"QFrame#genTransparentBox {{ border: none; border-left: 3px solid {accent_color}; "
            f"padding-left: 8px; background-color: transparent; }}"
        )
        hb_lay = QHBoxLayout(hdr_bar)
        hb_lay.setContentsMargins(0, 0, 0, 0)
        hb_lay.setSpacing(8)

        self.header_checkbox = QCheckBox(title)
        self.header_checkbox.setChecked(checked)
        self.header_checkbox.setStyleSheet(
            "QCheckBox { color: #0F172A; font-size: 13.5px; font-weight: 700; background-color: transparent; }"
        )
        hb_lay.addWidget(self.header_checkbox, 1)
        hdr_col.addWidget(hdr_bar)

        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setWordWrap(True)
            sub_lbl.setStyleSheet(
                "color: #475569; font-size: 11.5px; padding-left: 12px; background-color: transparent;"
            )
            hdr_col.addWidget(sub_lbl)

        outer.addLayout(hdr_col)

        self._divider = QFrame()
        self._divider.setFrameShape(QFrame.Shape.HLine)
        self._divider.setStyleSheet("background-color: #E2E8F0; max-height: 1px; border: none;")
        outer.addWidget(self._divider)

        self.body_widget = QWidget()
        self.body_widget.setObjectName("genTransparentBox")
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)
        outer.addWidget(self.body_widget)

        self.body_widget.setEnabled(bool(checked))
        self.body_widget.setVisible(bool(checked))
        self._divider.setVisible(bool(checked))
        self.header_checkbox.toggled.connect(self._on_internal_toggled)

    def _on_internal_toggled(self, checked: bool) -> None:
        """Sincronizza visibilità/abilitazione del corpo e propaga il segnale `toggled` (`_on_internal_toggled`).

        Args:
            checked (bool): Nuovo stato della checkbox.
        """
        self.body_widget.setEnabled(bool(checked))
        self.body_widget.setVisible(bool(checked))
        self._divider.setVisible(bool(checked))
        self.toggled.emit(bool(checked))

    def isChecked(self) -> bool:  # noqa: N802
        """Restituisce lo stato corrente della checkbox (`isChecked`).

        Returns:
            bool: `True` se la sezione è attiva.
        """
        return bool(self.header_checkbox.isChecked())

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        """Imposta lo stato della checkbox aggiornando il corpo (`setChecked`).

        Args:
            checked (bool): Nuovo stato desiderato.
        """
        self.header_checkbox.setChecked(bool(checked))
        self.body_widget.setEnabled(bool(checked))
        self.body_widget.setVisible(bool(checked))
        self._divider.setVisible(bool(checked))

    def blockSignals(self, block: bool) -> bool:  # noqa: N802
        """Blocca o sblocca i segnali sia sulla card sia sulla checkbox interna (`blockSignals`).

        Args:
            block (bool): `True` per sopprimere temporaneamente i segnali.

        Returns:
            bool: Stato precedente di blocco segnali.
        """
        prev = super().blockSignals(block)
        self.header_checkbox.blockSignals(block)
        return prev

    def setTitle(self, title: str) -> None:  # noqa: N802
        """Aggiorna il titolo della sezione (`setTitle`).

        Args:
            title (str): Nuovo testo localizzato.
        """
        self.header_checkbox.setText(title)

    def title(self) -> str:
        """Restituisce il titolo corrente della sezione (`title`).

        Returns:
            str: Testo corrente della checkbox intestazione.
        """
        return self.header_checkbox.text()


def build_generator_stylesheet() -> str:
    """Costruisce il foglio di stile QSS WCAG per `GeneratorTab` coerente con `PmsInsertDialog` (`build_generator_stylesheet`).

    Usa selettori puntuali (`QWidget#GeneratorTab`, `#genCard`, `#genSubCard`, `#suppCard`,
    `#genRoomCard`) così da rimuovere i cap globali `max-width: 250px` / `370px` senza
    interferire con le altre schede dell'applicazione.

    Returns:
        str: Foglio di stile QSS pronto per `GeneratorTab.setStyleSheet(...)`.
    """
    return """
    QWidget#GeneratorTab {
        background-color: #F1F5F9;
        color: #0F172A;
        font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
        font-size: 13px;
    }

    /* Header Hospitality Navy unificato (stesso stile di PmsInsertDialog) */
    QFrame#genHeaderBar {
        background-color: #0F2942;
        border: none;
        border-bottom: 1px solid #1E3A5F;
    }
    QFrame#genHeaderBar QLabel {
        background-color: transparent;
        border: none;
    }

    /* Card principali */
    QFrame#genCard {
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
    }
    QFrame#genCard QLabel {
        background-color: transparent;
        border: none;
    }
    QFrame#genSubCard,
    QFrame#pmsSubCard {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
    }
    QFrame#genSubCard QLabel,
    QFrame#pmsSubCard QLabel {
        background-color: transparent;
        border: none;
    }

    /* Sotto-card camere, sale meeting e supplementi */
    QGroupBox#genRoomCard {
        background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        margin-top: 10px;
        padding: 12px 10px 10px 10px;
        font-weight: 700;
        font-size: 12.5px;
        color: #0F2942;
        max-width: 16777215px;
    }
    QGroupBox#genRoomCard::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 10px;
        padding: 1px 8px;
        background-color: #EFF6FF;
        color: #1E40AF;
        border: 1px solid #BFDBFE;
        border-radius: 5px;
    }
    QGroupBox#genRoomCard QLabel {
        background-color: transparent;
        border: none;
    }

    QWidget#suppCard {
        background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
    }
    QWidget#suppCard:hover {
        border-color: #94A3B8;
        background-color: #FFFFFF;
    }
    QWidget#suppCard QLabel {
        background-color: transparent;
        border: none;
    }

    /* Banner email collegata */
    QFrame#genLinkedEmailBanner {
        background-color: #EFF6FF;
        border: 1px solid #93C5FD;
        border-left: 4px solid #0284C7;
        border-radius: 8px;
    }
    QFrame#genLinkedEmailBanner QLabel {
        background-color: transparent;
        border: none;
    }

    /* Pannello anteprima destro */
    QFrame#genPreviewCard {
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
    }
    QFrame#genPreviewCard QLabel {
        background-color: transparent;
        border: none;
    }
    QFrame#genPreviewToolbar {
        background-color: #F8FAFC;
        border: none;
        border-bottom: 1px solid #E2E8F0;
        border-top-left-radius: 9px;
        border-top-right-radius: 9px;
    }
    QFrame#genPreviewSubbar {
        background-color: #FFFFFF;
        border: none;
        border-bottom: 1px solid #E2E8F0;
    }

    /* Contenitori trasparenti tipizzati (mai border: none ereditato sui figli!) */
    QWidget#genTransparentBox,
    QWidget#pmsTransparentBox,
    QWidget#pmsFieldBlock,
    QWidget#inner_left_widget,
    QWidget#genLeftColumn,
    QWidget#genRightColumn {
        background-color: transparent;
    }
    QLabel#pmsFieldLabel {
        color: #334155;
        font-size: 12px;
        font-weight: 600;
        background-color: transparent;
        border: none;
    }

    /* ScrollArea & Splitter */
    QScrollArea#genLeftScroll {
        background-color: transparent;
        border: none;
    }
    QSplitter#genWorkspaceSplitter::handle {
        background-color: #CBD5E1;
        width: 4px;
        margin: 10px 4px;
        border-radius: 2px;
    }
    QSplitter#genWorkspaceSplitter::handle:hover {
        background-color: #64748B;
    }

    /* Campi di input: contrasto WCAG AA, bordi nitidi e rimozione cap globale max-width */
    QWidget#GeneratorTab QLineEdit,
    QWidget#GeneratorTab QComboBox,
    QWidget#GeneratorTab QDoubleSpinBox,
    QWidget#GeneratorTab QSpinBox,
    QWidget#GeneratorTab QDateEdit,
    QWidget#GeneratorTab QTimeEdit,
    QWidget#GeneratorTab QDateTimeEdit {
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 4px 8px;
        min-height: 22px;
        min-width: 0px;
        max-width: 16777215px;
        font-size: 13px;
        font-weight: normal;
        selection-background-color: #DBEAFE;
        selection-color: #0F172A;
    }
    QWidget#GeneratorTab QLineEdit:hover,
    QWidget#GeneratorTab QComboBox:hover,
    QWidget#GeneratorTab QDoubleSpinBox:hover,
    QWidget#GeneratorTab QSpinBox:hover,
    QWidget#GeneratorTab QDateEdit:hover,
    QWidget#GeneratorTab QTimeEdit:hover {
        border-color: #475569;
    }
    QWidget#GeneratorTab QLineEdit:focus,
    QWidget#GeneratorTab QComboBox:focus,
    QWidget#GeneratorTab QDoubleSpinBox:focus,
    QWidget#GeneratorTab QSpinBox:focus,
    QWidget#GeneratorTab QDateEdit:focus,
    QWidget#GeneratorTab QTimeEdit:focus,
    QWidget#GeneratorTab QTextEdit:focus,
    QWidget#GeneratorTab QPlainTextEdit:focus {
        border: 2px solid #0284C7;
        padding: 3px 7px;
        background-color: #FFFFFF;
    }
    QWidget#GeneratorTab QLineEdit:disabled,
    QWidget#GeneratorTab QComboBox:disabled,
    QWidget#GeneratorTab QDoubleSpinBox:disabled,
    QWidget#GeneratorTab QSpinBox:disabled,
    QWidget#GeneratorTab QDateEdit:disabled,
    QWidget#GeneratorTab QTimeEdit:disabled {
        background-color: #F1F5F9;
        color: #64748B;
        border-color: #CBD5E1;
    }
    QWidget#GeneratorTab QLineEdit[validationState="error"],
    QWidget#GeneratorTab QComboBox[validationState="error"] {
        background-color: #FEF2F2;
        border: 2px solid #DC2626;
        padding: 3px 7px;
    }
    QWidget#GeneratorTab QLineEdit[validationState="warning"],
    QWidget#GeneratorTab QComboBox[validationState="warning"] {
        background-color: #FFFBEB;
        border: 2px solid #D97706;
        padding: 3px 7px;
    }
    QWidget#GeneratorTab QLineEdit[validationState="valid"] {
        border: 1.5px solid #15803D;
        background-color: #F0FDF4;
    }

    QWidget#GeneratorTab QDateEdit QLineEdit,
    QWidget#GeneratorTab QTimeEdit QLineEdit,
    QWidget#GeneratorTab QDateTimeEdit QLineEdit,
    QWidget#GeneratorTab QDoubleSpinBox QLineEdit,
    QWidget#GeneratorTab QSpinBox QLineEdit {
        padding: 0px 2px;
        margin: 0px;
        border: none;
        background-color: transparent;
        min-height: 18px;
    }

    QWidget#GeneratorTab QTextEdit,
    QWidget#GeneratorTab QPlainTextEdit {
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 6px 9px;
        font-size: 13px;
        font-weight: normal;
    }

    QWidget#GeneratorTab QCheckBox {
        spacing: 8px;
        background-color: transparent;
        color: #0F172A;
        font-size: 13px;
    }
    QWidget#GeneratorTab QCheckBox:focus {
        color: #0369A1;
    }
    QWidget#GeneratorTab QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border-radius: 4px;
    }

    /* Gerarchia pulsanti coerente con PmsInsertDialog */
    QWidget#GeneratorTab QPushButton#primaryAction {
        background-color: #15803D;
        color: #FFFFFF;
        border: 1px solid #166534;
        border-bottom: 2px solid #14532D;
        border-radius: 7px;
        padding: 6px 16px;
        font-size: 13px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#primaryAction:hover {
        background-color: #166534;
    }
    QWidget#GeneratorTab QPushButton#primaryAction:pressed {
        background-color: #14532D;
        border-top: 2px solid #14532D;
        border-bottom: 1px solid #14532D;
    }
    QWidget#GeneratorTab QPushButton#primaryAction:disabled {
        background-color: #475569;
        color: #CBD5E1;
        border: 1px solid #334155;
    }

    QWidget#GeneratorTab QPushButton#headerGhostBtn {
        background-color: #1E3A5F;
        color: #F8FAFC;
        border: 1px solid #335C85;
        border-radius: 7px;
        padding: 6px 13px;
        font-size: 12.5px;
        font-weight: 600;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#headerGhostBtn:hover {
        background-color: #294D7A;
        border-color: #60A5FA;
    }

    QWidget#GeneratorTab QPushButton#secondaryAction {
        background-color: #EFF6FF;
        color: #1E40AF;
        border: 1px solid #93C5FD;
        border-bottom: 2px solid #60A5FA;
        border-radius: 6px;
        padding: 4px 11px;
        font-size: 12px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#secondaryAction:hover {
        background-color: #DBEAFE;
        border-color: #3B82F6;
    }
    QWidget#GeneratorTab QPushButton#secondaryAction:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }

    QWidget#GeneratorTab QPushButton#primaryBlueAction {
        background-color: #0284C7;
        color: #FFFFFF;
        border: 1px solid #0369A1;
        border-bottom: 2px solid #075985;
        border-radius: 6px;
        padding: 5px 13px;
        font-size: 12.5px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#primaryBlueAction:hover {
        background-color: #0369A1;
    }

    QWidget#GeneratorTab QPushButton#whatsappAction {
        background-color: #DCFCE7;
        color: #166534;
        border: 1px solid #86EFAC;
        border-bottom: 2px solid #4ADE80;
        border-radius: 6px;
        padding: 5px 13px;
        font-size: 12.5px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#whatsappAction:hover {
        background-color: #BBF7D0;
        border-color: #22C55E;
    }

    QWidget#GeneratorTab QPushButton#pmsAction {
        background-color: #0F2942;
        color: #FFFFFF;
        border: 1px solid #1E3A5F;
        border-bottom: 2px solid #081A2B;
        border-radius: 6px;
        padding: 5px 14px;
        font-size: 12.5px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#pmsAction:hover {
        background-color: #1E3A5F;
    }

    QWidget#GeneratorTab QPushButton#excelAction {
        background-color: #F0FDFA;
        color: #0F766E;
        border: 1px solid #5EEAD4;
        border-bottom: 2px solid #2DD4BF;
        border-radius: 6px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#excelAction:hover {
        background-color: #CCFBF1;
    }

    QWidget#GeneratorTab QPushButton#purpleAction {
        background-color: #F5F3FF;
        color: #5B21B6;
        border: 1px solid #C4B5FD;
        border-bottom: 2px solid #A78BFA;
        border-radius: 6px;
        padding: 4px 11px;
        font-size: 12px;
        font-weight: 700;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#purpleAction:hover {
        background-color: #EDE9FE;
        border-color: #8B5CF6;
    }

    QWidget#GeneratorTab QPushButton#ghostAction {
        background-color: #FFFFFF;
        color: #1E293B;
        border: 1px solid #94A3B8;
        border-bottom: 2px solid #64748B;
        border-radius: 6px;
        padding: 4px 11px;
        font-size: 12px;
        font-weight: 600;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#ghostAction:hover {
        background-color: #F8FAFC;
        border-color: #475569;
        color: #0F172A;
    }
    QWidget#GeneratorTab QPushButton#ghostAction:checked {
        background-color: #FEF3C7;
        color: #92400E;
        border: 1px solid #F59E0B;
        border-bottom: 2px solid #D97706;
        font-weight: 700;
    }
    QWidget#GeneratorTab QPushButton#ghostAction:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }

    QWidget#GeneratorTab QPushButton#dangerGhostAction {
        background-color: #FFFFFF;
        color: #991B1B;
        border: 1px solid #FCA5A5;
        border-bottom: 2px solid #F87171;
        border-radius: 6px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#dangerGhostAction:hover {
        background-color: #FEF2F2;
        border-color: #DC2626;
    }

    QWidget#GeneratorTab QPushButton#genHeaderToggleBtn {
        background-color: #F8FAFC;
        color: #334155;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 3px 9px;
        font-size: 11.5px;
        font-weight: 600;
        min-height: 20px;
    }
    QWidget#GeneratorTab QPushButton#genHeaderToggleBtn:hover {
        background-color: #EFF6FF;
        color: #1E40AF;
        border-color: #93C5FD;
    }

    QWidget#GeneratorTab QPushButton#disclosureToggle {
        text-align: left;
        background-color: #F8FAFC;
        color: #334155;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        padding: 5px 10px;
        font-size: 12px;
        font-weight: 600;
    }
    QWidget#GeneratorTab QPushButton#disclosureToggle:hover {
        background-color: #F1F5F9;
        border-color: #94A3B8;
        color: #0F172A;
    }
    QWidget#GeneratorTab QPushButton#disclosureToggle:checked {
        background-color: #EFF6FF;
        border-color: #93C5FD;
        color: #1E40AF;
        font-weight: 700;
    }

    QWidget#GeneratorTab QPushButton#clearIconBtn {
        background-color: #FFFFFF;
        color: #475569;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 2px 6px;
        font-size: 13px;
        font-weight: 700;
        min-height: 22px;
        min-width: 26px;
    }
    QWidget#GeneratorTab QPushButton#clearIconBtn:hover {
        background-color: #FEE2E2;
        color: #991B1B;
        border-color: #FCA5A5;
    }

    QWidget#GeneratorTab QPushButton#compactIconBtn {
        background-color: #FFFFFF;
        color: #334155;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 2px 7px;
        font-size: 11.5px;
        font-weight: 700;
        min-height: 22px;
        min-width: 26px;
    }
    QWidget#GeneratorTab QPushButton#compactIconBtn:hover {
        background-color: #EFF6FF;
        color: #1E40AF;
        border-color: #93C5FD;
    }

    QWidget#GeneratorTab QPushButton#formatToolBtn {
        background-color: #FFFFFF;
        color: #1E293B;
        border: 1px solid #CBD5E1;
        border-radius: 5px;
        padding: 2px 7px;
        font-size: 12px;
        min-height: 22px;
    }
    QWidget#GeneratorTab QPushButton#formatToolBtn:hover {
        background-color: #F1F5F9;
        border-color: #64748B;
    }
    """
