"""Test di purezza Thin Client: zero cartelle DB/Server e avvio isolato PyQt6 100% HTTP."""
from __future__ import annotations

import ast
import importlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

_FORBIDDEN_DIRS = (
    "core/db",
    "microservices/server",
    "microservices/core_api",
    "microservices/pms_service",
    "microservices/payments_service",
    "services/teamsystem",
    "services/teya",
    "services/scheduler",
    "vendor/firebird",
)

_FORBIDDEN_IMPORTS = (
    "sqlalchemy",
    "firebird",
    "core.db",
    "playwright",
    "fastapi",
    "uvicorn",
    "docxtpl",
    "jinja2",
    "openpyxl",
    "services.teamsystem",
    "services.scheduler",
    "services.teya",
)


def test_client_repo_excludes_server_directories() -> None:
    """Verifica l'assenza fisica delle cartelle DB/Server nel repository Client (`test_client_repo_excludes_server_directories`)."""
    present = [rel for rel in _FORBIDDEN_DIRS if (ROOT / rel).exists()]
    assert present == [], f"Cartelle Server presenti per errore in paolosoft-client: {present}"


def test_client_repo_modules_have_no_backend_imports() -> None:
    """Verifica via AST completo che nessun modulo Client importi librerie Server o DB nemmeno localmente (`test_client_repo_modules_have_no_backend_imports`)."""
    violations: list[str] = []
    for py_path in sorted(ROOT.rglob("*.py")):
        if "tests" in py_path.parts or "venv" in py_path.parts or ".venv" in py_path.parts:
            continue
        tree = ast.parse(py_path.read_text(encoding="utf-8-sig"), filename=str(py_path))
        for node in ast.walk(tree):
            mods = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            )
            for mod in mods:
                if any(mod == f or mod.startswith(f"{f}.") for f in _FORBIDDEN_IMPORTS):
                    violations.append(f"{py_path.relative_to(ROOT)}:{node.lineno} imports {mod}")
    assert violations == [], f"Import Server/DB presenti in Client: {violations}"


def test_client_features_respect_hexagonal_ui_ports_boundary() -> None:
    """Verifica via AST completo che nessun modulo in `features/` importi direttamente `ui.*` (`test_client_features_respect_hexagonal_ui_ports_boundary`)."""
    violations: list[str] = []
    features_dir = ROOT / "features"
    for py_path in sorted(features_dir.rglob("*.py")):
        tree = ast.parse(py_path.read_text(encoding="utf-8-sig"), filename=str(py_path))
        for node in ast.walk(tree):
            mods = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            )
            for mod in mods:
                if mod == "ui" or mod.startswith("ui."):
                    violations.append(f"{py_path.relative_to(ROOT)}:{node.lineno} imports {mod}")
    assert violations == [], f"Violazioni architettura esagonale (`features/` -> `ui.*`): {violations}"


def test_client_core_packages_import_cleanly() -> None:
    """Verifica l'importazione completa dei moduli principali di `paolosoft-client` (`test_client_core_packages_import_cleanly`)."""
    for mod in (
        "main",
        "api_sdk",
        "api_sdk.remote_catalogs",
        "features.quotes.remote_mapper",
        "ui.shell.splash_screen",
        "ui.shell.bootstrap",
        "ui.shell.main_window",
        "features.quotes.ui.dashboard_tab",
        "features.quotes.ui.generator",
        "ui.settings",
    ):
        importlib.import_module(mod)
