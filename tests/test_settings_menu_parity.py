"""Test di parità tra la barra laterale di `SettingsTab` e i sottomenu `&Settings` di `MenuBarController` (`tests/test_settings_menu_parity.py`)."""
from __future__ import annotations

import ast
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QMainWindow, QMenu


def _extract_sidebar_section_keys() -> set[str]:
    """Estrae dal sorgente di `SettingsTab._build_sidebar_navigation` tutte le chiavi sezione registrate (`_extract_sidebar_section_keys`).

    Returns:
        set[str]: Insieme delle chiavi di sezione esposte nella barra laterale Impostazioni.
    """
    src = (Path(__file__).resolve().parents[1] / "ui" / "settings" / "tab.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_build_sidebar_navigation":
            for inner in ast.walk(node):
                if (
                    isinstance(inner, ast.Tuple)
                    and len(inner.elts) == 2
                    and isinstance(inner.elts[0], ast.Constant)
                    and isinstance(inner.elts[0].value, str)
                    and isinstance(inner.elts[1], ast.Call)
                ):
                    keys.add(inner.elts[0].value)
    return keys


def test_settings_menubar_contains_all_sidebar_sections_and_activates_them() -> None:
    """Verifica che tutte le 25 sezioni di `SettingsTab` siano presenti nel menu `&Settings` e aprano la sezione corretta."""
    from ui.shell.menu_bar import MenuBarController
    from ui.shell.home_registry import HomeLauncherRegistry

    _app = QApplication.instance() or QApplication([])

    opened_sections: list[str | int] = []

    class _DummyWindow(QMainWindow):
        """Finestra principale minima per istanziare `MenuBarController` nei test (`_DummyWindow`)."""

        def open_settings_section(self, section: str | int) -> None:
            """Registra la sezione richiesta dal menu (`open_settings_section`)."""
            opened_sections.append(section)

        def create_new_document(self) -> None:
            """Stub azione nuovo documento (`create_new_document`)."""

        def open_dashboard(self) -> None:
            """Stub azione archivio documenti (`open_dashboard`)."""

        def show_home(self) -> None:
            """Stub azione Home (`show_home`)."""

        def show_generator(self) -> None:
            """Stub azione Document Generator (`show_generator`)."""

        def show_dashboard(self) -> None:
            """Stub azione Dashboard (`show_dashboard`)."""

        def show_breakfast_report(self) -> None:
            """Stub azione Report Colazioni (`show_breakfast_report`)."""

        def show_housekeeping_report(self) -> None:
            """Stub azione Situazione Governante (`show_housekeeping_report`)."""

        def show_checkin_mobile(self) -> None:
            """Stub azione Check-in Mobile (`show_checkin_mobile`)."""

        def show_night_audit_dialog(self) -> None:
            """Stub azione Controllo Addebiti Bar & Ristorante (`show_night_audit_dialog`)."""

        def show_credits_audit_dialog(self) -> None:
            """Stub azione Controllo Accrediti & Incassi (`show_credits_audit_dialog`)."""

        def open_teya_auth_dialog(self) -> None:
            """Stub azione autenticazione Teya (`open_teya_auth_dialog`)."""

        def open_server_connection_dialog(self) -> None:
            """Stub azione connessione server (`open_server_connection_dialog`)."""

    win = _DummyWindow()
    try:
        ctrl = MenuBarController(win)  # type: ignore[arg-type]
        ctrl.build()

        menu_src = (Path(__file__).resolve().parents[1] / "ui" / "shell" / "menu_bar.py").read_text(encoding="utf-8")
        menu_tree = ast.parse(menu_src)
        menu_keys: set[str] = set()
        for node in ast.walk(menu_tree):
            if isinstance(node, ast.FunctionDef) and node.name == "_build_settings_menu":
                for inner in ast.walk(node):
                    if (
                        isinstance(inner, ast.Tuple)
                        and len(inner.elts) == 2
                        and isinstance(inner.elts[0], ast.Constant)
                        and isinstance(inner.elts[0].value, str)
                        and isinstance(inner.elts[1], ast.Lambda)
                    ):
                        key = inner.elts[0].value
                        if not key.startswith("__action:"):
                            menu_keys.add(key)

        sidebar_keys = _extract_sidebar_section_keys()
        assert len(sidebar_keys) >= 25
        assert "pms_pos" in sidebar_keys
        assert "checkin_ai" in sidebar_keys
        assert "night_audit" in sidebar_keys
        assert sidebar_keys.issubset(menu_keys)

        # Verifica attivazione reale delle QAction per pms_pos e checkin_ai
        settings_menu: QMenu = win.settings_menu  # type: ignore[attr-defined]
        pms_actions = []
        auto_actions = []
        for top_act in settings_menu.actions():
            sub = top_act.menu()
            if sub is None:
                continue
            for sub_act in sub.actions():
                txt = sub_act.text()
                if "Catalogo POS" in txt:
                    pms_actions.append(sub_act)
                elif "AI & OCR Check-in" in txt:
                    auto_actions.append(sub_act)

        assert len(pms_actions) == 1
        assert len(auto_actions) == 1
        pms_actions[0].trigger()
        auto_actions[0].trigger()
        assert "pms_pos" in opened_sections
        assert "checkin_ai" in opened_sections

        # Verifica anche le keyword di ricerca rapida sulla tile Impostazioni della Home
        tile = HomeLauncherRegistry.get_tile("system.settings")
        assert tile is not None
        assert {"pos", "catalogo pos", "ollama", "ai", "ocr"}.issubset(set(tile.keywords))
    finally:
        win.close()
