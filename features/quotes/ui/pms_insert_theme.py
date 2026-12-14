"""Sistema di design, foglio di stile QSS WCAG e componenti riutilizzabili per `PmsInsertDialog` (`features/quotes/ui/pms_insert_theme.py`).

Definisce la palette cromatica coerente con PaoloSoft (`HomeTab`, `CheckinDesktopDialog`, PWA Check-in),
le regole QSS con selettori puntuali per evitare ereditarietà indesiderate su `QLabel`/`QLineEdit`,
la rimozione dei vincoli `max-width` del foglio globale, il filtro anti-scroll accidentale
(`WheelGuardFilter`) e i costruttori di card, pillole di stato e campi accessibili con `QLabel.setBuddy`.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QEvent, QObject, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

PMS_COLORS: dict[str, str] = {
    "canvas": "#F1F5F9",
    "surface": "#FFFFFF",
    "surface_alt": "#F8FAFC",
    "navy": "#0F2942",
    "navy_soft": "#1E3A5F",
    "text_primary": "#0F172A",
    "text_secondary": "#334155",
    "text_muted": "#475569",
    "border": "#CBD5E1",
    "border_subtle": "#E2E8F0",
    "focus": "#0284C7",
    "primary_cta": "#15803D",
    "primary_cta_hover": "#166534",
    "primary_cta_pressed": "#14532D",
    "accent_blue": "#1D4ED8",
    "accent_blue_hover": "#1E40AF",
    "accent_sky": "#0284C7",
    "info_bg": "#EFF6FF",
    "info_fg": "#1E40AF",
    "info_border": "#93C5FD",
    "success_bg": "#DCFCE7",
    "success_fg": "#166534",
    "success_border": "#86EFAC",
    "warn_bg": "#FFFBEB",
    "warn_fg": "#92400E",
    "warn_border": "#FCD34D",
    "danger_bg": "#FEF2F2",
    "danger_fg": "#991B1B",
    "danger_border": "#FCA5A5",
    "neutral_bg": "#F1F5F9",
    "neutral_fg": "#334155",
    "neutral_border": "#CBD5E1",
    "purple_bg": "#F3E8FF",
    "purple_fg": "#6B21A8",
    "purple_border": "#D8B4FE",
}

_PILL_PALETTES: dict[str, tuple[str, str, str]] = {
    "success": (PMS_COLORS["success_bg"], PMS_COLORS["success_fg"], PMS_COLORS["success_border"]),
    "info": (PMS_COLORS["info_bg"], PMS_COLORS["info_fg"], PMS_COLORS["info_border"]),
    "warning": (PMS_COLORS["warn_bg"], PMS_COLORS["warn_fg"], PMS_COLORS["warn_border"]),
    "danger": (PMS_COLORS["danger_bg"], PMS_COLORS["danger_fg"], PMS_COLORS["danger_border"]),
    "neutral": (PMS_COLORS["neutral_bg"], PMS_COLORS["neutral_fg"], PMS_COLORS["neutral_border"]),
    "purple": (PMS_COLORS["purple_bg"], PMS_COLORS["purple_fg"], PMS_COLORS["purple_border"]),
    "navy": ("#1E3A5F", "#FFFFFF", "#335C85"),
}


class WheelGuardFilter(QObject):
    """Filtro eventi Qt che impedisce modifiche accidentali via rotellina su campi non focalizzati (`WheelGuardFilter`)."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Intercetta gli eventi `Wheel` sui controlli input privi di focus (`eventFilter`).

        Args:
            watched (QObject): Controllo osservato dal filtro.
            event (QEvent): Evento Qt ricevuto.

        Returns:
            bool: `True` se l'evento rotellina è stato bloccato sul controllo non focalizzato.
        """
        if event.type() == QEvent.Type.Wheel and isinstance(
            watched, (QComboBox, QAbstractSpinBox, QDateEdit, QTimeEdit)
        ):
            if isinstance(watched, QComboBox) and watched.view() is not None and watched.view().isVisible():
                return False
            if not watched.hasFocus():
                event.ignore()
                return True
        return super().eventFilter(watched, event)


def install_wheel_guard(widget: QWidget, wheel_filter: WheelGuardFilter) -> None:
    """Applica il filtro anti-rotellina e `StrongFocus` a un controllo di input (`install_wheel_guard`).

    Args:
        widget (QWidget): Controllo Qt (`QComboBox`, `QSpinBox`, `QDateEdit`, ecc.).
        wheel_filter (WheelGuardFilter): Istanza condivisa del filtro eventi.
    """
    widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    widget.installEventFilter(wheel_filter)


def build_pms_dialog_stylesheet() -> str:
    """Costruisce il foglio di stile QSS completo e WCAG-compliant per `PmsInsertDialog` (`build_pms_dialog_stylesheet`).

    Sovrascrive i vincoli `max-width: 250px` del foglio globale dell'applicazione e usa selettori
    specifici (`#id`) affinché card e contenitori non alterino mai bordi o sfondi dei controlli figli.

    Returns:
        str: Regole QSS pronte per `QDialog.setStyleSheet(...)`.
    """
    return """
    QDialog#PmsInsertDialog {
        background-color: #F1F5F9;
        color: #0F172A;
        font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
        font-size: 13px;
    }

    /* Header Hospitality Navy */
    QFrame#pmsHeaderBar {
        background-color: #0F2942;
        border: none;
        border-bottom: 1px solid #1E3A5F;
    }
    QFrame#pmsHeaderBar QLabel {
        background-color: transparent;
        border: none;
    }

    /* Footer barra azioni fissa */
    QFrame#pmsFooterBar {
        background-color: #FFFFFF;
        border: none;
        border-top: 1px solid #CBD5E1;
    }

    /* Banner contestuali (conversione / duplicato) */
    QFrame#pmsConvBanner {
        background-color: #F0FDF4;
        border: 1px solid #86EFAC;
        border-left: 4px solid #15803D;
        border-radius: 8px;
    }
    QFrame#pmsConvBanner QLabel {
        background-color: transparent;
        border: none;
    }
    QFrame#pmsWarnBanner {
        background-color: #FFFBEB;
        border: 1px solid #FCD34D;
        border-left: 4px solid #D97706;
        border-radius: 8px;
    }
    QFrame#pmsWarnBanner QLabel {
        background-color: transparent;
        border: none;
    }

    /* Card elevate su canvas */
    QFrame#pmsCard {
        background-color: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
    }
    QFrame#pmsCard QLabel {
        background-color: transparent;
        border: none;
    }
    QFrame#pmsSubCard {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
    }
    QFrame#pmsSubCard QLabel {
        background-color: transparent;
        border: none;
    }
    QFrame#pmsFiscalGuardSafe {
        background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
    }
    QFrame#pmsFiscalGuardSafe QLabel {
        background-color: transparent;
        border: none;
    }
    QFrame#pmsFiscalGuardWarn {
        background-color: #FFFBEB;
        border: 1px solid #FCD34D;
        border-left: 3px solid #D97706;
        border-radius: 7px;
    }
    QFrame#pmsFiscalGuardWarn QLabel {
        background-color: transparent;
        border: none;
    }

    /* Contenitori trasparenti tipizzati (mai border: none ereditato sui figli!) */
    QWidget#pmsTransparentBox,
    QWidget#pmsFieldBlock {
        background-color: transparent;
    }
    QLabel#pmsFieldLabel {
        color: #334155;
        font-size: 12px;
        font-weight: 600;
        background-color: transparent;
        border: none;
    }

    /* Aree di scorrimento pulite */
    QScrollArea#pmsColumnScroll {
        background-color: transparent;
        border: none;
    }
    QWidget#pmsColumnContent {
        background-color: transparent;
    }
    QSplitter#pmsWorkspaceSplitter::handle {
        background-color: #CBD5E1;
        width: 4px;
        margin: 10px 3px;
        border-radius: 2px;
    }
    QSplitter#pmsWorkspaceSplitter::handle:hover {
        background-color: #64748B;
    }

    /* Campi di input: bordi nitidi, sfondo bianco e rimozione cap max-width: 250px globale */
    QDialog#PmsInsertDialog QLineEdit,
    QDialog#PmsInsertDialog QComboBox,
    QDialog#PmsInsertDialog QDoubleSpinBox,
    QDialog#PmsInsertDialog QSpinBox,
    QDialog#PmsInsertDialog QDateEdit,
    QDialog#PmsInsertDialog QTimeEdit {
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 4px 9px;
        min-height: 22px;
        max-width: 16777215px;
        font-size: 13px;
        font-weight: normal;
        selection-background-color: #DBEAFE;
        selection-color: #0F172A;
    }
    QDialog#PmsInsertDialog QLineEdit:hover,
    QDialog#PmsInsertDialog QComboBox:hover,
    QDialog#PmsInsertDialog QDoubleSpinBox:hover,
    QDialog#PmsInsertDialog QDateEdit:hover,
    QDialog#PmsInsertDialog QTimeEdit:hover {
        border-color: #475569;
    }
    QDialog#PmsInsertDialog QLineEdit:focus,
    QDialog#PmsInsertDialog QComboBox:focus,
    QDialog#PmsInsertDialog QDoubleSpinBox:focus,
    QDialog#PmsInsertDialog QDateEdit:focus,
    QDialog#PmsInsertDialog QTimeEdit:focus,
    QDialog#PmsInsertDialog QTextEdit:focus {
        border: 2px solid #0284C7;
        padding: 3px 8px;
        background-color: #FFFFFF;
    }
    QDialog#PmsInsertDialog QLineEdit:disabled,
    QDialog#PmsInsertDialog QComboBox:disabled,
    QDialog#PmsInsertDialog QDoubleSpinBox:disabled,
    QDialog#PmsInsertDialog QDateEdit:disabled,
    QDialog#PmsInsertDialog QTimeEdit:disabled {
        background-color: #F1F5F9;
        color: #64748B;
        border-color: #CBD5E1;
    }
    QDialog#PmsInsertDialog QLineEdit[validationState="error"],
    QDialog#PmsInsertDialog QComboBox[validationState="error"],
    QDialog#PmsInsertDialog QDoubleSpinBox[validationState="error"],
    QDialog#PmsInsertDialog QDateEdit[validationState="error"],
    QDialog#PmsInsertDialog QTimeEdit[validationState="error"] {
        background-color: #FEF2F2;
        border: 2px solid #DC2626;
        padding: 3px 8px;
    }
    QDialog#PmsInsertDialog QLineEdit[validationState="warning"],
    QDialog#PmsInsertDialog QComboBox[validationState="warning"],
    QDialog#PmsInsertDialog QDoubleSpinBox[validationState="warning"] {
        background-color: #FFFBEB;
        border: 2px solid #D97706;
        padding: 3px 8px;
    }
    QDialog#PmsInsertDialog QLineEdit[validationState="valid"] {
        border: 1.5px solid #15803D;
        background-color: #F0FDF4;
    }

    QDialog#PmsInsertDialog QDateEdit QLineEdit,
    QDialog#PmsInsertDialog QTimeEdit QLineEdit,
    QDialog#PmsInsertDialog QDoubleSpinBox QLineEdit,
    QDialog#PmsInsertDialog QSpinBox QLineEdit {
        padding: 0px 2px;
        margin: 0px;
        border: none;
        background-color: transparent;
        min-height: 18px;
    }

    QDialog#PmsInsertDialog QTextEdit {
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 7px 10px;
        font-size: 13px;
        font-weight: normal;
    }
    QDialog#PmsInsertDialog QTextEdit:read-only {
        background-color: #F8FAFC;
        color: #334155;
    }

    QDialog#PmsInsertDialog QCheckBox {
        spacing: 8px;
        background-color: transparent;
        color: #0F172A;
        font-size: 13px;
    }
    QDialog#PmsInsertDialog QCheckBox:focus {
        color: #0369A1;
    }
    QDialog#PmsInsertDialog QCheckBox::indicator {
        width: 17px;
        height: 17px;
        border-radius: 4px;
    }

    /* Pulsanti tipizzati */
    QDialog#PmsInsertDialog QPushButton#primaryCta {
        background-color: #15803D;
        color: #FFFFFF;
        border: 1px solid #166534;
        border-bottom: 2px solid #14532D;
        border-radius: 7px;
        padding: 8px 20px;
        font-size: 13.5px;
        font-weight: 700;
        min-height: 22px;
    }
    QDialog#PmsInsertDialog QPushButton#primaryCta:hover {
        background-color: #166534;
    }
    QDialog#PmsInsertDialog QPushButton#primaryCta:pressed {
        background-color: #14532D;
        border-top: 2px solid #14532D;
        border-bottom: 1px solid #14532D;
    }
    QDialog#PmsInsertDialog QPushButton#primaryCta:focus {
        border: 2px solid #0F2942;
    }
    QDialog#PmsInsertDialog QPushButton#primaryCta:disabled {
        background-color: #94A3B8;
        color: #F8FAFC;
        border: 1px solid #94A3B8;
    }

    QDialog#PmsInsertDialog QPushButton#secondaryAction {
        background-color: #EFF6FF;
        color: #1E40AF;
        border: 1px solid #93C5FD;
        border-bottom: 2px solid #60A5FA;
        border-radius: 6px;
        padding: 4px 12px;
        font-size: 12px;
        font-weight: 700;
        min-height: 22px;
    }
    QDialog#PmsInsertDialog QPushButton#secondaryAction:hover {
        background-color: #DBEAFE;
        border-color: #3B82F6;
    }
    QDialog#PmsInsertDialog QPushButton#secondaryAction:focus {
        border: 2px solid #1D4ED8;
    }
    QDialog#PmsInsertDialog QPushButton#secondaryAction:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }

    QDialog#PmsInsertDialog QPushButton#ghostAction {
        background-color: #FFFFFF;
        color: #1E293B;
        border: 1px solid #94A3B8;
        border-bottom: 2px solid #64748B;
        border-radius: 6px;
        padding: 6px 14px;
        font-size: 12.5px;
        font-weight: 600;
        min-height: 22px;
    }
    QDialog#PmsInsertDialog QPushButton#ghostAction:hover {
        background-color: #F8FAFC;
        border-color: #475569;
        color: #0F172A;
    }
    QDialog#PmsInsertDialog QPushButton#ghostAction:focus {
        border: 2px solid #0284C7;
    }
    QDialog#PmsInsertDialog QPushButton#ghostAction:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #E2E8F0;
    }

    QDialog#PmsInsertDialog QPushButton#compactIconBtn {
        background-color: #FFFFFF;
        color: #1E293B;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 13px;
        font-weight: 700;
        min-height: 22px;
        min-width: 30px;
    }
    QDialog#PmsInsertDialog QPushButton#compactIconBtn:hover {
        background-color: #F1F5F9;
        border-color: #475569;
    }
    QDialog#PmsInsertDialog QPushButton#compactIconBtn:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #CBD5E1;
    }

    QDialog#PmsInsertDialog QPushButton#clearIconBtn {
        background-color: #FFFFFF;
        color: #475569;
        border: 1px solid #94A3B8;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 14px;
        font-weight: 700;
        min-height: 22px;
        min-width: 30px;
    }
    QDialog#PmsInsertDialog QPushButton#clearIconBtn:hover {
        background-color: #FEE2E2;
        color: #991B1B;
        border-color: #FCA5A5;
    }

    QDialog#PmsInsertDialog QPushButton#disclosureToggle {
        text-align: left;
        background-color: #F8FAFC;
        color: #334155;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 600;
    }
    QDialog#PmsInsertDialog QPushButton#disclosureToggle:hover {
        background-color: #F1F5F9;
        border-color: #94A3B8;
        color: #0F172A;
    }
    QDialog#PmsInsertDialog QPushButton#disclosureToggle:checked {
        background-color: #EFF6FF;
        border-color: #93C5FD;
        color: #1E40AF;
        font-weight: 700;
    }
    QDialog#PmsInsertDialog QPushButton#disclosureToggle:focus {
        border: 2px solid #0284C7;
    }

    QDialog#PmsInsertDialog QPushButton#depositToggle {
        background-color: #F0FDF4;
        color: #166534;
        border: 1.5px solid #4ADE80;
        border-bottom: 2px solid #16A34A;
        border-radius: 7px;
        padding: 7px 14px;
        font-size: 13px;
        font-weight: 700;
        text-align: center;
    }
    QDialog#PmsInsertDialog QPushButton#depositToggle:hover {
        background-color: #DCFCE7;
        border-color: #16A34A;
    }
    QDialog#PmsInsertDialog QPushButton#depositToggle:checked {
        background-color: #15803D;
        color: #FFFFFF;
        border: 1.5px solid #166534;
        border-bottom: 2px solid #14532D;
    }
    QDialog#PmsInsertDialog QPushButton#depositToggle:checked:hover {
        background-color: #166534;
        color: #FFFFFF;
    }
    QDialog#PmsInsertDialog QPushButton#depositToggle:disabled {
        background-color: #F1F5F9;
        color: #94A3B8;
        border-color: #CBD5E1;
    }

    /* Tabelle addebiti POS leggibili */
    QDialog#PmsInsertDialog QTableWidget {
        background-color: #FFFFFF;
        alternate-background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        gridline-color: #E2E8F0;
        font-size: 12.5px;
        color: #0F172A;
    }
    QDialog#PmsInsertDialog QTableWidget::item {
        padding: 4px 8px;
    }
    QDialog#PmsInsertDialog QHeaderView::section {
        background-color: #F8FAFC;
        color: #334155;
        padding: 6px 8px;
        border: none;
        border-bottom: 1px solid #CBD5E1;
        border-right: 1px solid #E2E8F0;
        font-size: 11.5px;
        font-weight: 700;
    }

    /* Lista tag */
    QDialog#PmsInsertDialog QListWidget#pmsTagsList {
        background-color: #F8FAFC;
        border: 1px solid #CBD5E1;
        border-radius: 7px;
        padding: 4px;
        font-size: 12px;
        color: #0F172A;
    }
    QDialog#PmsInsertDialog QListWidget#pmsTagsList::item {
        padding: 4px 8px;
        margin: 2px;
        border-radius: 5px;
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
    }

    /* Barra di avanzamento */
    QDialog#PmsInsertDialog QProgressBar {
        border: 1px solid #CBD5E1;
        border-radius: 6px;
        text-align: center;
        background-color: #F1F5F9;
        font-weight: 700;
        font-size: 12px;
        color: #0F172A;
        min-height: 22px;
    }
    QDialog#PmsInsertDialog QProgressBar::chunk {
        background-color: #0284C7;
        border-radius: 5px;
    }

    /* Log tecnico */
    QDialog#PmsInsertDialog QPlainTextEdit#pmsStepLog {
        background-color: #0F172A;
        color: #E2E8F0;
        font-family: Consolas, "Courier New", monospace;
        font-size: 11.5px;
        border: 1px solid #1E293B;
        border-radius: 7px;
        padding: 8px;
    }
    """


def tinted_svg_icon(icon_path: str, color_hex: str, size: int = 16) -> QIcon:
    """Restituisce una `QIcon` SVG ricolorata con contrasto garantito WCAG (`tinted_svg_icon`).

    Evita che icone SVG con `stroke="currentColor"` vengano rese in nero puro su pulsanti
    colorati scuri o con contrasto insufficiente su sfondi chiari.

    Args:
        icon_path (str): Percorso assoluto del file SVG.
        color_hex (str): Colore esadecimale target (es. `'#FFFFFF'`, `'#1E40AF'`).
        size (int): Dimensione lato in pixel dell'icona renderizzata.

    Returns:
        QIcon: Icona pronta per `QPushButton.setIcon(...)`.
    """
    base_icon = QIcon(icon_path)
    src = base_icon.pixmap(QSize(size, size))
    if src.isNull():
        return base_icon
    tinted = QPixmap(src.size())
    tinted.fill(Qt.GlobalColor.transparent)
    painter = QPainter(tinted)
    try:
        painter.drawPixmap(0, 0, src)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(tinted.rect(), QColor(color_hex))
    finally:
        painter.end()
    return QIcon(tinted)


def apply_status_pill_style(label: QLabel, tone: str = "neutral", *, compact: bool = False) -> None:
    """Applica lo stile badge/pillola coerente con la palette WCAG del dialogo (`apply_status_pill_style`).

    Args:
        label (QLabel): Etichetta Qt da stilizzare come badge.
        tone (str): Tono semantico (`'success'`, `'info'`, `'warning'`, `'danger'`, `'neutral'`, `'purple'`, `'navy'`).
        compact (bool): Se `True`, usa padding compatto per micro-badge inline.
    """
    bg, fg, border = _PILL_PALETTES.get(tone, _PILL_PALETTES["neutral"])
    pad = "2px 8px" if compact else "4px 11px"
    fsize = "11px" if compact else "12px"
    label.setStyleSheet(
        f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
        f"border-radius: 10px; padding: {pad}; font-size: {fsize}; font-weight: 700;"
    )


def apply_field_validation_state(widget: QWidget, state: str = "normal") -> None:
    """Aggiorna la proprietà dinamica `validationState` di un controllo di input forzandone il refresh QSS (`apply_field_validation_state`).

    Args:
        widget (QWidget): Controllo di input (`QLineEdit`, `QComboBox`, ecc.).
        state (str): Stato di validazione (`'normal'`, `'valid'`, `'warning'`, `'error'`).
    """
    norm = state if state in ("normal", "valid", "warning", "error") else "normal"
    if widget.property("validationState") == norm:
        return
    widget.setProperty("validationState", norm)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


def make_section_card(
    title: str,
    *,
    accent_color: str = "#0284C7",
    subtitle: Optional[str] = None,
    badge_widget: Optional[QWidget] = None,
    header_actions: Optional[list[QWidget]] = None,
) -> tuple[QFrame, QVBoxLayout]:
    """Crea una card bianca elevata con intestazione tipografica, barra d'accento e contenuto ordinato (`make_section_card`).

    Args:
        title (str): Titolo principale della sezione.
        accent_color (str): Colore esadecimale della barra laterale sinistra del titolo.
        subtitle (Optional[str]): Breve sottotitolo esplicativo opzionale sotto al titolo.
        badge_widget (Optional[QWidget]): Badge/pillola di stato opzionale accanto al titolo.
        header_actions (Optional[list[QWidget]]): Eventuali pulsanti di azione allineati a destra nell'intestazione.

    Returns:
        tuple[QFrame, QVBoxLayout]: Coppia `(card_frame, body_layout)` in cui inserire i contenuti della sezione.
    """
    card = QFrame()
    card.setObjectName("pmsCard")
    card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

    outer = QVBoxLayout(card)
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

    title_lbl = QLabel(title)
    title_lbl.setStyleSheet(
        f"color: #0F172A; font-size: 13.5px; font-weight: 700; "
        f"padding-left: 9px; border-left: 3px solid {accent_color}; background-color: transparent;"
    )
    title_line.addWidget(title_lbl)

    if badge_widget is not None:
        title_line.addWidget(badge_widget, 0, Qt.AlignmentFlag.AlignVCenter)
    title_line.addStretch()
    title_col.addLayout(title_line)

    if subtitle:
        sub_lbl = QLabel(subtitle)
        sub_lbl.setWordWrap(True)
        sub_lbl.setStyleSheet(
            "color: #475569; font-size: 11.5px; font-weight: normal; padding-left: 12px; background-color: transparent;"
        )
        title_col.addWidget(sub_lbl)

    hdr_row.addLayout(title_col, 1)

    for act in header_actions or ():
        hdr_row.addWidget(act, 0, Qt.AlignmentFlag.AlignVCenter)

    outer.addLayout(hdr_row)

    divider = QFrame()
    divider.setFrameShape(QFrame.Shape.HLine)
    divider.setStyleSheet("background-color: #E2E8F0; max-height: 1px; border: none;")
    outer.addWidget(divider)

    body = QVBoxLayout()
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(8)
    outer.addLayout(body)
    return card, body


def make_field_block(
    label_text: str,
    widget: QWidget,
    *,
    accessible_name: Optional[str] = None,
    accessible_desc: Optional[str] = None,
    trailing_widgets: Optional[list[QWidget]] = None,
    hint_label: Optional[QLabel] = None,
) -> QWidget:
    """Costruisce un blocco verticale `Etichetta sopra + Controllo (+ eventuali pulsanti affiancati)` accessibile WCAG (`make_field_block`).

    Collega l'etichetta al controllo tramite `QLabel.setBuddy` e imposta `accessibleName` e
    `accessibleDescription` per screen reader e navigazione da tastiera.

    Args:
        label_text (str): Etichetta visibile sopra il campo.
        widget (QWidget): Controllo di input principale.
        accessible_name (Optional[str]): Nome accessibile esplicito (default: `label_text` ripulito).
        accessible_desc (Optional[str]): Descrizione accessibile aggiuntiva opzionale.
        trailing_widgets (Optional[list[QWidget]]): Eventuali pulsanti o badge affiancati a destra dell'input.
        hint_label (Optional[QLabel]): Etichetta opzionale di feedback/validazione sotto il campo.

    Returns:
        QWidget: Contenitore verticale pronto per l'inserimento in una griglia `QGridLayout`.
    """
    box = QWidget()
    box.setObjectName("pmsFieldBlock")
    vbox = QVBoxLayout(box)
    vbox.setContentsMargins(0, 0, 0, 0)
    vbox.setSpacing(3)

    lbl = QLabel(label_text)
    lbl.setObjectName("pmsFieldLabel")
    lbl.setBuddy(widget)
    vbox.addWidget(lbl)

    clean_acc_name = (accessible_name or label_text).replace("*", "").strip().rstrip(":")
    if clean_acc_name:
        widget.setAccessibleName(clean_acc_name)
    if accessible_desc:
        widget.setAccessibleDescription(accessible_desc)

    if trailing_widgets:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(widget, 1)
        for tw in trailing_widgets:
            row.addWidget(tw)
        vbox.addLayout(row)
    else:
        vbox.addWidget(widget)

    if hint_label is not None:
        vbox.addWidget(hint_label)

    return box
