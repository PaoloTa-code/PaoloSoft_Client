"""Modulo `ui/button_styles.py` dedicato agli stili QSS con feedback tattile di hover/pressione per `QPushButton`."""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QPushButton


def _adjust_hex_color(hex_color: str, factor: float) -> str:
    """Scurisce o schiarisce un colore esadecimale secondo il fattore richiesto (`_adjust_hex_color`).

    Args:
        hex_color (str): Colore in formato `#RRGGBB`.
        factor (float): Fattore di luminosità (`< 1.0` scurisce, `> 1.0` schiarisce).

    Returns:
        str: Nuovo colore esadecimale `#RRGGBB`.
    """
    col = QColor(hex_color)
    if not col.isValid():
        return hex_color
    r = max(0, min(255, int(round(col.red() * factor))))
    g = max(0, min(255, int(round(col.green() * factor))))
    b = max(0, min(255, int(round(col.blue() * factor))))
    return f"#{r:02x}{g:02x}{b:02x}"


def build_button_stylesheet(
    bg: str,
    *,
    fg: str = "#ffffff",
    hover_bg: Optional[str] = None,
    pressed_bg: Optional[str] = None,
    border: Optional[str] = None,
    hover_border: Optional[str] = None,
    pressed_border: Optional[str] = None,
    padding_v: int = 6,
    padding_h: int = 14,
    radius: int = 4,
    font_weight: str = "bold",
    font_size: Optional[int] = None,
) -> str:
    """Genera un foglio di stile QSS completo con stati `:hover`, `:pressed`, `:checked` e `:disabled` (`build_button_stylesheet`).

    Include un bordo inferiore leggermente più scuro nello stato a riposo e uno spostamento
    tattile di 1px verso il basso/destra allo stato `:pressed` per rendere immediato il
    riscontro visivo della pressione del pulsante.

    Args:
        bg (str): Colore di sfondo esadecimale nello stato normale.
        fg (str): Colore del testo esadecimale (default `#ffffff`).
        hover_bg (Optional[str]): Colore di sfondo al passaggio del mouse (auto-calcolato se omesso).
        pressed_bg (Optional[str]): Colore di sfondo durante la pressione (auto-calcolato se omesso).
        border (Optional[str]): Colore bordo normale (auto-calcolato se omesso).
        hover_border (Optional[str]): Colore bordo al passaggio del mouse (auto-calcolato se omesso).
        pressed_border (Optional[str]): Colore bordo durante la pressione (auto-calcolato se omesso).
        padding_v (int): Padding verticale in pixel nello stato normale.
        padding_h (int): Padding orizzontale in pixel nello stato normale.
        radius (int): Raggio di arrotondamento degli angoli in pixel.
        font_weight (str): Spessore del carattere CSS (es. `'bold'`, `'normal'`, `'600'`).
        font_size (Optional[int]): Dimensione carattere opzionale in pixel.

    Returns:
        str: Regole QSS pronte per `QPushButton.setStyleSheet(...)`.
    """
    col = QColor(bg)
    is_light = col.isValid() and col.lightness() >= 200
    eff_hover = hover_bg or _adjust_hex_color(bg, 0.92 if is_light else 0.88)
    eff_pressed = pressed_bg or _adjust_hex_color(bg, 0.80 if is_light else 0.72)
    eff_border = border or (_adjust_hex_color(bg, 0.82) if is_light else _adjust_hex_color(bg, 0.80))
    eff_bottom_border = _adjust_hex_color(eff_border, 0.82)
    eff_hover_border = hover_border or _adjust_hex_color(eff_border, 0.82)
    eff_pressed_border = pressed_border or _adjust_hex_color(eff_border, 0.65)

    pv = max(1, int(padding_v))
    ph = max(2, int(padding_h))
    pv_top_pressed = pv + 1
    pv_bot_pressed = max(0, pv - 1)
    ph_left_pressed = ph + 1
    ph_right_pressed = max(0, ph - 1)
    font_size_css = f" font-size: {int(font_size)}px;" if font_size is not None else ""

    return (
        "QPushButton { "
        f"background-color: {bg}; color: {fg}; font-weight: {font_weight};{font_size_css} "
        f"padding: {pv}px {ph}px; border: 1px solid {eff_border}; "
        f"border-bottom: 2px solid {eff_bottom_border}; border-radius: {int(radius)}px; "
        "} "
        "QPushButton:hover { "
        f"background-color: {eff_hover}; border: 1px solid {eff_hover_border}; "
        f"border-bottom: 2px solid {eff_pressed_border}; "
        "} "
        "QPushButton:pressed, QPushButton:checked { "
        f"background-color: {eff_pressed}; border: 1px solid {eff_pressed_border}; "
        f"border-top: 2px solid {eff_pressed_border}; "
        f"padding: {pv_top_pressed}px {ph_right_pressed}px {pv_bot_pressed}px {ph_left_pressed}px; "
        "} "
        "QPushButton:disabled { "
        f"background-color: #e2e8f0; color: #94a3b8; border: 1px solid #cbd5e1; "
        f"padding: {pv}px {ph}px; "
        "}"
    )


def apply_button_style(
    button: QPushButton,
    bg: str,
    *,
    fg: str = "#ffffff",
    hover_bg: Optional[str] = None,
    pressed_bg: Optional[str] = None,
    border: Optional[str] = None,
    hover_border: Optional[str] = None,
    pressed_border: Optional[str] = None,
    padding_v: int = 6,
    padding_h: int = 14,
    radius: int = 4,
    font_weight: str = "bold",
    font_size: Optional[int] = None,
) -> QPushButton:
    """Applica al pulsante uno stile QSS con effetto visivo di hover/pressione e cursore mano (`apply_button_style`).

    Args:
        button (QPushButton): Istanza `QPushButton` da stilizzare.
        bg (str): Colore di sfondo esadecimale nello stato normale.
        fg (str): Colore del testo esadecimale (default `#ffffff`).
        hover_bg (Optional[str]): Colore di sfondo al passaggio del mouse.
        pressed_bg (Optional[str]): Colore di sfondo durante la pressione.
        border (Optional[str]): Colore bordo normale.
        hover_border (Optional[str]): Colore bordo al passaggio del mouse.
        pressed_border (Optional[str]): Colore bordo durante la pressione.
        padding_v (int): Padding verticale in pixel.
        padding_h (int): Padding orizzontale in pixel.
        radius (int): Raggio di arrotondamento degli angoli in pixel.
        font_weight (str): Spessore del carattere CSS.
        font_size (Optional[int]): Dimensione carattere opzionale in pixel.

    Returns:
        QPushButton: Lo stesso pulsante configurato per comodità di concatenazione.
    """
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setStyleSheet(
        build_button_stylesheet(
            bg,
            fg=fg,
            hover_bg=hover_bg,
            pressed_bg=pressed_bg,
            border=border,
            hover_border=hover_border,
            pressed_border=pressed_border,
            padding_v=padding_v,
            padding_h=padding_h,
            radius=radius,
            font_weight=font_weight,
            font_size=font_size,
        )
    )
    return button
