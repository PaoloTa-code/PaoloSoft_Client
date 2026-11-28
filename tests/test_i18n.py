"""Modulo `tests/test_i18n.py` dedicato a test internazionalizzazione (i18n) (dell'applicazione PaoloSoft)."""
import os
import json
import tempfile
import pytest
from PyQt6.QtWidgets import QApplication, QWidget, QComboBox
from PyQt6.QtCore import QTranslator

from core.i18n import (
    TrAstExtractor,
)
from ui.shell.i18n_qt import (
    DictTranslator,
    TranslationManager,
)
from core.config import (
    get_configured_ui_language,
    set_configured_ui_language,
)


@pytest.fixture(scope="session")
def qapp():
    """Esegue l'operazione di applicazione Qt (`qapp`) (dell'applicazione PaoloSoft).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestDictTranslator:
    """Classe `TestDictTranslator` che rappresenta e gestisce test dizionario traduttore (dell'applicazione PaoloSoft).
    """
    def test_dict_translator_context_and_fallback(self):
        """Esegue l'operazione di test dizionario traduttore contesto e fallback (`test_dict_translator_context_and_fallback`) di `TestDictTranslator`.
        """
        catalog = {
            ("DialogContext", "Submit"): "Invia Contesto",
            "Submit": "Invia Generale",
            "Cancel": "Annulla",
        }
        translator = DictTranslator(catalog)

        # Context match
        assert translator.translate("DialogContext", "Submit") == "Invia Contesto"

        # Fallback to general sourceText match
        assert translator.translate("OtherContext", "Submit") == "Invia Generale"
        assert translator.translate("AnyContext", "Cancel") == "Annulla"

        # Untranslated string returns source_text fallback
        assert translator.translate("AnyContext", "Unknown String") == "Unknown String"

    def test_dict_translator_load_json(self):
        """Esegue l'operazione di test dizionario traduttore caricamento JSON (`test_dict_translator_load_json`) di `TestDictTranslator`.
        """
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump({
                "ContextA": {"Key1": "Val1"},
                "Key2": "Val2",
            }, f)
            temp_path = f.name

        try:
            translator = DictTranslator()
            count = translator.load_json(temp_path)
            assert count >= 2
            assert translator.translate("ContextA", "Key1") == "Val1"
            assert translator.translate("Other", "Key2") == "Val2"
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def test_dict_translator_load_ts_xml(self):
        """Esegue l'operazione di test dizionario traduttore caricamento TeamSystem XML (`test_dict_translator_load_ts_xml`) di `TestDictTranslator`.
        """
        ts_content = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="it_IT">
<context>
    <name>TestContext</name>
    <message>
        <source>Hello</source>
        <translation>Ciao</translation>
    </message>
    <message>
        <source>Unfinished</source>
        <translation type="unfinished"></translation>
    </message>
</context>
</TS>"""
        with tempfile.NamedTemporaryFile("w", suffix=".ts", delete=False, encoding="utf-8") as f:
            f.write(ts_content)
            temp_path = f.name

        try:
            translator = DictTranslator()
            count = translator.load_ts(temp_path)
            assert count == 1
            assert translator.translate("TestContext", "Hello") == "Ciao"
            assert translator.translate("Other", "Hello") == "Ciao"
            assert translator.translate("TestContext", "Unfinished") == "Unfinished"
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)


    def test_dict_translator_unicode_non_ascii_safeguard(self):
        """Esegue l'operazione di test dizionario traduttore unicode non ascii safeguard (`test_dict_translator_unicode_non_ascii_safeguard`) di `TestDictTranslator`.
        """
        translator = DictTranslator()
        # Non-ASCII characters like em dash (\u2014), emojis, euro, accented letters must never raise UnicodeEncodeError
        non_ascii_source = "Nota Prenotazione (Richieste Speciali, Stato Pagamento e Riepilogo \u2014 modificabile)"
        result = translator.translate("PmsInsertDialog", non_ascii_source)
        assert result == non_ascii_source

        emoji_source = "❌ Inserimento interrotto — riprova (€ 150.00)"
        result_emoji = translator.translate("PmsInsertDialog", emoji_source)
        assert result_emoji == emoji_source


class TestTranslationManager:
    """Coordinatore operativo `TestTranslationManager` responsabile di test traduzione gestore (dell'applicazione PaoloSoft).
    """
    def test_available_languages(self):
        """Esegue l'operazione di test disponibili lingue (`test_available_languages`) di `TestTranslationManager`.
        """
        langs = TranslationManager.get_available_languages()
        codes = [c for c, _ in langs]
        assert "it" in codes
        assert "en" in codes

    def test_set_language_and_persistence(self, qapp):
        """Esegue l'operazione di test impostazione lingua e persistenza (`test_set_language_and_persistence`) di `TestTranslationManager`.

        Args:
            qapp: Parametro relativo a applicazione Qt (`qapp`).
        """
        orig_lang = get_configured_ui_language()

        try:
            # Switch to English
            TranslationManager.set_language("en", app=qapp)
            assert TranslationManager.get_current_language() == "en"
            assert get_configured_ui_language() == "en"

            w = QWidget()
            assert w.tr("General Settings") == "General Settings"
            assert w.tr("Annulla") == "Cancel"

            # Switch to Italian
            TranslationManager.set_language("it", app=qapp)
            assert TranslationManager.get_current_language() == "it"
            assert get_configured_ui_language() == "it"

            w2 = QWidget()
            assert w2.tr("General Settings") == "Impostazioni Generali"
            assert w2.tr("Send by Email") == "Invia via Email"
        finally:
            # Restore original configuration and clean up translator from qapp
            if TranslationManager._active_translator and qapp:
                qapp.removeTranslator(TranslationManager._active_translator)
                TranslationManager._active_translator = None
            set_configured_ui_language(orig_lang)


class TestTrAstExtractor:
    """Classe `TestTrAstExtractor` che rappresenta e gestisce test traduzione ast extractor (dell'applicazione PaoloSoft).
    """
    def test_ast_extractor_finds_tr_calls(self):
        """Esegue l'operazione di test ast extractor finds traduzione calls (`test_ast_extractor_finds_tr_calls`) di `TestTrAstExtractor`.
        """
        code = """
from PyQt6.QtWidgets import QWidget

class ExampleDialog(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(self.tr("Dialog Window"))
        label = self.tr("Welcome Message")

def outside_func():
    msg = tr("Standalone String")
"""
        import ast
        tree = ast.parse(code)
        extractor = TrAstExtractor(default_context="ExampleModule")
        extractor.visit(tree)

        extracted = extractor.extracted
        assert ("ExampleDialog", "Dialog Window") in extracted
        assert ("ExampleDialog", "Welcome Message") in extracted
        assert ("ExampleModule", "Standalone String") in extracted
