"""Modulo `core/paths.py` dedicato a percorsi (del nucleo infrastrutturale di PaoloSoft)."""
import os
import re
from typing import Optional

PROJECT_ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def resource_path(relative_path: str) -> str:
    """Esegue l'operazione di risorsa / camera percorso (`resource_path`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        relative_path (str): Percorso sul filesystem per relative percorso (`relative_path`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return os.path.join(PROJECT_ROOT, relative_path)


def app_dir() -> str:
    """Esegue l'operazione di applicazione directory (`app_dir`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return PROJECT_ROOT


def data_path(relative_path: str) -> str:
    """Restituisce il percorso dati relativo alla radice applicativa o a `PAOLOSOFT_DATA_DIR` (`data_path`).

    Args:
        relative_path (str): Percorso relativo di sottocartella o file dati.

    Returns:
        str: Percorso assoluto risultante su filesystem.
    """
    env_data = (os.environ.get("PAOLOSOFT_DATA_DIR") or "").strip()
    base_dir = os.path.abspath(env_data) if env_data else app_dir()
    return os.path.join(base_dir, relative_path)


def resolve_project_subpath(raw_path: Optional[str], default_relative: str) -> str:
    """Risolve un percorso configurato in `config.json` gestendo sia path relativi sia assoluti/UNC (`resolve_project_subpath`).

    Args:
        raw_path (Optional[str]): Percorso grezzo da `config.json` (relativo alla cartella server oppure assoluto/UNC).
        default_relative (str): Sottopercorso predefinito relativo alla radice applicativa.

    Returns:
        str: Percorso normalizzato pronto per la creazione/accesso su disco.
    """
    cleaned = str(raw_path or "").strip()
    if not cleaned:
        return data_path(default_relative)
    if cleaned.startswith(("\\\\", "//")) or os.path.isabs(cleaned):
        return os.path.normpath(cleaned)
    return os.path.normpath(os.path.join(app_dir(), cleaned))


def ensure_dir(path: Optional[str], fallback_relative: str) -> str:
    """Verifica e valida directory (`ensure_dir`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (Optional[str]): Percorso del file o della directory sul filesystem.
        fallback_relative (str): Parametro relativo a fallback relative (`fallback_relative`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if path and path.strip():
        try:
            os.makedirs(path, exist_ok=True)
            return path
        except OSError:
            pass
    fallback = data_path(fallback_relative)
    os.makedirs(fallback, exist_ok=True)
    return fallback


def sanitize_filename_component(value: str, fallback: str = "Guest") -> str:
    """Normalizza e trasforma nome file componente (`sanitize_filename_component`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        value (str): Valore da assegnare, convertire o validare.
        fallback (str): Parametro relativo a fallback (`fallback`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cleaned = _INVALID_FILENAME_CHARS.sub("_", (value or "").strip())
    cleaned = cleaned.strip(". ")
    return cleaned if cleaned else fallback
