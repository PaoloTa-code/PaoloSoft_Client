"""Utilità centralizzate per l'incollaggio affidabile dagli appunti su tutti i campi di testo libero PyQt6 (`ui.clipboard_utils`)."""
from __future__ import annotations

import logging
from typing import Any, Optional
import weakref

from PyQt6.QtCore import QEvent, QMimeData, QObject, Qt
from PyQt6.QtGui import QClipboard, QKeyEvent, QKeySequence, QTextDocument
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QTextEdit,
    QWidget,
)

logger = logging.getLogger(__name__)

_SINGLETON_FILTER: Optional["GlobalClipboardPasteFilter"] = None


def _normalize_newlines(text: str) -> str:
    """Normalizza i fine riga Windows/Mac in `\\n` (`_normalize_newlines`).

    Args:
        text (str): Stringa grezza proveniente dagli appunti.

    Returns:
        str: Stringa con fine riga uniformati a `\\n`.
    """
    return text.replace("\r\n", "\n").replace("\r", "\n")


def extract_plain_text_from_mime(mime_data: Optional[QMimeData]) -> str:
    """Estrae testo semplice pulito da un `QMimeData` con fallback HTML e URL (`extract_plain_text_from_mime`).

    Ordine di estrazione:
    1. `text/plain` (`mime_data.text()`) se presente e non vuoto;
    2. `text/html` (`mime_data.html()`) convertito in testo semplice tramite `QTextDocument`;
    3. `text/uri-list` (`mime_data.urls()`) convertiti in percorso locale o stringa URL.

    Args:
        mime_data (Optional[QMimeData]): Contenuto MIME letto dagli appunti di sistema.

    Returns:
        str: Testo semplice normalizzato oppure stringa vuota se non estraibile.
    """
    if mime_data is None:
        return ""

    if mime_data.hasText():
        plain = mime_data.text()
        if plain:
            return _normalize_newlines(plain)

    if mime_data.hasHtml():
        raw_html = mime_data.html()
        if raw_html and raw_html.strip():
            doc = QTextDocument()
            doc.setHtml(raw_html)
            extracted = doc.toPlainText()
            if extracted:
                return _normalize_newlines(extracted)

    if mime_data.hasUrls():
        url_parts: list[str] = []
        for url in mime_data.urls():
            if url.isLocalFile():
                local_path = url.toLocalFile()
                if local_path:
                    url_parts.append(local_path)
            else:
                url_str = url.toString()
                if url_str:
                    url_parts.append(url_str)
        if url_parts:
            return "\n".join(url_parts)

    return ""


def extract_clipboard_plain_text(clipboard: Optional[QClipboard] = None) -> str:
    """Legge e normalizza il testo semplice dagli appunti di sistema (`extract_clipboard_plain_text`).

    Args:
        clipboard (Optional[QClipboard]): Istanza `QClipboard` opzionale; se omessa usa `QApplication.clipboard()`.

    Returns:
        str: Testo semplice estratto dagli appunti oppure stringa vuota.
    """
    cb = clipboard if clipboard is not None else QApplication.clipboard()
    if cb is None:
        return ""

    try:
        mime = cb.mimeData(QClipboard.Mode.Clipboard)
    except Exception:
        mime = None

    extracted = extract_plain_text_from_mime(mime)
    if extracted:
        return extracted

    try:
        raw_txt = cb.text(QClipboard.Mode.Clipboard)
    except Exception:
        raw_txt = ""
    return _normalize_newlines(raw_txt) if raw_txt else ""


def is_paste_key_event(event: QKeyEvent) -> bool:
    """Verifica se un evento tastiera corrisponde a una scorciatoia di incollaggio (`is_paste_key_event`).

    Riconosce `QKeySequence.StandardKey.Paste`, `Ctrl+V`, `Ctrl+Shift+V` e `Shift+Insert`,
    escludendo le combinazioni con `Alt` (es. `AltGr` su tastiere italiane).

    Args:
        event (QKeyEvent): Evento tastiera PyQt6 da valutare.

    Returns:
        bool: `True` se l'evento rappresenta un comando di incollaggio.
    """
    mods = event.modifiers()
    if mods & Qt.KeyboardModifier.AltModifier:
        return False

    if event.matches(QKeySequence.StandardKey.Paste):
        return True

    key = event.key()
    has_ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
    has_shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
    has_meta = bool(mods & Qt.KeyboardModifier.MetaModifier)

    if key == Qt.Key.Key_V and has_ctrl and not has_meta:
        return True
    if key == Qt.Key.Key_Insert and has_shift and not has_ctrl and not has_meta:
        return True
    return False


def _is_widget_editable_text(widget: Optional[QWidget]) -> bool:
    """Verifica se un widget Qt è un campo testuale modificabile dall'utente (`_is_widget_editable_text`).

    Args:
        widget (Optional[QWidget]): Widget Qt candidato.

    Returns:
        bool: `True` se abilitato e non di sola lettura.
    """
    if widget is None or not widget.isEnabled():
        return False
    if isinstance(widget, (QTextEdit, QPlainTextEdit, QLineEdit)):
        return not widget.isReadOnly()
    if isinstance(widget, QComboBox):
        le = widget.lineEdit()
        return widget.isEditable() and le is not None and le.isEnabled() and not le.isReadOnly()
    return False


def _resolve_target_widget(obj: Optional[QObject]) -> Optional[QWidget]:
    """Risale dal widget sorgente (es. viewport o focusProxy) al widget editabile proprietario (`_resolve_target_widget`).

    Args:
        obj (Optional[QObject]): Oggetto Qt che ha ricevuto l'evento.

    Returns:
        Optional[QWidget]: Campo testuale editabile o vista anteprima modificabile, oppure `None`.
    """
    cur: Optional[QObject] = obj
    for _ in range(5):
        if cur is None:
            return None
        if isinstance(cur, QWidget):
            if isinstance(cur, (QTextEdit, QPlainTextEdit, QLineEdit)):
                return cur
            if bool(cur.property("paolosoft_editable_preview")):
                return cur
        try:
            cur = cur.parent()
        except RuntimeError:
            return None
    return None


def paste_plain_text_into_widget(
    widget: Optional[QWidget],
    clipboard: Optional[QClipboard] = None,
) -> bool:
    """Incolla testo semplice pulito dagli appunti nel widget Qt specificato (`paste_plain_text_into_widget`).

    Args:
        widget (Optional[QWidget]): Widget di destinazione (`QTextEdit`, `QPlainTextEdit`, `QLineEdit`, `QComboBox` o anteprima editabile).
        clipboard (Optional[QClipboard]): Appunti opzionali da leggere; se omessi usa `QApplication.clipboard()`.

    Returns:
        bool: `True` se del testo è stato incollato con successo, `False` altrimenti.
    """
    if widget is None:
        return False

    if bool(widget.property("paolosoft_editable_preview")):
        handler = getattr(widget, "_paolosoft_paste_handler", None)
        if callable(handler):
            return bool(handler())
        return False

    if isinstance(widget, QComboBox):
        widget = widget.lineEdit()

    if not _is_widget_editable_text(widget):
        return False

    text = extract_clipboard_plain_text(clipboard)
    if not text:
        return False

    if isinstance(widget, (QTextEdit, QPlainTextEdit)):
        cursor = widget.textCursor()
        cursor.insertText(text)
        widget.setTextCursor(cursor)
        widget.ensureCursorVisible()
        return True

    if isinstance(widget, QLineEdit):
        single_line = (
            " ".join(part.strip() for part in text.splitlines() if part.strip())
            if "\n" in text
            else text
        )
        if not single_line:
            return False
        widget.insert(single_line)
        return True

    return False


def configure_plain_text_paste(widget: Optional[QWidget]) -> None:
    """Configura un `QTextEdit` affinché accetti e incolli testo semplice pulito (`configure_plain_text_paste`).

    Args:
        widget (Optional[QWidget]): Widget `QTextEdit` da configurare.
    """
    if isinstance(widget, QTextEdit) and not bool(widget.property("paolosoft_allow_rich_paste")):
        if not widget.isReadOnly():
            widget.setAcceptRichText(False)


def _wire_paste_action_on_context_menu(menu: Any, widget: QWidget) -> None:
    """Collega l'azione Incolla del menu contestuale standard al gestore clipboard pulito (`_wire_paste_action_on_context_menu`).

    Args:
        menu (Any): Menu contestuale `QMenu` creato da `createStandardContextMenu()`.
        widget (QWidget): Widget editabile proprietario del menu.
    """
    has_text = bool(extract_clipboard_plain_text())
    paste_seq = QKeySequence(QKeySequence.StandardKey.Paste)
    matched_action = None

    for action in menu.actions():
        if action.isSeparator():
            continue
        shortcut = action.shortcut()
        clean_label = (action.text() or "").replace("&", "").strip().lower()
        if (
            (not shortcut.isEmpty() and shortcut == paste_seq)
            or "incolla" in clean_label
            or clean_label.startswith("paste")
        ):
            matched_action = action
            break

    if matched_action is not None:
        try:
            matched_action.triggered.disconnect()
        except TypeError:
            pass
        matched_action.setEnabled(has_text)
        matched_action.triggered.connect(lambda _checked=False, w=widget: paste_plain_text_into_widget(w))
    else:
        paste_action = menu.addAction(widget.tr("Incolla"))
        paste_action.setShortcut(paste_seq)
        paste_action.setEnabled(has_text)
        paste_action.triggered.connect(lambda _checked=False, w=widget: paste_plain_text_into_widget(w))


class GlobalClipboardPasteFilter(QObject):
    """Filtro globale Qt che garantisce l'incollaggio da clipboard in tutti i campi di testo libero (`GlobalClipboardPasteFilter`).

    Attributes:
        _app_ref (Optional[weakref.ref[QApplication]]): Riferimento debole all'istanza `QApplication` monitorata.
    """

    def __init__(self, app: Optional[QApplication] = None) -> None:
        """Inizializza il filtro globale di incollaggio clipboard (`__init__`).

        Args:
            app (Optional[QApplication]): Istanza `QApplication` su cui installare il filtro.
        """
        super().__init__(None)
        self._app_ref: Optional[weakref.ref[QApplication]] = (
            weakref.ref(app) if app is not None else None
        )

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Intercetta scorciatoie, tasti e menu contestuale di incollaggio sui campi editabili (`eventFilter`).

        Args:
            obj (QObject): Oggetto Qt destinatario dell'evento.
            event (QEvent): Evento Qt da ispezionare.

        Returns:
            bool: `True` se l'evento è stato gestito dal filtro, `False` per propagarlo normalmente.
        """
        etype = event.type()
        if etype not in (
            QEvent.Type.ShortcutOverride,
            QEvent.Type.KeyPress,
            QEvent.Type.ContextMenu,
            QEvent.Type.FocusIn,
        ):
            return False

        try:
            target = _resolve_target_widget(obj)
            if target is None:
                return False

            if etype == QEvent.Type.FocusIn:
                if isinstance(target, QTextEdit):
                    configure_plain_text_paste(target)
                return False

            is_preview_target = bool(target.property("paolosoft_editable_preview"))
            if not is_preview_target and not _is_widget_editable_text(target):
                return False

            if etype == QEvent.Type.ShortcutOverride:
                if isinstance(event, QKeyEvent) and is_paste_key_event(event):
                    event.accept()
                    return True
                return False

            if etype == QEvent.Type.KeyPress:
                if isinstance(event, QKeyEvent) and is_paste_key_event(event):
                    if isinstance(target, QTextEdit):
                        configure_plain_text_paste(target)
                    paste_plain_text_into_widget(target)
                    event.accept()
                    return True
                return False

            if etype == QEvent.Type.ContextMenu and not is_preview_target:
                if target.contextMenuPolicy() != Qt.ContextMenuPolicy.DefaultContextMenu:
                    return False
                if isinstance(target, QTextEdit):
                    configure_plain_text_paste(target)
                if hasattr(target, "createStandardContextMenu"):
                    menu = target.createStandardContextMenu()
                    if menu is not None:
                        _wire_paste_action_on_context_menu(menu, target)
                        try:
                            menu.exec(event.globalPos())
                        finally:
                            menu.deleteLater()
                        return True
        except (RuntimeError, AttributeError) as exc:
            logger.debug("Clipboard paste eventFilter notice: %s", exc)
            return False

        return False

    def cleanup(self) -> None:
        """Rimuove in sicurezza il filtro globale dall'applicazione Qt (`cleanup`)."""
        app = self._app_ref() if self._app_ref is not None else QApplication.instance()
        if app is not None:
            try:
                app.removeEventFilter(self)
            except Exception:
                pass


def install_global_clipboard_paste_support(app: Optional[QApplication] = None) -> Optional[GlobalClipboardPasteFilter]:
    """Installa in modo idempotente il filtro globale di incollaggio clipboard su `QApplication` (`install_global_clipboard_paste_support`).

    Args:
        app (Optional[QApplication]): Istanza `QApplication` opzionale; se omessa usa `QApplication.instance()`.

    Returns:
        Optional[GlobalClipboardPasteFilter]: Istanza attiva del filtro globale oppure `None` se `QApplication` non è inizializzata.
    """
    global _SINGLETON_FILTER
    target_app = app or QApplication.instance()
    if target_app is None:
        return None
    if _SINGLETON_FILTER is not None:
        prev_app = _SINGLETON_FILTER._app_ref() if _SINGLETON_FILTER._app_ref is not None else None
        if prev_app is target_app:
            return _SINGLETON_FILTER
        _SINGLETON_FILTER.cleanup()
        _SINGLETON_FILTER = None

    filt = GlobalClipboardPasteFilter(target_app)
    target_app.installEventFilter(filt)
    _SINGLETON_FILTER = filt
    return filt


def uninstall_global_clipboard_paste_support() -> None:
    """Disinstalla il filtro globale di incollaggio clipboard (utile nei test) (`uninstall_global_clipboard_paste_support`)."""
    global _SINGLETON_FILTER
    if _SINGLETON_FILTER is not None:
        _SINGLETON_FILTER.cleanup()
        _SINGLETON_FILTER = None
