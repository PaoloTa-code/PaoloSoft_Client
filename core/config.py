"""Modulo `core/config.py` dedicato a configurazione (del nucleo infrastrutturale di PaoloSoft)."""
from core.exceptions import ConfigurationFormatError
import copy
import json
import logging
import os
import re
import secrets
import threading
from typing import Any, Callable, Optional

from core.fs_atomic import atomic_write_json
from core.paths import app_dir, resolve_project_subpath

logger = logging.getLogger(__name__)

CONFIG_FILENAME = "config.json"
LAN_API_TOKEN_HEADER = "X-PaoloSoft-Token"
_CONFIG_LOCK = threading.RLock()
_CONFIG_CACHE: Optional[tuple[str, int, int, dict[str, Any]]] = None

MICROSERVICE_PORT_DEFAULTS: dict[str, int] = {
    "core_api": 27400,
    "pms": 27401,
    "payments": 27402,
    "email": 27403,
    "messaging": 27404,
    "document": 27405,
}

UNIFIED_SERVER_PORT: int = MICROSERVICE_PORT_DEFAULTS["core_api"]
UNIFIED_SERVER_SERVICES: frozenset[str] = frozenset({"core_api", "pms", "payments", "email", "document"})

DEFAULT_MICROSERVICE_ENDPOINTS: dict[str, str] = {
    svc: f"http://127.0.0.1:{MICROSERVICE_PORT_DEFAULTS['messaging'] if svc == 'messaging' else UNIFIED_SERVER_PORT}"
    for svc in MICROSERVICE_PORT_DEFAULTS
}

DEFAULT_MICROSERVICE_TIMEOUTS: dict[str, float] = {
    "core_api": 300.0,
    "pms": 150.0,
    "payments": 120.0,
    "email": 60.0,
    "messaging": 60.0,
    "document": 90.0,
}


def get_config_path() -> str:
    """Recupera e restituisce configurazione percorso (`get_config_path`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    env_cfg = (os.environ.get("PAOLOSOFT_CONFIG_PATH") or "").strip()
    if env_cfg:
        return os.path.abspath(env_cfg)
    return os.path.join(app_dir(), CONFIG_FILENAME)


def invalidate_config_cache() -> None:
    """Esegue l'operazione di invalidazione configurazione cache (`invalidate_config_cache`) (del nucleo infrastrutturale di PaoloSoft).
    """
    global _CONFIG_CACHE
    with _CONFIG_LOCK:
        _CONFIG_CACHE = None


def _update_config_cache(path: str, data: dict[str, Any]) -> None:
    """Aggiorna e sincronizza configurazione cache (`_update_config_cache`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (str): Percorso del file o della directory sul filesystem.
        data (dict[str, Any]): Dizionario o payload di dati strutturati.
    """
    global _CONFIG_CACHE
    abs_p = os.path.abspath(path)
    try:
        st = os.stat(abs_p)
        _CONFIG_CACHE = (abs_p, st.st_mtime_ns, st.st_size, copy.deepcopy(data))
    except OSError:
        _CONFIG_CACHE = None


def _load_config_strict() -> dict[str, Any]:
    """Carica e inizializza configurazione rigoroso (`_load_config_strict`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.

    Raises:
        ConfigurationFormatError: Se si verifica una condizione di errore gestita da `ConfigurationFormatError`.
    """
    path = get_config_path()
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8-sig") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError as exc:
            raise ConfigurationFormatError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationFormatError(f"Invalid JSON object in {path}")
    return data


def load_config() -> dict:
    """Carica e inizializza configurazione (`load_config`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        dict: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    global _CONFIG_CACHE
    with _CONFIG_LOCK:
        path = get_config_path()
        abs_p = os.path.abspath(path)
        try:
            st = os.stat(abs_p)
        except OSError:
            _CONFIG_CACHE = None
            return {}
        if (
            _CONFIG_CACHE is not None
            and _CONFIG_CACHE[0] == abs_p
            and _CONFIG_CACHE[1] == st.st_mtime_ns
            and _CONFIG_CACHE[2] == st.st_size
        ):
            return copy.deepcopy(_CONFIG_CACHE[3])
        try:
            data = _load_config_strict()
            _CONFIG_CACHE = (abs_p, st.st_mtime_ns, st.st_size, copy.deepcopy(data))
            return data
        except Exception as exc:
            _CONFIG_CACHE = None
            logger.warning("Could not read configuration file %s: %s", path, exc)
            return {}


def save_config(data: dict) -> None:
    """Salva in modo persistente configurazione (`save_config`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        data (dict): Dizionario o payload di dati strutturati.
    """
    with _CONFIG_LOCK:
        path = get_config_path()
        try:
            atomic_write_json(path, data, indent=2, ensure_ascii=False)
            _update_config_cache(path, data)
        except Exception as exc:
            invalidate_config_cache()
            logger.warning("Could not save configuration file %s: %s", path, exc)


def _update_config(mutator: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    """Aggiorna e sincronizza configurazione (`_update_config`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        mutator (Callable[[dict[str, Any]], None]): Parametro relativo a mutator (`mutator`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    with _CONFIG_LOCK:
        path = get_config_path()
        cfg = _load_config_strict()
        mutator(cfg)
        atomic_write_json(path, cfg, indent=2, ensure_ascii=False)
        _update_config_cache(path, cfg)
        return cfg


def get_lan_api_token() -> Optional[str]:
    """Recupera e restituisce rete LAN API token (`get_lan_api_token`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    env_tok = (os.environ.get("PAOLOSOFT_API_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    cfg = load_config()
    ms = cfg.get("microservices")
    if isinstance(ms, dict):
        raw = str(ms.get("api_token") or "").strip()
        if raw:
            return raw
    top_level = str(cfg.get("lan_api_token") or "").strip()
    return top_level or None


def set_lan_api_token(token: Optional[str]) -> Optional[str]:
    """Imposta e aggiorna rete LAN API token (`set_lan_api_token`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        token (Optional[str]): Token di accesso o autenticazione.

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cleaned = (token or "").strip()

    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        curr = cfg.get("microservices")
        ms = dict(curr) if isinstance(curr, dict) else {}
        if cleaned:
            ms["api_token"] = cleaned
        else:
            ms.pop("api_token", None)
        cfg["microservices"] = ms

    _update_config(_mutate)
    return cleaned or None


def ensure_lan_api_token() -> str:
    """Verifica e valida rete LAN API token (`ensure_lan_api_token`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    with _CONFIG_LOCK:
        existing = get_lan_api_token()
        if existing:
            return existing
        generated = secrets.token_urlsafe(32)
        set_lan_api_token(generated)
        return generated


def normalize_database_target(path: str) -> str:
    """Normalizza e trasforma database destinazione / target (`normalize_database_target`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (str): Percorso del file o della directory sul filesystem.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cleaned = path.strip()
    lower = cleaned.lower()
    if (
        lower.startswith(("firebird://", "firebird+firebird://"))
        or (":" in cleaned and not os.path.splitdrive(cleaned)[0])
    ):
        return cleaned
    return os.path.normpath(cleaned)


def get_configured_database_path() -> Optional[str]:
    """Recupera e restituisce configurato database percorso (`get_configured_database_path`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cfg = load_config()
    path = cfg.get("database_path")
    if path and isinstance(path, str) and path.strip():
        return normalize_database_target(path)
    return None


def set_configured_database_path(path: Optional[str]) -> None:
    """Imposta e aggiorna configurato database percorso (`set_configured_database_path`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (Optional[str]): Percorso del file o della directory sul filesystem.
    """
    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        if path and isinstance(path, str) and path.strip():
            cfg["database_path"] = normalize_database_target(path)
        else:
            cfg["database_path"] = ""

    _update_config(_mutate)


def get_fallback_origin_database_path() -> Optional[str]:
    """Recupera e restituisce fallback origine database percorso (`get_fallback_origin_database_path`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cfg = load_config()
    origin = cfg.get("fallback_origin_database_path")
    if origin and isinstance(origin, str) and origin.strip():
        return normalize_database_target(origin)
    return None


def set_fallback_origin_database_path(path: Optional[str]) -> None:
    """Imposta e aggiorna fallback origine database percorso (`set_fallback_origin_database_path`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (Optional[str]): Percorso del file o della directory sul filesystem.
    """
    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        if path and isinstance(path, str) and path.strip():
            cfg["fallback_origin_database_path"] = normalize_database_target(path)
        else:
            cfg.pop("fallback_origin_database_path", None)

    _update_config(_mutate)


def get_configured_ui_language() -> str:
    """Recupera e restituisce configurato interfaccia utente (UI) lingua (`get_configured_ui_language`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cfg = load_config()
    lang = cfg.get("ui_language")
    if lang and isinstance(lang, str) and lang.strip():
        return lang.strip().lower()
    return "it"


def set_configured_ui_language(lang_code: str) -> None:
    """Imposta e aggiorna configurato interfaccia utente (UI) lingua (`set_configured_ui_language`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        lang_code (str): Codice ISO della lingua (es. `'it'` o `'en'`).
    """
    cleaned = (lang_code or "it").strip().lower()

    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        cfg["ui_language"] = cleaned

    _update_config(_mutate)


def get_microservices_config() -> dict[str, Any]:
    """Recupera e restituisce microservizi configurazione (`get_microservices_config`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    cfg = load_config()
    raw = cfg.get("microservices")
    ms = dict(raw) if isinstance(raw, dict) else {}

    mode = "http"
    bind_host = str(
        os.environ.get("PAOLOSOFT_BIND_HOST") or ms.get("bind_host") or "127.0.0.1"
    ).strip() or "127.0.0.1"

    raw_endpoints = ms.get("endpoints") if isinstance(ms.get("endpoints"), dict) else {}
    eff_server_port = get_server_port()
    eff_bridge_port = int(get_whatsapp_bridge_config().get("bridge_port") or MICROSERVICE_PORT_DEFAULTS["messaging"])
    endpoints: dict[str, str] = {}
    for svc, default_url in DEFAULT_MICROSERVICE_ENDPOINTS.items():
        if svc in UNIFIED_SERVER_SERVICES:
            dyn_default = f"http://127.0.0.1:{eff_server_port}"
        elif svc == "messaging":
            dyn_default = f"http://127.0.0.1:{eff_bridge_port}"
        else:
            dyn_default = default_url
        env_key = f"PAOLOSOFT_{svc.upper()}_URL"
        raw_url = os.environ.get(env_key) or raw_endpoints.get(svc) or dyn_default
        endpoints[svc] = str(raw_url).strip().rstrip("/") or dyn_default

    raw_service_modes = ms.get("service_modes") if isinstance(ms.get("service_modes"), dict) else {}
    service_modes: dict[str, str] = {}
    for svc in MICROSERVICE_PORT_DEFAULTS:
        env_mode_key = f"PAOLOSOFT_{svc.upper()}_MODE"
        if os.environ.get(env_mode_key):
            service_modes[svc] = "http"
        elif svc in raw_service_modes and str(raw_service_modes[svc]).strip():
            service_modes[svc] = "http"

    raw_timeouts = ms.get("timeouts") if isinstance(ms.get("timeouts"), dict) else {}
    timeouts: dict[str, float] = {}
    for svc, default_to in DEFAULT_MICROSERVICE_TIMEOUTS.items():
        try:
            timeouts[svc] = max(1.0, float(raw_timeouts.get(svc, default_to)))
        except (TypeError, ValueError):
            timeouts[svc] = default_to

    return {
        "mode": mode,
        "bind_host": bind_host,
        "endpoints": endpoints,
        "service_modes": service_modes,
        "timeouts": timeouts,
    }


def save_microservices_config(patch: dict[str, Any]) -> dict[str, Any]:
    """Salva in modo persistente microservizi configurazione (`save_microservices_config`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        patch (dict[str, Any]): Parametro relativo a aggiornamento parziale (`patch`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        curr = cfg.get("microservices")
        ms = dict(curr) if isinstance(curr, dict) else {}

        ms["mode"] = "http"
        if "bind_host" in patch:
            ms["bind_host"] = str(patch["bind_host"] or "127.0.0.1").strip() or "127.0.0.1"
        if "api_token" in patch:
            tok = str(patch["api_token"] or "").strip()
            if tok:
                ms["api_token"] = tok
            else:
                ms.pop("api_token", None)
        if "endpoints" in patch and isinstance(patch["endpoints"], dict):
            ep = dict(ms.get("endpoints") or {})
            for svc, url in patch["endpoints"].items():
                if svc in MICROSERVICE_PORT_DEFAULTS and str(url or "").strip():
                    ep[svc] = str(url).strip().rstrip("/")
            ms["endpoints"] = ep
        if "service_modes" in patch and isinstance(patch["service_modes"], dict):
            sm = dict(ms.get("service_modes") or {})
            for svc, mode_val in patch["service_modes"].items():
                if svc not in MICROSERVICE_PORT_DEFAULTS:
                    continue
                cleaned = str(mode_val or "").strip().lower()
                if cleaned == "http":
                    sm[svc] = "http"
                else:
                    sm.pop(svc, None)
            ms["service_modes"] = sm
        if "timeouts" in patch and isinstance(patch["timeouts"], dict):
            to = dict(ms.get("timeouts") or {})
            for svc, sec in patch["timeouts"].items():
                if svc in MICROSERVICE_PORT_DEFAULTS:
                    try:
                        to[svc] = max(1.0, float(sec))
                    except (TypeError, ValueError):
                        pass
            ms["timeouts"] = to

        cfg["microservices"] = ms

    _update_config(_mutate)
    return get_microservices_config()


def get_service_endpoint(service_key: str) -> str:
    """Recupera e restituisce servizio endpoint HTTP (`get_service_endpoint`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    ms = get_microservices_config()
    svc = (service_key or "").strip().lower()
    return ms["endpoints"].get(svc, DEFAULT_MICROSERVICE_ENDPOINTS.get(svc, "http://127.0.0.1:27400"))


def set_service_endpoint(service_key: str, url: str) -> None:
    """Imposta e aggiorna servizio endpoint HTTP (`set_service_endpoint`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).
        url (str): Parametro relativo a URL (`url`).
    """
    svc = (service_key or "").strip().lower()
    if svc not in MICROSERVICE_PORT_DEFAULTS:
        return
    save_microservices_config({"endpoints": {svc: url}})


def get_service_bind_host() -> str:
    """Recupera e restituisce servizio ascolto host (`get_service_bind_host`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return get_microservices_config()["bind_host"]


def set_service_bind_host(host: str) -> None:
    """Imposta e aggiorna servizio ascolto host (`set_service_bind_host`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        host (str): Parametro relativo a host (`host`).
    """
    save_microservices_config({"bind_host": host})


def get_service_timeout_seconds(service_key: str = "") -> float:
    """Recupera e restituisce servizio timeout secondi (`get_service_timeout_seconds`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    ms = get_microservices_config()
    svc = (service_key or "").strip().lower()
    return ms["timeouts"].get(svc, 60.0)


def get_scheduler_engine_enabled() -> bool:
    """Recupera e restituisce scheduler motore abilitato (`get_scheduler_engine_enabled`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    cfg = load_config()
    explicit = cfg.get("scheduler_engine_enabled")
    if isinstance(explicit, bool):
        return explicit
    ms = cfg.get("microservices") if isinstance(cfg.get("microservices"), dict) else {}
    bind_host = str(ms.get("bind_host") or "").strip().lower()
    if bind_host in ("0.0.0.0", "::"):
        return True
    ep = get_service_endpoint("core_api")
    return is_local_service_url(ep)


def set_scheduler_engine_enabled(enabled: Optional[bool]) -> None:
    """Imposta e aggiorna scheduler motore abilitato (`set_scheduler_engine_enabled`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        enabled (Optional[bool]): Parametro relativo a abilitato (`enabled`).
    """
    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        if enabled is None:
            cfg.pop("scheduler_engine_enabled", None)
        else:
            cfg["scheduler_engine_enabled"] = bool(enabled)

    _update_config(_mutate)


def is_local_service_url(url: str) -> bool:
    """Verifica la condizione relativa a locale servizio URL (`is_local_service_url`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        url (str): Parametro relativo a URL (`url`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    from urllib.parse import urlparse

    raw = (url or "").strip()
    if not raw:
        return True
    parsed = urlparse(raw if "://" in raw else f"http://{raw}")
    host = (parsed.hostname or "").strip().lower()
    return host in ("127.0.0.1", "localhost", "::1", "0.0.0.0", "")


def get_tray_notifications_config() -> dict[str, Any]:
    """Recupera e restituisce System Tray notifiche configurazione (`get_tray_notifications_config`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    cfg = load_config()
    raw = cfg.get("notifications")
    notif = dict(raw) if isinstance(raw, dict) else {}
    enabled = notif.get("tray_enabled")
    tray_enabled = True if enabled is None else bool(enabled)
    try:
        poll_seconds = max(5, min(int(notif.get("tray_poll_seconds", 30)), 3600))
    except (TypeError, ValueError):
        poll_seconds = 30
    notify_on_success = bool(notif.get("notify_on_success", False))
    return {
        "tray_enabled": tray_enabled,
        "tray_poll_seconds": poll_seconds,
        "notify_on_success": notify_on_success,
    }


def save_tray_notifications_config(
    *,
    tray_enabled: Optional[bool] = None,
    tray_poll_seconds: Optional[int] = None,
    notify_on_success: Optional[bool] = None,
) -> dict[str, Any]:
    """Salva in modo persistente System Tray notifiche configurazione (`save_tray_notifications_config`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        tray_enabled (Optional[bool]): Parametro relativo a System Tray abilitato (`tray_enabled`).
        tray_poll_seconds (Optional[int]): Parametro relativo a System Tray interrogazione periodica secondi (`tray_poll_seconds`).
        notify_on_success (Optional[bool]): Parametro relativo a notifica su success (`notify_on_success`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    def _mutate(cfg: dict[str, Any]) -> None:
        """Esegue l'operazione di mutazione (`_mutate`) (del nucleo infrastrutturale di PaoloSoft).

        Args:
            cfg (dict[str, Any]): Parametro relativo a configurazione (`cfg`).
        """
        curr = cfg.get("notifications")
        notif = dict(curr) if isinstance(curr, dict) else {}
        if tray_enabled is not None:
            notif["tray_enabled"] = bool(tray_enabled)
        if tray_poll_seconds is not None:
            try:
                notif["tray_poll_seconds"] = max(5, min(int(tray_poll_seconds), 3600))
            except (TypeError, ValueError):
                pass
        if notify_on_success is not None:
            notif["notify_on_success"] = bool(notify_on_success)
        cfg["notifications"] = notif

    _update_config(_mutate)
    return get_tray_notifications_config()


def get_server_port() -> int:
    """Restituisce la porta TCP configurata per il Server API Unificato (`get_server_port`).

    Returns:
        int: Numero di porta TCP valida (default `27400`).
    """
    env_port = (os.environ.get("PAOLOSOFT_SERVER_PORT") or "").strip()
    if env_port:
        try:
            port_val = int(env_port)
            if 1 <= port_val <= 65535:
                return port_val
        except ValueError:
            pass
    cfg = load_config()
    ms = cfg.get("microservices")
    raw_port = ms.get("server_port") if isinstance(ms, dict) else None
    if raw_port is None:
        raw_port = cfg.get("server_port")
    try:
        parsed = int(raw_port)
        if 1 <= parsed <= 65535:
            return parsed
    except (TypeError, ValueError):
        pass
    return UNIFIED_SERVER_PORT


_PATH_KEY_DEFAULTS: dict[str, str] = {
    "data_dir": "data",
    "backup_dir": "backup",
    "archive_dir": "archive",
    "logs_dir": "logs",
}


def get_configured_path(path_key: str, default_relative: str = "") -> str:
    """Restituisce un percorso operativo dalla sezione `paths` di `config.json` (`get_configured_path`).

    Args:
        path_key (str): Nome della chiave in `paths` (`backup_dir`, `archive_dir`, `logs_dir`, `data_dir`).
        default_relative (str): Sottopercorso relativo usato se la chiave non è valorizzata.

    Returns:
        str: Percorso risolto su filesystem locale o condivisione di rete.
    """
    cfg = load_config()
    paths_sec = cfg.get("paths")
    raw_val = paths_sec.get(path_key) if isinstance(paths_sec, dict) else None
    effective_default = default_relative or _PATH_KEY_DEFAULTS.get(path_key, path_key)
    return resolve_project_subpath(raw_val, effective_default)


def get_whatsapp_bridge_config() -> dict[str, Any]:
    """Restituisce le impostazioni di avvio del WhatsApp Desktop Bridge dal `config.json` Server (`get_whatsapp_bridge_config`).

    Returns:
        dict[str, Any]: Dizionario con `bridge_enabled`, `bridge_host`, `bridge_port` e `mode`.
    """
    cfg = load_config()
    raw = cfg.get("whatsapp")
    wa = dict(raw) if isinstance(raw, dict) else {}
    enabled = True if wa.get("bridge_enabled") is None else bool(wa.get("bridge_enabled"))
    host = str(wa.get("bridge_host") or "127.0.0.1").strip() or "127.0.0.1"
    try:
        port = int(wa.get("bridge_port") or MICROSERVICE_PORT_DEFAULTS["messaging"])
        if not (1 <= port <= 65535):
            port = MICROSERVICE_PORT_DEFAULTS["messaging"]
    except (TypeError, ValueError):
        port = MICROSERVICE_PORT_DEFAULTS["messaging"]
    mode = str(wa.get("mode") or "desktop_bridge").strip().lower() or "desktop_bridge"
    return {
        "bridge_enabled": enabled,
        "bridge_host": host,
        "bridge_port": port,
        "mode": mode,
    }


def get_server_auto_update_enabled() -> bool:
    """Indica se il Server portabile deve verificare aggiornamenti GitHub all'avvio del batch (`get_server_auto_update_enabled`).

    Returns:
        bool: `True` se `auto_update` è abilitato in `config.json`.
    """
    cfg = load_config()
    return bool(cfg.get("auto_update", False))


DEFAULT_CHECKIN_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_CHECKIN_VLM_MODEL = "qwen2.5vl:7b"
DEFAULT_CHECKIN_TIMEOUT_SECONDS = 120.0
DEFAULT_CHECKIN_NUM_CTX = 4096
DEFAULT_CHECKIN_KEEP_ALIVE: int | str = -1
DEFAULT_CHECKIN_OLLAMA_FLASH_ATTENTION = True
DEFAULT_CHECKIN_OLLAMA_KV_CACHE_TYPE = "q8_0"
DEFAULT_CHECKIN_OLLAMA_NUM_PARALLEL = 1
DEFAULT_CHECKIN_OLLAMA_MAX_LOADED_MODELS = 1
DEFAULT_CHECKIN_WARMUP_ON_STARTUP = True
DEFAULT_CHECKIN_OLLAMA_AUTOSTART = True
DEFAULT_CHECKIN_MAX_IMAGE_BYTES = 10 * 1024 * 1024
DEFAULT_CHECKIN_TARGET_IMAGE_BYTES = 700 * 1024
DEFAULT_CHECKIN_MAX_IMAGE_DIMENSION = 2400
DEFAULT_CHECKIN_VLM_MAX_IMAGE_DIMENSION = 1280
DEFAULT_CHECKIN_ALLOW_MOBILE_DIRECT_PMS_SUBMIT = False
DEFAULT_CHECKIN_PWA_HTTPS_ENABLED = True
DEFAULT_CHECKIN_PWA_HTTPS_PORT_OFFSET = 43

_MIN_CHECKIN_NUM_CTX = 1024
_MAX_CHECKIN_NUM_CTX = 65536
_MIN_CHECKIN_VLM_IMAGE_DIM = 512
_MAX_CHECKIN_VLM_IMAGE_DIM = 2400
_ALLOWED_OLLAMA_KV_CACHE_TYPES: frozenset[str] = frozenset({"f16", "q8_0", "q4_0"})
_OLLAMA_DURATION_RE = re.compile(r"^\d+(?:\.\d+)?(?:ns|us|µs|ms|s|m|h)$", re.IGNORECASE)


def normalize_ollama_kv_cache_type(
    raw_value: Any,
    *,
    default: str = DEFAULT_CHECKIN_OLLAMA_KV_CACHE_TYPE,
) -> str:
    """Normalizza il tipo di quantizzazione KV Cache di Ollama (`f16`, `q8_0`, `q4_0`) (`normalize_ollama_kv_cache_type`).

    Args:
        raw_value (Any): Valore grezzo configurato.
        default (str): Valore predefinito se non riconosciuto (default `'q8_0'`).

    Returns:
        str: Uno tra `'f16'`, `'q8_0'` o `'q4_0'`.
    """
    norm = str(raw_value or "").strip().lower()
    if norm in _ALLOWED_OLLAMA_KV_CACHE_TYPES:
        return norm
    return default


def _parse_bool_env(raw_value: Any, *, default: bool) -> bool:
    """Converte una variabile stringa/booleana (`'1'`, `'true'`, `'0'`, `'false'`) in booleano (`_parse_bool_env`).

    Args:
        raw_value (Any): Valore grezzo da env o configurazione.
        default (bool): Valore di ripiego se assente o vuoto.

    Returns:
        bool: Esito booleano normalizzato.
    """
    if raw_value is None:
        return default
    if isinstance(raw_value, bool):
        return raw_value
    low = str(raw_value).strip().lower()
    if low in ("1", "true", "yes", "on", "si", "sì"):
        return True
    if low in ("0", "false", "no", "off"):
        return False
    return default


def normalize_checkin_num_ctx(raw_value: Any, *, default: int = DEFAULT_CHECKIN_NUM_CTX) -> int:
    """Normalizza e limita la context window Ollama `num_ctx` nell'intervallo consentito (`normalize_checkin_num_ctx`).

    Args:
        raw_value (Any): Valore grezzo della finestra di contesto.
        default (int): Valore predefinito se `raw_value` non è interpretabile.

    Returns:
        int: Valore intero compreso tra `1024` e `65536`.
    """
    try:
        parsed = int(float(raw_value))
    except (TypeError, ValueError):
        parsed = int(default)
    return max(_MIN_CHECKIN_NUM_CTX, min(parsed, _MAX_CHECKIN_NUM_CTX))


def normalize_checkin_keep_alive(raw_value: Any, *, default: int | str = DEFAULT_CHECKIN_KEEP_ALIVE) -> int | str:
    """Normalizza il parametro `keep_alive` di Ollama (`-1`, `0`, secondi interi o durata es. `'30m'`) (`normalize_checkin_keep_alive`).

    Args:
        raw_value (Any): Valore grezzo proveniente da `config.json`, ambiente o API.
        default (int | str): Valore predefinito se `raw_value` è vuoto o non valido (default `-1`, sempre in VRAM).

    Returns:
        int | str: Valore pronto per essere serializzato nel campo top-level `keep_alive` di Ollama.
    """
    if raw_value is None or isinstance(raw_value, bool):
        return default
    if isinstance(raw_value, (int, float)):
        ival = int(raw_value)
        if ival < 0:
            return -1
        return ival
    txt = str(raw_value).strip()
    if not txt:
        return default
    if txt in ("-1", "forever", "always", "infinite"):
        return -1
    if txt.lstrip("-").isdigit():
        ival = int(txt)
        return -1 if ival < 0 else ival
    if _OLLAMA_DURATION_RE.match(txt):
        return txt.lower()
    return default


def resolve_checkin_model_num_ctx(model_name: str, checkin_cfg: Optional[dict[str, Any]] = None) -> int:
    """Risolve la context window (`num_ctx`) effettiva per uno specifico modello Ollama (`resolve_checkin_model_num_ctx`).

    Se il modello richiesto ha un override esplicito in `vlm_model_num_ctx` (confronto case-insensitive),
    restituisce quel valore; altrimenti utilizza il `num_ctx` globale configurato.

    Args:
        model_name (str): Tag modello Ollama (es. `'qwen3-vl:2b-instruct'`).
        checkin_cfg (Optional[dict[str, Any]]): Dizionario configurazione check-in già caricato (opzionale).

    Returns:
        int: Dimensione finestra di contesto `num_ctx` da inviare a Ollama.
    """
    cfg = checkin_cfg if isinstance(checkin_cfg, dict) else get_checkin_config()
    fallback_ctx = normalize_checkin_num_ctx(cfg.get("num_ctx"), default=DEFAULT_CHECKIN_NUM_CTX)
    target = str(model_name or "").strip().lower()
    per_model = cfg.get("vlm_model_num_ctx")
    if target and isinstance(per_model, dict):
        for key, val in per_model.items():
            if str(key or "").strip().lower() == target:
                return normalize_checkin_num_ctx(val, default=fallback_ctx)
    return fallback_ctx


def get_checkin_config() -> dict[str, Any]:
    """Restituisce la configurazione risolta per il Check-in da Smartphone e la pipeline OCR locale (`get_checkin_config`).

    Supporta override tramite variabili d'ambiente (`PAOLOSOFT_CHECKIN_OLLAMA_URL`,
    `PAOLOSOFT_CHECKIN_VLM_MODEL`, `PAOLOSOFT_CHECKIN_NUM_CTX`, `PAOLOSOFT_CHECKIN_KEEP_ALIVE`,
    `PAOLOSOFT_CHECKIN_VLM_MAX_IMAGE_DIMENSION`) così da consentire test da workstation di sviluppo
    verso un server Ollama remoto in VLAN senza alterare `config.json`.

    Returns:
        dict[str, Any]: Dizionario normalizzato con `ocr_enabled`, `ollama_base_url`,
            `vlm_model`, `timeout_seconds`, `num_ctx`, `vlm_model_num_ctx`, `keep_alive`,
            `max_image_bytes`, `max_image_dimension`, `vlm_max_image_dimension` e `media_dir`.
    """
    cfg = load_config()
    raw = cfg.get("checkin")
    sec = dict(raw) if isinstance(raw, dict) else {}

    ocr_enabled = True if sec.get("ocr_enabled") is None else bool(sec.get("ocr_enabled"))

    env_url = (os.environ.get("PAOLOSOFT_CHECKIN_OLLAMA_URL") or "").strip()
    ollama_url = (env_url or str(sec.get("ollama_base_url") or DEFAULT_CHECKIN_OLLAMA_URL)).strip().rstrip("/")
    if not ollama_url:
        ollama_url = DEFAULT_CHECKIN_OLLAMA_URL

    env_model = (os.environ.get("PAOLOSOFT_CHECKIN_VLM_MODEL") or "").strip()
    vlm_model = (env_model or str(sec.get("vlm_model") or DEFAULT_CHECKIN_VLM_MODEL)).strip()
    if not vlm_model:
        vlm_model = DEFAULT_CHECKIN_VLM_MODEL

    try:
        timeout_seconds = max(5.0, min(float(sec.get("timeout_seconds", DEFAULT_CHECKIN_TIMEOUT_SECONDS)), 300.0))
    except (TypeError, ValueError):
        timeout_seconds = DEFAULT_CHECKIN_TIMEOUT_SECONDS

    raw_model_ctx = sec.get("vlm_model_num_ctx")
    vlm_model_num_ctx: dict[str, int] = {}
    if isinstance(raw_model_ctx, dict):
        for k, v in raw_model_ctx.items():
            clean_k = str(k or "").strip()
            if clean_k:
                vlm_model_num_ctx[clean_k] = normalize_checkin_num_ctx(v, default=DEFAULT_CHECKIN_NUM_CTX)

    env_ctx = (os.environ.get("PAOLOSOFT_CHECKIN_NUM_CTX") or "").strip()
    if env_ctx:
        num_ctx = normalize_checkin_num_ctx(env_ctx, default=DEFAULT_CHECKIN_NUM_CTX)
    else:
        base_num_ctx = normalize_checkin_num_ctx(sec.get("num_ctx"), default=DEFAULT_CHECKIN_NUM_CTX)
        num_ctx = resolve_checkin_model_num_ctx(
            vlm_model,
            {"num_ctx": base_num_ctx, "vlm_model_num_ctx": vlm_model_num_ctx},
        )

    env_keep_alive = (os.environ.get("PAOLOSOFT_CHECKIN_KEEP_ALIVE") or "").strip()
    raw_keep_alive = env_keep_alive if env_keep_alive else sec.get("keep_alive", DEFAULT_CHECKIN_KEEP_ALIVE)
    keep_alive = normalize_checkin_keep_alive(raw_keep_alive, default=DEFAULT_CHECKIN_KEEP_ALIVE)

    env_fa = (os.environ.get("PAOLOSOFT_CHECKIN_FLASH_ATTENTION") or "").strip()
    ollama_flash_attention = _parse_bool_env(
        env_fa if env_fa else sec.get("ollama_flash_attention"),
        default=DEFAULT_CHECKIN_OLLAMA_FLASH_ATTENTION,
    )

    env_kv = (os.environ.get("PAOLOSOFT_CHECKIN_KV_CACHE_TYPE") or "").strip()
    ollama_kv_cache_type = normalize_ollama_kv_cache_type(
        env_kv if env_kv else sec.get("ollama_kv_cache_type"),
        default=DEFAULT_CHECKIN_OLLAMA_KV_CACHE_TYPE,
    )

    try:
        ollama_num_parallel = max(
            1,
            min(int(sec.get("ollama_num_parallel", DEFAULT_CHECKIN_OLLAMA_NUM_PARALLEL)), 4),
        )
    except (TypeError, ValueError):
        ollama_num_parallel = DEFAULT_CHECKIN_OLLAMA_NUM_PARALLEL

    try:
        ollama_max_loaded_models = max(
            1,
            min(int(sec.get("ollama_max_loaded_models", DEFAULT_CHECKIN_OLLAMA_MAX_LOADED_MODELS)), 4),
        )
    except (TypeError, ValueError):
        ollama_max_loaded_models = DEFAULT_CHECKIN_OLLAMA_MAX_LOADED_MODELS

    warmup_on_startup = _parse_bool_env(
        sec.get("warmup_on_startup"),
        default=DEFAULT_CHECKIN_WARMUP_ON_STARTUP,
    )
    ollama_autostart_on_startup = _parse_bool_env(
        sec.get("ollama_autostart_on_startup"),
        default=DEFAULT_CHECKIN_OLLAMA_AUTOSTART,
    )

    try:
        max_image_bytes = max(
            256 * 1024,
            min(int(sec.get("max_image_bytes", DEFAULT_CHECKIN_MAX_IMAGE_BYTES)), 20 * 1024 * 1024),
        )
    except (TypeError, ValueError):
        max_image_bytes = DEFAULT_CHECKIN_MAX_IMAGE_BYTES

    try:
        target_image_bytes = max(
            150 * 1024,
            min(int(sec.get("target_image_bytes", DEFAULT_CHECKIN_TARGET_IMAGE_BYTES)), 5 * 1024 * 1024),
        )
    except (TypeError, ValueError):
        target_image_bytes = DEFAULT_CHECKIN_TARGET_IMAGE_BYTES

    try:
        max_image_dimension = max(
            640,
            min(int(sec.get("max_image_dimension", DEFAULT_CHECKIN_MAX_IMAGE_DIMENSION)), 4096),
        )
    except (TypeError, ValueError):
        max_image_dimension = DEFAULT_CHECKIN_MAX_IMAGE_DIMENSION

    env_vlm_dim = (os.environ.get("PAOLOSOFT_CHECKIN_VLM_MAX_IMAGE_DIMENSION") or "").strip()
    raw_vlm_dim = env_vlm_dim if env_vlm_dim else sec.get("vlm_max_image_dimension", DEFAULT_CHECKIN_VLM_MAX_IMAGE_DIMENSION)
    try:
        vlm_max_image_dimension = max(
            _MIN_CHECKIN_VLM_IMAGE_DIM,
            min(int(raw_vlm_dim), _MAX_CHECKIN_VLM_IMAGE_DIM),
        )
    except (TypeError, ValueError):
        vlm_max_image_dimension = DEFAULT_CHECKIN_VLM_MAX_IMAGE_DIMENSION

    raw_media_dir = sec.get("media_dir")
    default_media_rel = os.path.join("data", "checkin_media")
    media_dir = resolve_project_subpath(str(raw_media_dir) if raw_media_dir else None, default_media_rel)

    allow_mobile_direct_pms_submit = bool(
        sec.get("allow_mobile_direct_pms_submit", DEFAULT_CHECKIN_ALLOW_MOBILE_DIRECT_PMS_SUBMIT)
    )
    ocr_auto_ai_escalation = _parse_bool_env(
        (os.environ.get("PAOLOSOFT_CHECKIN_AUTO_AI_ESCALATION") or "").strip() or sec.get("ocr_auto_ai_escalation"),
        default=True,
    )
    classic_ocr_precision_model = str(
        sec.get("classic_ocr_precision_model") or "server"
    ).strip().lower()
    if classic_ocr_precision_model not in ("server", "mobile"):
        classic_ocr_precision_model = "server"

    env_https_en = (os.environ.get("PAOLOSOFT_CHECKIN_HTTPS_ENABLED") or "").strip()
    pwa_https_enabled = _parse_bool_env(
        env_https_en if env_https_en else sec.get("pwa_https_enabled"),
        default=DEFAULT_CHECKIN_PWA_HTTPS_ENABLED,
    )

    env_https_port = (os.environ.get("PAOLOSOFT_CHECKIN_HTTPS_PORT") or "").strip()
    raw_https_port = env_https_port if env_https_port else sec.get("pwa_https_port", 0)
    try:
        pwa_https_port = int(raw_https_port or 0)
    except (TypeError, ValueError):
        pwa_https_port = 0
    if pwa_https_port <= 0 or pwa_https_port > 65535:
        pwa_https_port = get_server_port() + DEFAULT_CHECKIN_PWA_HTTPS_PORT_OFFSET

    raw_tls_dir = sec.get("tls_dir")
    default_tls_rel = os.path.join("data", "tls")
    tls_dir = resolve_project_subpath(str(raw_tls_dir) if raw_tls_dir else None, default_tls_rel)

    return {
        "ocr_enabled": ocr_enabled,
        "ollama_base_url": ollama_url,
        "vlm_model": vlm_model,
        "timeout_seconds": timeout_seconds,
        "num_ctx": num_ctx,
        "vlm_model_num_ctx": vlm_model_num_ctx,
        "keep_alive": keep_alive,
        "ollama_flash_attention": ollama_flash_attention,
        "ollama_kv_cache_type": ollama_kv_cache_type,
        "ollama_num_parallel": ollama_num_parallel,
        "ollama_max_loaded_models": ollama_max_loaded_models,
        "warmup_on_startup": warmup_on_startup,
        "ollama_autostart_on_startup": ollama_autostart_on_startup,
        "max_image_bytes": max_image_bytes,
        "target_image_bytes": target_image_bytes,
        "max_image_dimension": max_image_dimension,
        "vlm_max_image_dimension": vlm_max_image_dimension,
        "media_dir": media_dir,
        "allow_mobile_direct_pms_submit": allow_mobile_direct_pms_submit,
        "ocr_auto_ai_escalation": ocr_auto_ai_escalation,
        "classic_ocr_precision_model": classic_ocr_precision_model,
        "pwa_https_enabled": pwa_https_enabled,
        "pwa_https_port": pwa_https_port,
        "tls_dir": tls_dir,
    }


def resolve_checkin_https_port(server_port: Optional[int] = None) -> int:
    """Restituisce la porta TCP dedicata al listener HTTPS LAN per la PWA Smartphone (`resolve_checkin_https_port`).

    Se `checkin.pwa_https_port` non è configurato esplicitamente, calcola `server_port + 43`
    (es. `27500 -> 27543`, `27400 -> 27443`) per evitare collisioni tra produzione e staging.

    Args:
        server_port (Optional[int]): Porta HTTP del server unificato (se `None` usa `get_server_port()`).

    Returns:
        int: Numero porta TCP HTTPS valida (`1..65535`).
    """
    cfg = load_config()
    sec = cfg.get("checkin") if isinstance(cfg.get("checkin"), dict) else {}
    env_https_port = (os.environ.get("PAOLOSOFT_CHECKIN_HTTPS_PORT") or "").strip()
    raw_port = env_https_port if env_https_port else sec.get("pwa_https_port", 0)
    try:
        explicit = int(raw_port or 0)
    except (TypeError, ValueError):
        explicit = 0
    if 1 <= explicit <= 65535:
        return explicit
    base = int(server_port or get_server_port())
    return base + DEFAULT_CHECKIN_PWA_HTTPS_PORT_OFFSET


def save_checkin_config(
    *,
    ocr_enabled: Optional[bool] = None,
    ollama_base_url: Optional[str] = None,
    vlm_model: Optional[str] = None,
    timeout_seconds: Optional[float] = None,
    num_ctx: Optional[int] = None,
    vlm_model_num_ctx: Optional[dict[str, int]] = None,
    keep_alive: Optional[int | str] = None,
    ollama_flash_attention: Optional[bool] = None,
    ollama_kv_cache_type: Optional[str] = None,
    ollama_num_parallel: Optional[int] = None,
    ollama_max_loaded_models: Optional[int] = None,
    warmup_on_startup: Optional[bool] = None,
    ollama_autostart_on_startup: Optional[bool] = None,
    vlm_max_image_dimension: Optional[int] = None,
    media_dir: Optional[str] = None,
    allow_mobile_direct_pms_submit: Optional[bool] = None,
) -> dict[str, Any]:
    """Salva in modo atomico i parametri della sezione `checkin` in `config.json` (`save_checkin_config`).

    Args:
        ocr_enabled (Optional[bool]): Abilita o disabilita l'estrazione OCR/VLM automatica.
        ollama_base_url (Optional[str]): URL base HTTP del server Ollama locale o in VLAN.
        vlm_model (Optional[str]): Tag del modello VLM Ollama (es. `'qwen2.5vl:7b'`).
        timeout_seconds (Optional[float]): Timeout massimo in secondi per la chiamata VLM.
        num_ctx (Optional[int]): Context window (`num_ctx`) da associare al modello attivo (`1024..65536`).
        vlm_model_num_ctx (Optional[dict[str, int]]): Mappa opzionale `{modello: num_ctx}` da unire ai preset salvati.
        keep_alive (Optional[int | str]): Permanenza modello in VRAM (`-1` sempre caricato, `0` scarica subito, o durata es. `'30m'`).
        ollama_flash_attention (Optional[bool]): Abilita `OLLAMA_FLASH_ATTENTION=1` per accelerare il prefill e abilitare KV cache quantizzata.
        ollama_kv_cache_type (Optional[str]): Tipo quantizzazione KV cache Ollama (`'q8_0'`, `'f16'`, `'q4_0'`).
        ollama_num_parallel (Optional[int]): Numero slot paralleli Ollama (`1..4`, consigliato `1` per risparmiare VRAM su 8 GB).
        ollama_max_loaded_models (Optional[int]): Massimo modelli simultanei in VRAM (`1..4`, consigliato `1`).
        warmup_on_startup (Optional[bool]): Se `True`, pre-carica automaticamente il modello in VRAM all'avvio del Server.
        ollama_autostart_on_startup (Optional[bool]): Se `True`, avvia automaticamente `ollama serve` locale all'avvio del Server se spento.
        vlm_max_image_dimension (Optional[int]): Lato lungo massimo in pixel della copia inviata al VLM per ottimizzare il prefill (`512..2400`).
        media_dir (Optional[str]): Percorso relativo o assoluto della directory protetta per le foto.
        allow_mobile_direct_pms_submit (Optional[bool]): Abilita/disabilita l'invio diretto a TeamSystem dallo smartphone.

    Returns:
        dict[str, Any]: Configurazione check-in aggiornata e normalizzata.
    """
    def _mutate(cfg: dict[str, Any]) -> None:
        """Applica le modifiche alla sezione `checkin` del dizionario di configurazione (`_mutate`).

        Args:
            cfg (dict[str, Any]): Dizionario completo di configurazione caricato da `config.json`.
        """
        curr = cfg.get("checkin")
        sec = dict(curr) if isinstance(curr, dict) else {}
        if ocr_enabled is not None:
            sec["ocr_enabled"] = bool(ocr_enabled)
        if ollama_base_url is not None and str(ollama_base_url).strip():
            sec["ollama_base_url"] = str(ollama_base_url).strip().rstrip("/")
        if vlm_model is not None and str(vlm_model).strip():
            sec["vlm_model"] = str(vlm_model).strip()
        if timeout_seconds is not None:
            try:
                sec["timeout_seconds"] = max(5.0, min(float(timeout_seconds), 300.0))
            except (TypeError, ValueError):
                pass
        existing_model_ctx = sec.get("vlm_model_num_ctx")
        model_ctx_map: dict[str, int] = (
            {
                str(k).strip(): normalize_checkin_num_ctx(v)
                for k, v in existing_model_ctx.items()
                if str(k or "").strip()
            }
            if isinstance(existing_model_ctx, dict)
            else {}
        )
        if isinstance(vlm_model_num_ctx, dict):
            for mk, mv in vlm_model_num_ctx.items():
                clean_mk = str(mk or "").strip()
                if clean_mk:
                    model_ctx_map[clean_mk] = normalize_checkin_num_ctx(mv)
        if num_ctx is not None:
            clamped_ctx = normalize_checkin_num_ctx(num_ctx)
            sec["num_ctx"] = clamped_ctx
            active_model = str(sec.get("vlm_model") or DEFAULT_CHECKIN_VLM_MODEL).strip()
            if active_model:
                model_ctx_map[active_model] = clamped_ctx
        if model_ctx_map:
            sec["vlm_model_num_ctx"] = model_ctx_map
        if keep_alive is not None:
            sec["keep_alive"] = normalize_checkin_keep_alive(keep_alive)
        if ollama_flash_attention is not None:
            sec["ollama_flash_attention"] = bool(ollama_flash_attention)
        if ollama_kv_cache_type is not None:
            sec["ollama_kv_cache_type"] = normalize_ollama_kv_cache_type(ollama_kv_cache_type)
        if ollama_num_parallel is not None:
            try:
                sec["ollama_num_parallel"] = max(1, min(int(ollama_num_parallel), 4))
            except (TypeError, ValueError):
                pass
        if ollama_max_loaded_models is not None:
            try:
                sec["ollama_max_loaded_models"] = max(1, min(int(ollama_max_loaded_models), 4))
            except (TypeError, ValueError):
                pass
        if warmup_on_startup is not None:
            sec["warmup_on_startup"] = bool(warmup_on_startup)
        if ollama_autostart_on_startup is not None:
            sec["ollama_autostart_on_startup"] = bool(ollama_autostart_on_startup)
        if vlm_max_image_dimension is not None:
            try:
                sec["vlm_max_image_dimension"] = max(
                    _MIN_CHECKIN_VLM_IMAGE_DIM,
                    min(int(vlm_max_image_dimension), _MAX_CHECKIN_VLM_IMAGE_DIM),
                )
            except (TypeError, ValueError):
                pass
        if media_dir is not None and str(media_dir).strip():
            sec["media_dir"] = str(media_dir).strip()
        if allow_mobile_direct_pms_submit is not None:
            sec["allow_mobile_direct_pms_submit"] = bool(allow_mobile_direct_pms_submit)
        cfg["checkin"] = sec

    _update_config(_mutate)
    return get_checkin_config()
