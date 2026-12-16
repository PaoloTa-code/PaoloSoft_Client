"""Kit di design condiviso per tutte le pagine Impostazioni PaoloSoft (`features/settings_ui_kit.py`).

Fornisce la palette Hospitality Navy & Slate WCAG AA, il foglio di stile scoped `#SettingsTab`,
le card elevate con barra d'accento laterale e divulgazione progressiva (`SettingsSectionCard`),
la shell con barra azioni superiore fissa e corpo scorrevole (`build_settings_page_shell`),
banner informativi (`SettingsInfoBanner`), pillole di stato e guardia rotellina per combobox/spinbox.

Posizionato in `features/` (senza importare `ui.*`) così da essere riutilizzabile sia da
`ui/settings/` sia dalle pagine impostazioni dei moduli `features/*/ui/` nel pieno rispetto
dell'architettura esagonale del Thin Client.
"""
from __future__ import annotations

import os
from typing import Optional, Sequence

from PyQt6.QtCore import QEvent, QObject, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

SETTINGS_COLORS: dict[str, str] = {
    "navy_dark": "#0F2942",
    "navy_mid": "#1E3A5F",
    "bg_canvas": "#F1F5F9",
    "surface": "#FFFFFF",
    "surface_soft": "#F8FAFC",
    "border": "#CBD5E1",
    "border_soft": "#E2E8F0",
    "text_primary": "#0F172A",
    "text_secondary": "#475569",
    "text_muted": "#64748B",
    "accent_sky": "#0284C7",
    "accent_teal": "#0F766E",
    "accent_indigo": "#1D4ED8",
    "accent_purple": "#7C3AED",
    "accent_amber": "#D97706",
    "accent_slate": "#475569",
    "primary_green": "#15803D",
    "primary_green_hover": "#166534",
    "danger_bg": "#FEF2F2",
    "danger_fg": "#B91C1C",
    "danger_border": "#FECACA",
}


def tinted_svg_icon(svg_path: str, color_hex: str, size: int = 16) -> QIcon:
    """Colora dinamicamente un'icona SVG preservando il canale alfa per coerenza WCAG (`tinted_svg_icon`).

    Args:
        svg_path (str): Percorso assoluto del file SVG sorgente.
        color_hex (str): Colore esadecimale di tintura (es. `'#FFFFFF'`, `'#1E40AF'`).
        size (int): Dimensione quadrata in pixel dell'icona risultante.

    Returns:
        QIcon: Icona renderizzata e tinta, oppure `QIcon()` se il file non esiste.
    """
    if not svg_path or not os.path.isfile(svg_path):
        return QIcon()
    base = QIcon(svg_path).pixmap(QSize(size, size))
    if base.isNull():
        return QIcon()
    tinted = QPixmap(base.size())
    tinted.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tinted)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
    painter.drawPixmap(0, 0, base)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(tinted.rect(), QColor(color_hex))
    painter.end()
    return QIcon(tinted)


def apply_status_pill_style(label: QLabel, tone: str = "neutral", *, compact: bool = False) -> None:
    """Applica uno stile pillola ad alto contrasto WCAG AA a una `QLabel` di stato (`apply_status_pill_style`).

    Args:
        label (QLabel): Etichetta da stilizzare come badge/pillola.
        tone (str): Tono semantico (`'success'`, `'warning'`, `'danger'`, `'info'`, `'purple'`, `'teal'`, `'navy'`, `'neutral'`).
        compact (bool): Se `True`, utilizza spaziatura ridotta adatta a testate e toolbar.
    """
    palettes = {
        "success": ("#DCFCE7", "#166534", "#86EFAC"),
        "warning": ("#FEF3C7", "#92400E", "#F59E0B"),
        "danger": ("#FEE2E2", "#991B1B", "#FCA5A5"),
        "info": ("#DBEAFE", "#1E40AF", "#93C5FD"),
        "purple": ("#EDE9FE", "#5B21B6", "#C4B5FD"),
        "teal": ("#CCFBF1", "#115E59", "#5EEAD4"),
        "navy": ("#1E3A5F", "#F8FAFC", "#335C85"),
        "neutral": ("#F1F5F9", "#334155", "#CBD5E1"),
    }
    bg, fg, border = palettes.get(tone, palettes["neutral"])
    pad = "2px 9px" if compact else "4px 11px"
    font_sz = "11px" if compact else "11.5px"
    label.setStyleSheet(
        f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
        f"border-radius: 10px; padding: {pad}; font-size: {font_sz}; font-weight: 700;"
    )


def configure_responsive_combo(combo: QComboBox, *, min_chars: int = 8) -> QComboBox:
    """Configura una `QComboBox` affinché testi lunghi non forzino overflow orizzontali (`configure_responsive_combo`).

    Args:
        combo (QComboBox): Menu a tendina da configurare.
        min_chars (int): Lunghezza minima suggerita in caratteri per il calcolo `sizeHint`.

    Returns:
        QComboBox: La stessa combobox configurata.
    """
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(min_chars)
    combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return combo


def make_field_block(
    label_text: str,
    widget: QWidget,
    *,
    hint: Optional[str] = None,
) -> QWidget:
    """Crea un blocco verticale etichetta-sopra-campo con associazione accessibile (`make_field_block`).

    Args:
        label_text (str): Etichetta descrittiva del campo.
        widget (QWidget): Controllo di input associato.
        hint (Optional[str]): Eventuale breve didascalia esplicativa sotto il campo.

    Returns:
        QWidget: Contenitore verticale compatto pronto per griglie ordinate.
    """
    box = QWidget()
    box.setObjectName("settingsTransparentBox")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)

    lbl = QLabel(label_text)
    lbl.setObjectName("settingsFieldLabel")
    lbl.setWordWrap(True)
    if isinstance(widget, QWidget):
        lbl.setBuddy(widget)
        if not widget.accessibleName():
            widget.setAccessibleName(label_text.rstrip(" :*"))
    lay.addWidget(lbl)
    lay.addWidget(widget)

    if hint:
        hint_lbl = QLabel(hint)
        hint_lbl.setWordWrap(True)
        hint_lbl.setObjectName("settingsFieldHint")
        lay.addWidget(hint_lbl)
    return box


class _SettingsWheelGuard(QObject):
    """Filtro eventi Qt che impedisce modifiche accidentali su ComboBox/SpinBox con la rotellina (`_SettingsWheelGuard`)."""

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Ignora gli eventi rotellina su widget senza focus inoltrandoli allo scroll genitore (`eventFilter`).

        Args:
            obj (QObject): Controllo che riceve l'evento.
            event (QEvent): Evento Qt intercettato.

        Returns:
            bool: `True` se l'evento rotellina è stato bloccato per sicurezza.
        """
        if event.type() == QEvent.Type.Wheel and isinstance(obj, (QComboBox, QAbstractSpinBox)):
            if not obj.hasFocus():
                event.ignore()
                return True
        return False


def install_settings_wheel_guard(root_widget: QWidget) -> _SettingsWheelGuard:
    """Applica il filtro anti-scroll accidentale a tutte le ComboBox e SpinBox figlie (`install_settings_wheel_guard`).

    Args:
        root_widget (QWidget): Contenitore radice della pagina impostazioni.

    Returns:
        _SettingsWheelGuard: Istanza del filtro installato e agganciata come figlio Qt di `root_widget`.
    """
    guard = _SettingsWheelGuard(root_widget)
    for child in root_widget.findChildren((QComboBox, QAbstractSpinBox)):
        child.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        child.installEventFilter(guard)
    return guard


class SettingsInfoBanner(QFrame):
    """Banner informativo/avviso compatto con barra laterale semantica e alto contrasto WCAG (`SettingsInfoBanner`).

    Attributes:
        text_lbl (QLabel): Etichetta testuale con word-wrap del banner.
    """

    def __init__(
        self,
        text: str,
        *,
        tone: str = "info",
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza un banner informativo stilizzato (`__init__`).

        Args:
            text (str): Contenuto testuale (supporta HTML semplice come `<b>`).
            tone (str): Tono semantico (`'info'`, `'success'`, `'warning'`, `'danger'`, `'neutral'`).
            parent (Optional[QWidget]): Widget padre opzionale.
        """
        super().__init__(parent)
        self.setObjectName("settingsInfoBanner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        lay.setSpacing(8)

        self.text_lbl = QLabel(text)
        self.text_lbl.setWordWrap(True)
        self.text_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.text_lbl, 1)
        self.set_tone(tone)

    def set_tone(self, tone: str) -> None:
        """Aggiorna il tema cromatico del banner (`set_tone`).

        Args:
            tone (str): Tono semantico desiderato (`'info'`, `'success'`, `'warning'`, `'danger'`, `'neutral'`).
        """
        styles = {
            "info": ("#F0F9FF", "#0C4A6E", "#BAE6FD", "#0284C7"),
            "success": ("#F0FDF4", "#166534", "#BBF7D0", "#15803D"),
            "warning": ("#FFFBEB", "#92400E", "#FDE68A", "#D97706"),
            "danger": ("#FEF2F2", "#991B1B", "#FECACA", "#DC2626"),
            "neutral": ("#F8FAFC", "#334155", "#E2E8F0", "#64748B"),
        }
        bg, fg, border, accent = styles.get(tone, styles["info"])
        self.setStyleSheet(
            f"QFrame#settingsInfoBanner {{ background-color: {bg}; border: 1px solid {border}; "
            f"border-left: 3px solid {accent}; border-radius: 6px; }}"
        )
        self.text_lbl.setStyleSheet(
            f"color: {fg}; font-size: 11.5px; font-weight: normal; background-color: transparent; border: none;"
        )

    def setText(self, text: str) -> None:  # noqa: N802
        """Aggiorna il testo visualizzato nel banner (`setText`).

        Args:
            text (str): Nuovo testo del banner.
        """
        self.text_lbl.setText(text)


class SettingsSectionCard(QFrame):
    """Card bianca elevata con barra d'accento laterale, sottotitolo e divulgazione progressiva (`SettingsSectionCard`).

    Sostituisce i `QGroupBox` grezzi eliminando il bug mnemonico di `&` e il cascading di
    `font-weight: bold` sui campi figli, offrendo un'API compatibile (`setTitle`, `title`,
    `body_layout`, `set_expanded`).

    Attributes:
        title_lbl (QLabel): Etichetta titolo della card.
        subtitle_lbl (Optional[QLabel]): Eventuale sottotitolo esplicativo sotto il titolo.
        body_widget (QWidget): Contenitore del corpo della card.
        body_layout (QVBoxLayout): Layout verticale interno per i controlli della card.
        collapse_btn (Optional[QPushButton]): Pulsante opzionale `Comprimi`/`Espandi`.
    """

    def __init__(
        self,
        title: str,
        *,
        accent_color: str = "#0284C7",
        subtitle: Optional[str] = None,
        badge_widget: Optional[QWidget] = None,
        header_actions: Optional[Sequence[QWidget]] = None,
        collapsible: bool = False,
        collapsed: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la card di sezione per le Impostazioni (`__init__`).

        Args:
            title (str): Titolo principale della sezione.
            accent_color (str): Colore esadecimale della barra d'accento sinistra.
            subtitle (Optional[str]): Breve sottotitolo descrittivo opzionale.
            badge_widget (Optional[QWidget]): Eventuale pillola di stato accanto al titolo.
            header_actions (Optional[Sequence[QWidget]]): Eventuali pulsanti allineati a destra in testata.
            collapsible (bool): Se `True`, aggiunge un pulsante di divulgazione progressiva.
            collapsed (bool): Stato iniziale compresso quando `collapsible=True`.
            parent (Optional[QWidget]): Widget padre opzionale.
        """
        super().__init__(parent)
        self.setObjectName("settingsCard")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._accent_color = accent_color

        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 13, 16, 14)
        outer.setSpacing(10)

        hdr_row = QHBoxLayout()
        hdr_row.setContentsMargins(0, 0, 0, 0)
        hdr_row.setSpacing(8)

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(3)

        title_line = QHBoxLayout()
        title_line.setContentsMargins(0, 0, 0, 0)
        title_line.setSpacing(8)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(
            f"color: #0F172A; font-size: 13.5px; font-weight: 700; "
            f"padding-left: 10px; border-left: 3px solid {accent_color}; background-color: transparent;"
        )
        title_line.addWidget(self.title_lbl)

        if badge_widget is not None:
            title_line.addWidget(badge_widget, 0, Qt.AlignmentFlag.AlignVCenter)
        title_line.addStretch(1)
        title_col.addLayout(title_line)

        self.subtitle_lbl: Optional[QLabel] = None
        if subtitle:
            self.subtitle_lbl = QLabel(subtitle)
            self.subtitle_lbl.setWordWrap(True)
            self.subtitle_lbl.setStyleSheet(
                "color: #475569; font-size: 11.5px; font-weight: normal; "
                "padding-left: 13px; background-color: transparent;"
            )
            title_col.addWidget(self.subtitle_lbl)

        hdr_row.addLayout(title_col, 1)

        for act in header_actions or ():
            hdr_row.addWidget(act, 0, Qt.AlignmentFlag.AlignVCenter)

        self.collapse_btn: Optional[QPushButton] = None
        if collapsible:
            self.collapse_btn = QPushButton()
            self.collapse_btn.setObjectName("settingsCollapseBtn")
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
        self.body_widget.setObjectName("settingsTransparentBox")
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(10)
        outer.addWidget(self.body_widget)

        if collapsible:
            self._on_collapse_toggled(not collapsed)

    def _on_collapse_toggled(self, expanded: bool) -> None:
        """Alterna visibilità del corpo card per divulgazione progressiva (`_on_collapse_toggled`).

        Args:
            expanded (bool): `True` per espandere il corpo, `False` per comprimerlo.
        """
        self._divider.setVisible(bool(expanded))
        self.body_widget.setVisible(bool(expanded))
        if self.collapse_btn is not None:
            self.collapse_btn.setText("▾ Nascondi" if expanded else "▸ Mostra opzioni")
            self.collapse_btn.setToolTip(
                "Comprimi questa sezione" if expanded else "Espandi per visualizzare e modificare le opzioni"
            )

    def set_expanded(self, expanded: bool) -> None:
        """Imposta programmaticamente lo stato espanso/compresso della card (`set_expanded`).

        Args:
            expanded (bool): Nuovo stato di visibilità.
        """
        if self.collapse_btn is not None:
            self.collapse_btn.setChecked(bool(expanded))
        else:
            self._divider.setVisible(bool(expanded))
            self.body_widget.setVisible(bool(expanded))

    def setTitle(self, title: str) -> None:  # noqa: N802
        """Aggiorna il titolo della card (`setTitle`).

        Args:
            title (str): Nuovo testo del titolo.
        """
        self.title_lbl.setText(title)

    def title(self) -> str:
        """Restituisce il titolo corrente della card (`title`).

        Returns:
            str: Testo del titolo corrente.
        """
        return self.title_lbl.text()


def build_settings_page_shell(
    title: str,
    subtitle: str = "",
    *,
    accent_color: str = "#0284C7",
    actions: Optional[Sequence[QWidget]] = None,
    badge_widget: Optional[QWidget] = None,
    scrollable: bool = True,
    parent: Optional[QWidget] = None,
) -> tuple[QWidget, QVBoxLayout, QLabel]:
    """Costruisce la shell standard di una pagina Impostazioni con barra superiore fissa e area contenuto (`build_settings_page_shell`).

    Garantisce che titolo, sottotitolo e azioni primarie (es. `Salva`) restino sempre visibili
    in cima alla pagina anche durante lo scorrimento verticale.

    Args:
        title (str): Titolo principale della pagina Impostazioni.
        subtitle (str): Breve descrizione contestuale della funzionalità.
        accent_color (str): Colore barra laterale dell'intestazione pagina.
        actions (Optional[Sequence[QWidget]]): Pulsanti di azione allineati a destra nella barra fissa.
        badge_widget (Optional[QWidget]): Eventuale pillola di stato accanto al titolo.
        scrollable (bool): Se `True`, incapsula il corpo in una `QScrollArea` senza scrollbar orizzontale.
        parent (Optional[QWidget]): Widget padre opzionale.

    Returns:
        tuple[QWidget, QVBoxLayout, QLabel]: Tripla `(page_widget, body_layout, title_label)`.
    """
    page = QWidget(parent)
    page.setObjectName("settingsPageRoot")
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)

    # Barra superiore fissa della pagina (sempre visibile durante lo scroll)
    top_bar = QFrame()
    top_bar.setObjectName("settingsPageTopBar")
    tb_lay = QHBoxLayout(top_bar)
    tb_lay.setContentsMargins(20, 12, 20, 12)
    tb_lay.setSpacing(12)

    title_col = QVBoxLayout()
    title_col.setContentsMargins(0, 0, 0, 0)
    title_col.setSpacing(2)

    t_line = QHBoxLayout()
    t_line.setContentsMargins(0, 0, 0, 0)
    t_line.setSpacing(8)

    title_lbl = QLabel(title)
    title_lbl.setStyleSheet(
        f"color: #0F172A; font-size: 15px; font-weight: 700; "
        f"padding-left: 10px; border-left: 4px solid {accent_color}; background-color: transparent;"
    )
    t_line.addWidget(title_lbl)

    if badge_widget is not None:
        t_line.addWidget(badge_widget, 0, Qt.AlignmentFlag.AlignVCenter)
    t_line.addStretch(1)
    title_col.addLayout(t_line)

    if subtitle:
        sub_lbl = QLabel(subtitle)
        sub_lbl.setWordWrap(True)
        sub_lbl.setStyleSheet(
            "color: #475569; font-size: 11.5px; padding-left: 14px; background-color: transparent;"
        )
        title_col.addWidget(sub_lbl)

    tb_lay.addLayout(title_col, 1)

    if actions:
        act_row = QHBoxLayout()
        act_row.setContentsMargins(0, 0, 0, 0)
        act_row.setSpacing(8)
        for btn in actions:
            act_row.addWidget(btn, 0, Qt.AlignmentFlag.AlignVCenter)
        tb_lay.addLayout(act_row, 0)

    outer.addWidget(top_bar)

    if scrollable:
        scroll = QScrollArea()
        scroll.setObjectName("settingsPageScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        container.setObjectName("settingsPageCanvas")
        body_layout = QVBoxLayout(container)
        body_layout.setContentsMargins(20, 16, 20, 22)
        body_layout.setSpacing(14)

        scroll.setWidget(container)
        outer.addWidget(scroll, 1)
    else:
        container = QWidget()
        container.setObjectName("settingsPageCanvas")
        body_layout = QVBoxLayout(container)
        body_layout.setContentsMargins(20, 16, 20, 18)
        body_layout.setSpacing(12)
        outer.addWidget(container, 1)

    return page, body_layout, title_lbl


def _check_icon_qss_url() -> str:
    """Restituisce il percorso `url(...)` dell'icona spunta bianca per `QCheckBox::indicator:checked` (`_check_icon_qss_url`).

    Returns:
        str: Dichiarazione CSS `image: url(...);` oppure stringa vuota se il file SVG non esiste.
    """
    from core.paths import resource_path

    svg_path = resource_path("assets/icons/check.svg")
    if svg_path and os.path.isfile(svg_path):
        clean = svg_path.replace("\\", "/")
        return f"image: url({clean});"
    return ""


def build_settings_stylesheet() -> str:
    """Restituisce il foglio di stile QSS unificato WCAG AA per il pannello Impostazioni (`build_settings_stylesheet`).

    Returns:
        str: Foglio di stile QSS coerente con `PmsInsertDialog` e `GeneratorTab`.
    """
    check_img = _check_icon_qss_url()
    return f"""
    QWidget#SettingsTab,
    QWidget#settingsPageRoot,
    QWidget#settingsPageCanvas,
    QScrollArea#settingsPageScroll {{
        background-color: #F1F5F9;
        color: #0F172A;
    }}
    QWidget#settingsTransparentBox,
    QFrame#settingsTransparentBox {{
        background-color: transparent;
        border: none;
    }}

    /* Header principale Hospitality Navy di SettingsTab */
    QFrame#settingsMasterHeader {{
        background-color: #0F2942;
        border: none;
        border-bottom: 1px solid #0B1F33;
    }}

    /* Sidebar navigazione sinistra */
    QFrame#settingsSidebar {{
        background-color: #FFFFFF;
        border: none;
        border-right: 1px solid #CBD5E1;
    }}
    QLineEdit#settingsSearchInput {{
        background-color: #F8FAFC;
        color: #0F172A;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        padding: 7px 10px;
        font-size: 12px;
        min-height: 20px;
    }}
    QLineEdit#settingsSearchInput:focus {{
        background-color: #FFFFFF;
        border: 1.5px solid #0284C7;
    }}
    QTreeWidget#settingsNavTree {{
        background-color: #FFFFFF;
        border: none;
        outline: 0;
        font-size: 12.5px;
        color: #1E293B;
    }}
    QTreeWidget#settingsNavTree::branch,
    QTreeWidget#settingsNavTree::branch:selected,
    QTreeWidget#settingsNavTree::branch:hover {{
        background-color: transparent;
        border: none;
    }}
    QTreeWidget#settingsNavTree::item {{
        padding: 7px 10px;
        border-radius: 6px;
        border: none;
        margin: 1px 6px;
    }}
    QTreeWidget#settingsNavTree::item:hover:!selected {{
        background-color: #F1F5F9;
        color: #0F2942;
    }}
    QTreeWidget#settingsNavTree::item:selected {{
        background-color: #DBEAFE;
        color: #0F2942;
        font-weight: 700;
        border: none;
    }}

    /* Master QTabWidget pane pulito */
    QTabWidget#settingsMasterTabs::pane {{
        border: none;
        background-color: #F1F5F9;
    }}

    /* Barra superiore fissa di ogni sottopagina */
    QFrame#settingsPageTopBar {{
        background-color: #FFFFFF;
        border: none;
        border-bottom: 1px solid #CBD5E1;
    }}

    /* Card elevate e sub-card */
    QFrame#settingsCard {{
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 9px;
    }}
    QFrame#settingsSubCard {{
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 7px;
    }}

    /* Etichette campi */
    QLabel#settingsFieldLabel {{
        color: #334155;
        font-size: 11.5px;
        font-weight: 600;
        background-color: transparent;
    }}
    QLabel#settingsFieldHint {{
        color: #64748B;
        font-size: 11px;
        font-weight: normal;
        background-color: transparent;
    }}

    /* Controlli di input uniformi e accessibili */
    QWidget#SettingsTab QLineEdit,
    QWidget#SettingsTab QComboBox,
    QWidget#SettingsTab QSpinBox,
    QWidget#SettingsTab QDoubleSpinBox,
    QWidget#SettingsTab QTimeEdit,
    QWidget#SettingsTab QDateEdit,
    QWidget#SettingsTab QTextEdit,
    QWidget#SettingsTab QPlainTextEdit,
    QWidget#settingsPageRoot QLineEdit,
    QWidget#settingsPageRoot QComboBox,
    QWidget#settingsPageRoot QSpinBox,
    QWidget#settingsPageRoot QDoubleSpinBox,
    QWidget#settingsPageRoot QTimeEdit,
    QWidget#settingsPageRoot QDateEdit,
    QWidget#settingsPageRoot QTextEdit,
    QWidget#settingsPageRoot QPlainTextEdit {{
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 5px 9px;
        font-size: 12.5px;
        font-weight: normal;
        min-height: 20px;
    }}
    QWidget#SettingsTab QLineEdit:focus,
    QWidget#SettingsTab QComboBox:focus,
    QWidget#SettingsTab QSpinBox:focus,
    QWidget#SettingsTab QDoubleSpinBox:focus,
    QWidget#SettingsTab QTimeEdit:focus,
    QWidget#SettingsTab QTextEdit:focus,
    QWidget#SettingsTab QPlainTextEdit:focus,
    QWidget#settingsPageRoot QLineEdit:focus,
    QWidget#settingsPageRoot QComboBox:focus,
    QWidget#settingsPageRoot QSpinBox:focus,
    QWidget#settingsPageRoot QDoubleSpinBox:focus,
    QWidget#settingsPageRoot QTimeEdit:focus,
    QWidget#settingsPageRoot QTextEdit:focus,
    QWidget#settingsPageRoot QPlainTextEdit:focus {{
        border: 1.5px solid #0284C7;
        background-color: #FFFFFF;
    }}
    QWidget#SettingsTab QLineEdit:disabled,
    QWidget#SettingsTab QComboBox:disabled,
    QWidget#SettingsTab QSpinBox:disabled,
    QWidget#SettingsTab QDoubleSpinBox:disabled,
    QWidget#settingsPageRoot QLineEdit:disabled,
    QWidget#settingsPageRoot QComboBox:disabled,
    QWidget#settingsPageRoot QSpinBox:disabled,
    QWidget#settingsPageRoot QDoubleSpinBox:disabled {{
        background-color: #F1F5F9;
        color: #64748B;
        border-color: #E2E8F0;
    }}

    QWidget#SettingsTab QCheckBox,
    QWidget#settingsPageRoot QCheckBox {{
        color: #0F172A;
        font-size: 12.5px;
        font-weight: normal;
        spacing: 8px;
        background-color: transparent;
    }}
    QWidget#SettingsTab QCheckBox::indicator,
    QWidget#settingsPageRoot QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border: 1.5px solid #94A3B8;
        border-radius: 4px;
        background-color: #FFFFFF;
    }}
    QWidget#SettingsTab QCheckBox::indicator:hover,
    QWidget#settingsPageRoot QCheckBox::indicator:hover {{
        border-color: #0284C7;
    }}
    QWidget#SettingsTab QCheckBox::indicator:checked,
    QWidget#settingsPageRoot QCheckBox::indicator:checked {{
        background-color: #0284C7;
        border-color: #0284C7;
        {check_img}
    }}
    QWidget#SettingsTab QCheckBox::indicator:disabled,
    QWidget#settingsPageRoot QCheckBox::indicator:disabled {{
        background-color: #F1F5F9;
        border-color: #CBD5E1;
    }}

    /* Tabelle moderne */
    QWidget#SettingsTab QTableWidget,
    QWidget#settingsPageRoot QTableWidget {{
        background-color: #FFFFFF;
        alternate-background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        gridline-color: #E2E8F0;
        selection-background-color: #DBEAFE;
        selection-color: #0F2942;
        font-size: 12.5px;
    }}
    QWidget#SettingsTab QHeaderView::section,
    QWidget#settingsPageRoot QHeaderView::section {{
        background-color: #F8FAFC;
        color: #334155;
        font-weight: 700;
        font-size: 11.5px;
        padding: 7px 10px;
        border: none;
        border-bottom: 1px solid #CBD5E1;
        border-right: 1px solid #E2E8F0;
    }}

    /* Liste catalogo moderne stile gestionale Hospitality (senza griglia DB né ID numerici) */
    QWidget#SettingsTab QTableWidget#settingsCatalogList,
    QWidget#settingsPageRoot QTableWidget#settingsCatalogList {{
        background-color: #FFFFFF;
        alternate-background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        gridline-color: transparent;
        outline: 0;
        selection-background-color: #EFF6FF;
        selection-color: #0F2942;
    }}
    QWidget#SettingsTab QTableWidget#settingsCatalogList::item,
    QWidget#settingsPageRoot QTableWidget#settingsCatalogList::item {{
        border: none;
        border-bottom: 1px solid #F1F5F9;
        padding: 0px;
    }}
    QWidget#SettingsTab QTableWidget#settingsCatalogList::item:hover:!selected,
    QWidget#settingsPageRoot QTableWidget#settingsCatalogList::item:hover:!selected {{
        background-color: #F8FAFC;
    }}
    QWidget#SettingsTab QTableWidget#settingsCatalogList::item:selected,
    QWidget#settingsPageRoot QTableWidget#settingsCatalogList::item:selected {{
        background-color: #EFF6FF;
        border-bottom: 1px solid #BFDBFE;
    }}
    QPushButton#settingsRowActionBtn {{
        background-color: #F8FAFC;
        color: #1E40AF;
        border: 1px solid #E2E8F0;
        border-radius: 6px;
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 600;
        min-height: 18px;
    }}
    QPushButton#settingsRowActionBtn:hover {{
        background-color: #DBEAFE;
        border-color: #93C5FD;
        color: #0F2942;
    }}
    QPushButton#settingsRowDangerBtn {{
        background-color: #FFFFFF;
        color: #94A3B8;
        border: 1px solid #E2E8F0;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 11.5px;
        font-weight: 600;
        min-height: 18px;
    }}
    QPushButton#settingsRowDangerBtn:hover {{
        background-color: #FEE2E2;
        border-color: #FECACA;
        color: #B91C1C;
    }}

    /* Liste (checklist reparti, articoli POS) */
    QWidget#SettingsTab QListWidget,
    QWidget#settingsPageRoot QListWidget {{
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 4px;
        font-size: 12px;
        color: #0F172A;
    }}
    QWidget#SettingsTab QListWidget::item,
    QWidget#settingsPageRoot QListWidget::item {{
        padding: 4px 6px;
        border-radius: 4px;
    }}
    QWidget#SettingsTab QListWidget::item:selected,
    QWidget#settingsPageRoot QListWidget::item:selected {{
        background-color: #EFF6FF;
        color: #0F2942;
    }}

    /* Tab interni (lingue, reparti POS, template) */
    QWidget#SettingsTab QTabWidget::pane,
    QWidget#settingsPageRoot QTabWidget::pane {{
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        background-color: #FFFFFF;
        top: -1px;
    }}
    QWidget#SettingsTab QTabBar::tab,
    QWidget#settingsPageRoot QTabBar::tab {{
        background-color: #F1F5F9;
        color: #475569;
        border: 1px solid #CBD5E1;
        border-bottom: none;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
        padding: 6px 13px;
        margin-right: 3px;
        font-size: 12px;
        font-weight: 600;
    }}
    QWidget#SettingsTab QTabBar::tab:selected,
    QWidget#settingsPageRoot QTabBar::tab:selected {{
        background-color: #FFFFFF;
        color: #0F2942;
        border-top: 2px solid #0284C7;
    }}
    QWidget#SettingsTab QTabBar::tab:hover:!selected,
    QWidget#settingsPageRoot QTabBar::tab:hover:!selected {{
        background-color: #E2E8F0;
        color: #0F172A;
    }}

    /* Gerarchia pulsanti unificata */
    QPushButton#settingsPrimaryBtn {{
        background-color: #15803D;
        color: #FFFFFF;
        border: 1px solid #166534;
        border-radius: 6px;
        padding: 7px 16px;
        font-size: 12.5px;
        font-weight: 700;
        min-height: 20px;
    }}
    QPushButton#settingsPrimaryBtn:hover {{
        background-color: #166534;
    }}
    QPushButton#settingsPrimaryBtn:disabled {{
        background-color: #94A3B8;
        border-color: #94A3B8;
        color: #F8FAFC;
    }}

    QPushButton#settingsBlueBtn {{
        background-color: #0284C7;
        color: #FFFFFF;
        border: 1px solid #0369A1;
        border-radius: 6px;
        padding: 7px 15px;
        font-size: 12.5px;
        font-weight: 700;
        min-height: 20px;
    }}
    QPushButton#settingsBlueBtn:hover {{
        background-color: #0369A1;
    }}
    QPushButton#settingsBlueBtn:disabled {{
        background-color: #94A3B8;
        border-color: #94A3B8;
    }}

    QPushButton#settingsSecondaryBtn {{
        background-color: #EFF6FF;
        color: #1E40AF;
        border: 1px solid #BFDBFE;
        border-radius: 6px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 600;
        min-height: 18px;
    }}
    QPushButton#settingsSecondaryBtn:hover {{
        background-color: #DBEAFE;
        border-color: #93C5FD;
    }}
    QPushButton#settingsSecondaryBtn:disabled {{
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }}

    QPushButton#settingsGhostBtn,
    QPushButton#settingsCollapseBtn {{
        background-color: #F8FAFC;
        color: #334155;
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
        min-height: 18px;
    }}
    QPushButton#settingsGhostBtn:hover,
    QPushButton#settingsCollapseBtn:hover {{
        background-color: #E2E8F0;
        color: #0F172A;
    }}
    QPushButton#settingsGhostBtn:disabled {{
        background-color: #F8FAFC;
        color: #94A3B8;
        border-color: #E2E8F0;
    }}

    QPushButton#settingsDangerBtn {{
        background-color: #FEF2F2;
        color: #B91C1C;
        border: 1px solid #FECACA;
        border-radius: 6px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
        min-height: 18px;
    }}
    QPushButton#settingsDangerBtn:hover {{
        background-color: #FEE2E2;
        border-color: #FCA5A5;
    }}
    QPushButton#settingsDangerBtn:disabled {{
        background-color: #F8FAFC;
        color: #94A3B8;
        border-color: #E2E8F0;
    }}

    QPushButton#settingsWarningBtn {{
        background-color: #FEF3C7;
        color: #92400E;
        border: 1px solid #F59E0B;
        border-radius: 6px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 700;
        min-height: 18px;
    }}
    QPushButton#settingsWarningBtn:hover {{
        background-color: #FDE68A;
    }}
    QPushButton#settingsWarningBtn:disabled {{
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }}

    QPushButton#settingsChipBtn {{
        background-color: #F8FAFC;
        color: #0369A1;
        border: 1px solid #BAE6FD;
        border-radius: 5px;
        padding: 3px 8px;
        font-family: Consolas, 'Segoe UI', monospace;
        font-size: 11px;
        font-weight: 600;
    }}
    QPushButton#settingsChipBtn:hover {{
        background-color: #E0F2FE;
        border-color: #0284C7;
        color: #0C4A6E;
    }}

    QPushButton#settingsHeaderGhostBtn {{
        background-color: rgba(255, 255, 255, 0.10);
        color: #F8FAFC;
        border: 1px solid rgba(255, 255, 255, 0.22);
        border-radius: 6px;
        padding: 5px 11px;
        font-size: 11.5px;
        font-weight: 600;
    }}
    QPushButton#settingsHeaderGhostBtn:hover {{
        background-color: rgba(255, 255, 255, 0.18);
    }}

    /* GroupBox legacy residual fallback styling */
    QWidget#SettingsTab QGroupBox,
    QWidget#settingsPageRoot QGroupBox {{
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        margin-top: 12px;
        padding: 14px 14px 12px 14px;
        font-weight: 700;
        font-size: 12.5px;
        color: #0F172A;
    }}
    QWidget#SettingsTab QGroupBox::title,
    QWidget#settingsPageRoot QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 6px;
        background-color: #FFFFFF;
        color: #0F2942;
    }}
    """


__all__ = [
    "SETTINGS_COLORS",
    "SettingsInfoBanner",
    "SettingsSectionCard",
    "apply_status_pill_style",
    "build_settings_page_shell",
    "build_settings_stylesheet",
    "configure_responsive_combo",
    "install_settings_wheel_guard",
    "make_field_block",
    "tinted_svg_icon",
]
