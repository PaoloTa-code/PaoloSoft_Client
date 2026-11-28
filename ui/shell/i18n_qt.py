"""Modulo `ui/shell/i18n_qt.py` dedicato a internazionalizzazione (i18n) PyQt6 (della shell principale PyQt6)."""
from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import QEvent, QObject, QTranslator
from PyQt6.QtWidgets import QApplication

from core.i18n import (
    AVAILABLE_LANGUAGES,
    TrAstExtractor,
    TranslationService,
    get_ui_lang_code,
    load_json_entries,
    load_ts_entries,
    lookup_translation,
)


class DictTranslator(QTranslator):
    """Classe `DictTranslator` che rappresenta e gestisce dizionario traduttore (della shell principale PyQt6).

    Attributes:
        _translations (dict[Any, str]): Parametro relativo a traduzioni (`_translations`).
    """

    def __init__(
        self,
        translations: Optional[dict[Any, str]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        """Inizializza una nuova istanza di `DictTranslator` configurando lo stato interno e le dipendenze.

        Args:
            translations (Optional[dict[Any, str]]): Parametro relativo a traduzioni (`translations`).
            parent (Optional[QObject]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self._translations: dict[Any, str] = translations or {}

    def translate(
        self,
        context: str,
        source_text: str,
        disambiguation: str = "",
        n: int = -1,
    ) -> str:
        """Esegue l'operazione di traduzione (`translate`) di `DictTranslator`.

        Args:
            context (str): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            source_text (str): Stringa o testo per sorgente testo (`source_text`).
            disambiguation (str): Parametro relativo a disambiguation (`disambiguation`).
            n (int): Parametro relativo a n (`n`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        resolved = lookup_translation(self._translations, context, source_text)
        if resolved is not None:
            return resolved

        try:
            res = super().translate(context, source_text, disambiguation, n)
            return res if res else source_text
        except Exception:
            return source_text

    def load_ts(self, ts_path: str) -> int:
        """Carica e inizializza TeamSystem (`load_ts`) di `DictTranslator`.

        Args:
            ts_path (str): Percorso sul filesystem per TeamSystem percorso (`ts_path`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return load_ts_entries(ts_path, self._translations)

    def load_json(self, json_path: str) -> int:
        """Carica e inizializza JSON (`load_json`) di `DictTranslator`.

        Args:
            json_path (str): Percorso sul filesystem per JSON percorso (`json_path`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return load_json_entries(json_path, self._translations)

    def clear(self) -> None:
        """Esegue l'operazione di azzeramento (`clear`) di `DictTranslator`."""
        self._translations.clear()


class TranslationManager:
    """Coordinatore operativo `TranslationManager` responsabile di traduzione gestore (della shell principale PyQt6).

    Attributes:
        AVAILABLE_LANGUAGES (dict[str, str]): Parametro relativo a disponibili lingue (`AVAILABLE_LANGUAGES`).
        _active_translator (Optional[QTranslator]): Parametro relativo a attivo traduttore (`_active_translator`).
        _current_lang (str): Parametro relativo a corrente lingua (`_current_lang`).
    """

    AVAILABLE_LANGUAGES: dict[str, str] = AVAILABLE_LANGUAGES
    _active_translator: Optional[QTranslator] = None
    _current_lang: str = "it"

    @classmethod
    def get_available_languages(cls) -> list[tuple[str, str]]:
        """Recupera e restituisce disponibili lingue (`get_available_languages`) di `TranslationManager`.

        Returns:
            list[tuple[str, str]]: Collezione degli elementi estratti o elaborati.
        """
        return TranslationService.get_available_languages()

    @classmethod
    def get_current_language(cls) -> str:
        """Recupera e restituisce corrente lingua (`get_current_language`) di `TranslationManager`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return cls._current_lang

    @classmethod
    def init_app(
        cls,
        app: Optional[QApplication] = None,
        preferred_lang: Optional[str] = None,
    ) -> QTranslator:
        """Avvia, configura o prepara applicazione (`init_app`) di `TranslationManager`.

        Args:
            app (Optional[QApplication]): Parametro relativo a applicazione (`app`).
            preferred_lang (Optional[str]): Parametro relativo a preferred lingua (`preferred_lang`).

        Returns:
            QTranslator: Istanza di `QTranslator` risultante dall'esecuzione.
        """
        lang = TranslationService.get_preferred_language(preferred_lang)
        cls.set_language(lang, app=app)
        return cls._active_translator

    @classmethod
    def set_language(
        cls,
        lang_code: str,
        app: Optional[QApplication] = None,
    ) -> bool:
        """Imposta e aggiorna lingua (`set_language`) di `TranslationManager`.

        Args:
            lang_code (str): Codice ISO della lingua (es. `'it'` o `'en'`).
            app (Optional[QApplication]): Parametro relativo a applicazione (`app`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        lang_clean = TranslationService.normalize_language(lang_code)
        app_instance = app or QApplication.instance()

        if cls._active_translator and app_instance:
            app_instance.removeTranslator(cls._active_translator)

        translator = cls.load_catalog(lang_clean)
        cls._active_translator = translator
        cls._current_lang = lang_clean
        TranslationService.set_current_language(lang_clean, persist=True)

        if app_instance and translator:
            app_instance.installTranslator(translator)

        if app_instance:
            change_event = QEvent(QEvent.Type.LanguageChange)
            for widget in app_instance.topLevelWidgets():
                if widget:
                    app_instance.sendEvent(widget, change_event)

        return True

    @classmethod
    def load_catalog(cls, lang_code: str) -> DictTranslator:
        """Carica e inizializza catalogo (`load_catalog`) di `TranslationManager`.

        Args:
            lang_code (str): Codice ISO della lingua (es. `'it'` o `'en'`).

        Returns:
            DictTranslator: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        translator = DictTranslator()
        for path in TranslationService.discover_catalog_paths(lang_code):
            if path.endswith(".ts"):
                translator.load_ts(path)
            elif path.endswith(".json"):
                translator.load_json(path)
            elif path.endswith(".qm"):
                translator.load(path)
        return translator

    @classmethod
    def scan_dynamic_tr_warnings(cls, source_dirs: list[str]) -> list[tuple[str, int, str]]:
        """Elenca gli elementi relativi a dinamico traduzione avvisi (`scan_dynamic_tr_warnings`) di `TranslationManager`.

        Args:
            source_dirs (list[str]): Parametro relativo a sorgente dirs (`source_dirs`).

        Returns:
            list[tuple[str, int, str]]: Collezione degli elementi estratti o elaborati.
        """
        return TranslationService.scan_dynamic_tr_warnings(source_dirs)

    @classmethod
    def extract_strings(
        cls,
        source_dirs: list[str],
        output_ts_path: str,
        target_lang: str = "it_IT",
    ) -> int:
        """Analizza ed estrae stringhe (`extract_strings`) di `TranslationManager`.

        Args:
            source_dirs (list[str]): Parametro relativo a sorgente dirs (`source_dirs`).
            output_ts_path (str): Percorso sul filesystem per output TeamSystem percorso (`output_ts_path`).
            target_lang (str): Parametro relativo a destinazione / target lingua (`target_lang`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return TranslationService.extract_strings(source_dirs, output_ts_path, target_lang=target_lang)


__all__ = [
    "DictTranslator",
    "TrAstExtractor",
    "TranslationManager",
    "TranslationService",
    "get_ui_lang_code",
]
