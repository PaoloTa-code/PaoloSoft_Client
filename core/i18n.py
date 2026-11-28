"""Modulo `core/i18n.py` dedicato a internazionalizzazione (i18n) (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

import ast
import json
import os
import xml.etree.ElementTree as ET
from typing import Any, Optional

from core.config import (
    get_configured_ui_language,
    set_configured_ui_language,
)
from core.paths import resource_path

AVAILABLE_LANGUAGES: dict[str, str] = {
    "it": "Italiano (IT)",
    "en": "English (EN)",
    "fr": "Français (FR)",
    "es": "Español (ES)",
}


def load_ts_entries(ts_path: str, translations: dict[Any, str]) -> int:
    """Carica e inizializza TeamSystem voci (`load_ts_entries`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        ts_path (str): Percorso sul filesystem per TeamSystem percorso (`ts_path`).
        translations (dict[Any, str]): Parametro relativo a traduzioni (`translations`).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    if not os.path.exists(ts_path):
        return 0
    try:
        tree = ET.parse(ts_path)
        root = tree.getroot()
        count = 0
        for ctx in root.findall("context"):
            cname = ctx.find("name").text if ctx.find("name") is not None else ""
            cname = (cname or "").strip()
            for msg in ctx.findall("message"):
                src_elem = msg.find("source")
                trans_elem = msg.find("translation")
                if src_elem is not None and trans_elem is not None:
                    src = src_elem.text or ""
                    if trans_elem.get("type") == "unfinished" and not trans_elem.text:
                        continue
                    trans = trans_elem.text or ""
                    if src and trans:
                        if cname:
                            translations[(cname, src)] = trans
                        if src not in translations or (translations[src] == src and trans != src):
                            translations[src] = trans
                        elif trans != src:
                            translations[src] = trans
                        count += 1
        return count
    except Exception:
        return 0


def load_json_entries(json_path: str, translations: dict[Any, str]) -> int:
    """Carica e inizializza JSON voci (`load_json_entries`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        json_path (str): Percorso sul filesystem per JSON percorso (`json_path`).
        translations (dict[Any, str]): Parametro relativo a traduzioni (`translations`).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    if not os.path.exists(json_path):
        return 0
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        count = 0
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, dict):
                    for src, trans in v.items():
                        if isinstance(trans, str):
                            translations[(k, src)] = trans
                            translations[src] = trans
                            count += 1
                elif isinstance(v, str):
                    if k not in translations or (translations[k] == k and v != k):
                        translations[k] = v
                    elif v != k:
                        translations[k] = v
                    count += 1
        return count
    except Exception:
        return 0


def lookup_translation(
    translations: dict[Any, str],
    context: str,
    source_text: str,
) -> Optional[str]:
    """Individua e risolve traduzione (`lookup_translation`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        translations (dict[Any, str]): Parametro relativo a traduzioni (`translations`).
        context (str): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
        source_text (str): Stringa o testo per sorgente testo (`source_text`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if (context, source_text) in translations:
        return translations[(context, source_text)]

    if ("", source_text) in translations:
        return translations[("", source_text)]

    if source_text in translations:
        return translations[source_text]

    stripped = source_text.strip()
    if (context, stripped) in translations:
        return translations[(context, stripped)]
    if stripped in translations:
        return translations[stripped]

    return None


class TrAstExtractor(ast.NodeVisitor):
    """Classe `TrAstExtractor` che rappresenta e gestisce traduzione ast extractor (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        context: Contesto browser Playwright (comprensivo di cookie SSO e storage state).
        extracted (list[tuple[str, str]]): Parametro relativo a extracted (`extracted`).
        dynamic_warnings (list[tuple[int, str]]): Parametro relativo a dinamico avvisi (`dynamic_warnings`).
    """

    def __init__(self, default_context: str = "MainWindow") -> None:
        """Inizializza una nuova istanza di `TrAstExtractor` configurando lo stato interno e le dipendenze.

        Args:
            default_context (str): Parametro relativo a predefinito contesto (`default_context`).
        """
        self.context = default_context
        self.extracted: list[tuple[str, str]] = []
        self.dynamic_warnings: list[tuple[int, str]] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """Esegue l'operazione di visita classe def (`visit_ClassDef`) di `TrAstExtractor`.

        Args:
            node (ast.ClassDef): Parametro relativo a nodo (`node`).
        """
        old_ctx = self.context
        self.context = node.name
        self.generic_visit(node)
        self.context = old_ctx

    def visit_Call(self, node: ast.Call) -> None:
        """Esegue l'operazione di visita chiamata (`visit_Call`) di `TrAstExtractor`.

        Args:
            node (ast.Call): Parametro relativo a nodo (`node`).
        """
        is_tr = False
        if isinstance(node.func, ast.Attribute) and node.func.attr == "tr":
            is_tr = True
        elif isinstance(node.func, ast.Name) and node.func.id == "tr":
            is_tr = True

        if is_tr and node.args:
            first_arg = node.args[0]
            if isinstance(first_arg, ast.Constant) and isinstance(first_arg.value, str):
                self.extracted.append((self.context, first_arg.value))
            elif isinstance(first_arg, (ast.JoinedStr, ast.BinOp, ast.IfExp)):
                self.dynamic_warnings.append((node.lineno, self.context))

        self.generic_visit(node)


class TranslationService:
    """Classe `TranslationService` che rappresenta e gestisce traduzione servizio (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        AVAILABLE_LANGUAGES (dict[str, str]): Parametro relativo a disponibili lingue (`AVAILABLE_LANGUAGES`).
        _current_lang (str): Parametro relativo a corrente lingua (`_current_lang`).
    """

    AVAILABLE_LANGUAGES: dict[str, str] = AVAILABLE_LANGUAGES
    _current_lang: str = "it"

    @classmethod
    def get_available_languages(cls) -> list[tuple[str, str]]:
        """Recupera e restituisce disponibili lingue (`get_available_languages`) di `TranslationService`.

        Returns:
            list[tuple[str, str]]: Collezione degli elementi estratti o elaborati.
        """
        return list(cls.AVAILABLE_LANGUAGES.items())

    @classmethod
    def get_current_language(cls) -> str:
        """Recupera e restituisce corrente lingua (`get_current_language`) di `TranslationService`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return cls._current_lang

    @classmethod
    def normalize_language(cls, lang_code: Optional[str]) -> str:
        """Normalizza e trasforma lingua (`normalize_language`) di `TranslationService`.

        Args:
            lang_code (Optional[str]): Codice ISO della lingua (es. `'it'` o `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        lang_clean = (lang_code or "it").strip().lower()
        return lang_clean if lang_clean in cls.AVAILABLE_LANGUAGES else "it"

    @classmethod
    def set_current_language(cls, lang_code: str, persist: bool = True) -> str:
        """Imposta e aggiorna corrente lingua (`set_current_language`) di `TranslationService`.

        Args:
            lang_code (str): Codice ISO della lingua (es. `'it'` o `'en'`).
            persist (bool): Parametro relativo a persistenza (`persist`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        lang_clean = cls.normalize_language(lang_code)
        cls._current_lang = lang_clean
        if persist:
            set_configured_ui_language(lang_clean)
        return lang_clean

    @classmethod
    def get_preferred_language(cls, preferred_lang: Optional[str] = None) -> str:
        """Recupera e restituisce preferred lingua (`get_preferred_language`) di `TranslationService`.

        Args:
            preferred_lang (Optional[str]): Parametro relativo a preferred lingua (`preferred_lang`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return preferred_lang or get_configured_ui_language() or "it"

    @classmethod
    def discover_catalog_paths(cls, lang_code: str) -> list[str]:
        """Esegue l'operazione di rilevamento catalogo percorsi (`discover_catalog_paths`) di `TranslationService`.

        Args:
            lang_code (str): Codice ISO della lingua (es. `'it'` o `'en'`).

        Returns:
            list[str]: Collezione degli elementi estratti o elaborati.
        """
        locale_map = {"it": "it_IT", "en": "en_US"}
        prefix = locale_map.get(lang_code, f"{lang_code}_{lang_code.upper()}")
        candidates = [
            resource_path(f"locales/{prefix}.ts"),
            resource_path(f"locales/{lang_code}.ts"),
            resource_path(f"locales/translations_{lang_code}.json"),
            resource_path(f"locales/ui_{lang_code}.json"),
            resource_path(f"locales/{prefix}.qm"),
        ]
        return [path for path in candidates if os.path.exists(path)]

    @classmethod
    def scan_dynamic_tr_warnings(cls, source_dirs: list[str]) -> list[tuple[str, int, str]]:
        """Elenca gli elementi relativi a dinamico traduzione avvisi (`scan_dynamic_tr_warnings`) di `TranslationService`.

        Args:
            source_dirs (list[str]): Parametro relativo a sorgente dirs (`source_dirs`).

        Returns:
            list[tuple[str, int, str]]: Collezione degli elementi estratti o elaborati.
        """
        warnings: list[tuple[str, int, str]] = []

        def check_file(f_path: str, default_ctx: str) -> None:
            """Verifica e valida file (`check_file`) di `TranslationService`.

            Args:
                f_path (str): Percorso sul filesystem per f percorso (`f_path`).
                default_ctx (str): Parametro relativo a predefinito contesto (`default_ctx`).
            """
            try:
                with open(f_path, "r", encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), filename=f_path)
                extractor = TrAstExtractor(default_context=default_ctx)
                extractor.visit(tree)
                for lineno, ctx in extractor.dynamic_warnings:
                    warnings.append((f_path, lineno, ctx))
            except Exception:
                pass

        for s_item in source_dirs:
            if not os.path.exists(s_item):
                continue
            if os.path.isfile(s_item):
                ctx_name = "MainWindow" if "main" in s_item.lower() else os.path.splitext(os.path.basename(s_item))[0]
                check_file(s_item, ctx_name)
            else:
                for root, _, files in os.walk(s_item):
                    for f in files:
                        if f.endswith(".py"):
                            check_file(os.path.join(root, f), os.path.splitext(f)[0])
        return warnings

    @classmethod
    def extract_strings(
        cls,
        source_dirs: list[str],
        output_ts_path: str,
        target_lang: str = "it_IT",
    ) -> int:
        """Analizza ed estrae stringhe (`extract_strings`) di `TranslationService`.

        Args:
            source_dirs (list[str]): Parametro relativo a sorgente dirs (`source_dirs`).
            output_ts_path (str): Percorso sul filesystem per output TeamSystem percorso (`output_ts_path`).
            target_lang (str): Parametro relativo a destinazione / target lingua (`target_lang`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        all_strings: dict[str, set[str]] = {}

        def process_py_file(f_path: str, default_ctx: str) -> None:
            """Esegue la procedura di py file (`process_py_file`) di `TranslationService`.

            Args:
                f_path (str): Percorso sul filesystem per f percorso (`f_path`).
                default_ctx (str): Parametro relativo a predefinito contesto (`default_ctx`).
            """
            try:
                with open(f_path, "r", encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), filename=f_path)
                extractor = TrAstExtractor(default_context=default_ctx)
                extractor.visit(tree)
                for ctx, src in extractor.extracted:
                    all_strings.setdefault(ctx, set()).add(src)
            except Exception:
                pass

        for s_item in source_dirs:
            if not os.path.exists(s_item):
                continue
            if os.path.isfile(s_item):
                ctx_name = "MainWindow" if "main" in s_item.lower() else os.path.splitext(os.path.basename(s_item))[0]
                process_py_file(s_item, ctx_name)
            else:
                for root, _, files in os.walk(s_item):
                    for f in files:
                        if f.endswith(".py"):
                            f_path = os.path.join(root, f)
                            process_py_file(f_path, os.path.splitext(f)[0])

        existing_translations: dict[tuple[str, str], tuple[str, str]] = {}
        global_existing: dict[str, tuple[str, str]] = {}
        if os.path.exists(output_ts_path):
            try:
                tree = ET.parse(output_ts_path)
                root = tree.getroot()
                for ctx_elem in root.findall("context"):
                    cname = ctx_elem.find("name").text if ctx_elem.find("name") is not None else ""
                    cname = (cname or "").strip()
                    for msg_elem in ctx_elem.findall("message"):
                        src_e = msg_elem.find("source")
                        trans_e = msg_elem.find("translation")
                        if src_e is not None and trans_e is not None:
                            src = src_e.text or ""
                            trans = trans_e.text or ""
                            t_type = trans_e.get("type", "")
                            existing_translations[(cname, src)] = (trans, t_type)
                            if trans and t_type != "unfinished":
                                if src not in global_existing or (global_existing[src][0] == src and trans != src):
                                    global_existing[src] = (trans, t_type)
            except Exception:
                pass

        ts_elem = ET.Element("TS", {"version": "2.1", "language": target_lang})
        total_messages = 0

        for ctx in sorted(all_strings.keys()):
            sources = sorted(all_strings[ctx])
            if not sources:
                continue
            ctx_elem = ET.SubElement(ts_elem, "context")
            name_elem = ET.SubElement(ctx_elem, "name")
            name_elem.text = ctx

            for src in sources:
                total_messages += 1
                msg_elem = ET.SubElement(ctx_elem, "message")
                src_elem = ET.SubElement(msg_elem, "source")
                src_elem.text = src

                trans_val, t_type = existing_translations.get((ctx, src), ("", "unfinished"))
                if not trans_val and src in global_existing:
                    trans_val, t_type = global_existing[src]

                trans_attrs = {}
                if t_type:
                    trans_attrs["type"] = t_type
                trans_elem = ET.SubElement(msg_elem, "translation", trans_attrs)
                trans_elem.text = trans_val

        ET.indent(ts_elem, space="    ")
        os.makedirs(os.path.dirname(os.path.abspath(output_ts_path)), exist_ok=True)
        with open(output_ts_path, "wb") as f:
            f.write(b'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n')
            f.write(ET.tostring(ts_elem, encoding="utf-8"))

        return total_messages


def get_ui_lang_code() -> str:
    """Recupera e restituisce interfaccia utente (UI) lingua codice (`get_ui_lang_code`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return (TranslationService.get_current_language() or "it").strip().upper()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "extract":
        target = sys.argv[2] if len(sys.argv) > 2 else "locales/it_IT.ts"
        count = TranslationService.extract_strings(["main.py", "ui", "features"], target)
        print(f"Extracted {count} messages to {target}")
