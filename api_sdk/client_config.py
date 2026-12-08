"""Gestione configurazione locale Thin Client e cifratura segreti con Windows DPAPI."""
from __future__ import annotations

import base64
from contextvars import ContextVar, Token
import ctypes
from ctypes import wintypes
from dataclasses import asdict, dataclass, field
import importlib.util
import json
import logging
import os
import socket
import sys
from typing import Any, Optional
import urllib.parse

from core.exceptions import ConfigurationFormatError
from core.fs_atomic import atomic_write_json

logger = logging.getLogger(__name__)

_DEFAULT_SERVER_URL = "http://127.0.0.1:27400"
_FALLBACK_OBFUSCATION_PREFIX = "b64:"
_DPAPI_PREFIX = "dpapi:"
_LOCAL_HTTP_HOSTS = frozenset({"127.0.0.1", "localhost", "0.0.0.0", "::1"})
_PORTABLE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_REMOTE_CLIENT_SESSION_ID: Optional[str] = None
_SERVER_EXECUTION_CONTEXT: ContextVar[bool] = ContextVar("paolosoft_server_execution_context", default=False)


def enter_server_execution_context() -> Token[bool]:
    """Attiva il contesto di esecuzione lato Server per prevenire ricorsioni HTTP verso `api_sdk` (`enter_server_execution_context`).

    Returns:
        Token[bool]: Token `contextvars` da passare a `exit_server_execution_context` nel blocco `finally`.
    """
    return _SERVER_EXECUTION_CONTEXT.set(True)


def exit_server_execution_context(token: Token[bool]) -> None:
    """Ripristina il contesto di esecuzione precedente al termine di una richiesta Server (`exit_server_execution_context`).

    Args:
        token (Token[bool]): Token restituito da `enter_server_execution_context`.
    """
    _SERVER_EXECUTION_CONTEXT.reset(token)


def is_server_execution_context() -> bool:
    """Indica se il thread/task corrente sta eseguendo una richiesta dentro il Server backend (`is_server_execution_context`).

    Returns:
        bool: `True` se il flusso corrente è interno al Server FastAPI.
    """
    return bool(_SERVER_EXECUTION_CONTEXT.get())


def set_remote_client_session_id(session_id: Optional[str]) -> None:
    """Aggiorna l'identificativo di sessione HTTP attivo per il Client remoto.

    Args:
        session_id (Optional[str]): Identificativo sessione assegnato dal Server, oppure `None`.
    """
    global _REMOTE_CLIENT_SESSION_ID
    _REMOTE_CLIENT_SESSION_ID = str(session_id).strip() if session_id else None


def get_remote_client_session_id() -> Optional[str]:
    """Restituisce l'identificativo di sessione HTTP registrato sul Server.

    Returns:
        Optional[str]: Identificativo di sessione attivo oppure `None`.
    """
    return _REMOTE_CLIENT_SESSION_ID


def ensure_remote_session_identity() -> tuple[str, str, str]:
    """Restituisce la terna `(session_id, machine_name, user_name)` per lock e chiamate HTTP.

    Returns:
        tuple[str, str, str]: Identificativo sessione Client, nome macchina e nome utente.
    """
    machine = socket.gethostname()
    user_name = os.environ.get("USERNAME") or os.environ.get("USER") or "Client"
    sid = _REMOTE_CLIENT_SESSION_ID or f"client-{machine}-{user_name}-{os.getpid()}"
    return sid, machine, user_name


class _DataBlob(ctypes.Structure):
    """Struttura nativa Windows `DATA_BLOB` per chiamate DPAPI (`_DataBlob`).

    Attributes:
        cbData (wintypes.DWORD): Lunghezza del buffer in byte.
        pbData (ctypes.POINTER(ctypes.c_char)): Puntatore ai byte del payload.
    """

    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


@dataclass
class ServerProfile:
    """Profilo di connessione verso una workstation Server PaoloSoft (`ServerProfile`).

    Attributes:
        name (str): Nome descrittivo del profilo (es. `'Server Principale'`).
        server_url (str): URL completo del Server unificato (es. `'http://192.168.1.50:27400'`).
        api_token (str): Token API LAN condiviso (cifrato a riposo su disco con DPAPI).
        hotel_name (str): Nome struttura associata al profilo.
        verify_tls (bool): Se `True`, verifica i certificati HTTPS in caso di tunnel TLS/reverse proxy.
        auto_update (bool): Se `True`, controlla automaticamente aggiornamenti GitHub allo splash screen.
        github_repo_url (str): URL repository remoto Git opzionale per controllo aggiornamenti.
    """

    name: str = "Server Locale"
    server_url: str = _DEFAULT_SERVER_URL
    api_token: str = ""
    hotel_name: str = ""
    verify_tls: bool = True
    auto_update: bool = True
    github_repo_url: str = ""


@dataclass
class ClientConfig:
    """Configurazione locale esclusiva della postazione Client (`ClientConfig`).

    Attributes:
        active_profile (str): Nome del profilo Server attualmente selezionato.
        profiles (list[ServerProfile]): Elenco dei profili Server configurati sul Client.
        ui_language (str): Codice lingua interfaccia grafica del Client (es. `'it'`).
        window_geometry (dict[str, Any]): Geometria e stato finestra salvati localmente per operatore.
        local_prefs (dict[str, Any]): Preferenze locali della postazione (es. stampante predefinita, download dir).
    """

    active_profile: str = "Server Locale"
    profiles: list[ServerProfile] = field(default_factory=lambda: [ServerProfile()])
    ui_language: str = "it"
    window_geometry: dict[str, Any] = field(default_factory=dict)
    local_prefs: dict[str, Any] = field(default_factory=dict)


def _is_portable_client_folder() -> bool:
    """Verifica se l'installazione corrente appartiene a una cartella portabile `PaoloSoft_client` (`_is_portable_client_folder`).

    Returns:
        bool: `True` quando non esiste `core/db` locale, evitando conflitti col `config.json` del Server.
    """
    return not os.path.isdir(os.path.join(_PORTABLE_ROOT, "core", "db"))


def get_client_config_dir() -> str:
    """Restituisce la directory dedicata alla configurazione locale Thin Client (`get_client_config_dir`).

    Returns:
        str: Directory della configurazione Client portabile, `%APPDATA%\\PaoloSoft\\Client` oppure `PAOLOSOFT_CLIENT_CONFIG_PATH`.
    """
    env_file = (os.environ.get("PAOLOSOFT_CLIENT_CONFIG_PATH") or "").strip()
    if env_file:
        return os.path.dirname(os.path.abspath(env_file))
    if _is_portable_client_folder():
        return _PORTABLE_ROOT
    appdata = (os.environ.get("APPDATA") or "").strip()
    if appdata:
        return os.path.join(appdata, "PaoloSoft", "Client")
    return os.path.join(os.path.expanduser("~"), ".paolosoft_client")


def get_client_config_path() -> str:
    """Restituisce il percorso del file di configurazione Client (`config.json` o `client_config.json`) (`get_client_config_path`).

    Returns:
        str: Percorso assoluto su filesystem del file configurazione Client.
    """
    env_file = (os.environ.get("PAOLOSOFT_CLIENT_CONFIG_PATH") or "").strip()
    if env_file:
        return os.path.abspath(env_file)
    if _is_portable_client_folder():
        return os.path.join(_PORTABLE_ROOT, "config.json")
    return os.path.join(get_client_config_dir(), "client_config.json")


def dpapi_protect_secret(plaintext: str) -> str:
    """Cifra un segreto testuale usando Windows DPAPI `CryptProtectData` per l'utente corrente (`dpapi_protect_secret`).

    Args:
        plaintext (str): Segreto in chiaro da proteggere su disco.

    Returns:
        str: Stringa prefissata (`dpapi:...`) codificata in base64 sicura su JSON.
    """
    raw = (plaintext or "").strip()
    if not raw:
        return ""
    raw_bytes = raw.encode("utf-8")
    if sys.platform == "win32":
        try:
            crypt32 = ctypes.windll.crypt32
            kernel32 = ctypes.windll.kernel32
            buf = ctypes.create_string_buffer(raw_bytes, len(raw_bytes))
            in_blob = _DataBlob(len(raw_bytes), buf)
            out_blob = _DataBlob()
            if crypt32.CryptProtectData(
                ctypes.byref(in_blob),
                "PaoloSoftClientToken",
                None,
                None,
                None,
                0,
                ctypes.byref(out_blob),
            ):
                try:
                    encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                    return _DPAPI_PREFIX + base64.b64encode(encrypted).decode("ascii")
                finally:
                    kernel32.LocalFree(out_blob.pbData)
        except Exception as exc:
            logger.warning("Cifratura DPAPI non riuscita (%s); fallback offuscamento Base64 per il token LAN.", exc)
    else:
        logger.warning("DPAPI non disponibile sulla piattaforma corrente; token LAN salvato con fallback Base64.")
    return _FALLBACK_OBFUSCATION_PREFIX + base64.b64encode(raw_bytes).decode("ascii")


def dpapi_unprotect_secret(protected: str) -> str:
    """Decifra un segreto salvato con `dpapi_protect_secret` restituendo il valore in chiaro (`dpapi_unprotect_secret`).

    Args:
        protected (str): Stringa prefissata `dpapi:...` oppure fallback base64/testo.

    Returns:
        str: Segreto decifrato in memoria oppure stringa vuota in caso di payload corrotto.
    """
    val = (protected or "").strip()
    if not val:
        return ""
    if val.startswith(_DPAPI_PREFIX):
        b64_part = val[len(_DPAPI_PREFIX) :]
        try:
            blob_bytes = base64.b64decode(b64_part.encode("ascii"))
        except Exception:
            return ""
        if sys.platform == "win32":
            try:
                crypt32 = ctypes.windll.crypt32
                kernel32 = ctypes.windll.kernel32
                buf = ctypes.create_string_buffer(blob_bytes, len(blob_bytes))
                in_blob = _DataBlob(len(blob_bytes), buf)
                out_blob = _DataBlob()
                if crypt32.CryptUnprotectData(
                    ctypes.byref(in_blob),
                    None,
                    None,
                    None,
                    None,
                    0,
                    ctypes.byref(out_blob),
                ):
                    try:
                        plain_bytes = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                        return plain_bytes.decode("utf-8")
                    finally:
                        kernel32.LocalFree(out_blob.pbData)
            except Exception:
                return ""
        return ""
    if val.startswith(_FALLBACK_OBFUSCATION_PREFIX):
        try:
            return base64.b64decode(val[len(_FALLBACK_OBFUSCATION_PREFIX) :].encode("ascii")).decode("utf-8")
        except Exception:
            return ""
    return val


def load_client_config() -> ClientConfig:
    """Carica da disco il file `client_config.json` decifrando i token API dei profili (`load_client_config`).

    Returns:
        ClientConfig: Configurazione tipizzata del Thin Client con profilo di default se assente.

    Raises:
        ConfigurationFormatError: Se il file JSON locale esiste ma contiene dati strutturalmente corrotti.
    """
    path = get_client_config_path()
    if not os.path.isfile(path):
        return ClientConfig()
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            raw = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigurationFormatError(f"Configurazione client non valida in {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigurationFormatError(f"Oggetto JSON atteso in {path}")

    profiles: list[ServerProfile] = []
    for item in raw.get("profiles") or []:
        if not isinstance(item, dict):
            continue
        token = dpapi_unprotect_secret(str(item.get("api_token_dpapi") or item.get("api_token") or ""))
        profiles.append(
            ServerProfile(
                name=str(item.get("name") or "Server").strip() or "Server",
                server_url=str(item.get("server_url") or _DEFAULT_SERVER_URL).strip().rstrip("/") or _DEFAULT_SERVER_URL,
                api_token=token,
                hotel_name=str(item.get("hotel_name") or "").strip(),
                verify_tls=bool(item.get("verify_tls", True)),
                auto_update=bool(item.get("auto_update", True)),
                github_repo_url=str(item.get("github_repo_url") or "").strip(),
            )
        )
    if not profiles and str(raw.get("server_url") or "").strip():
        flat_token = dpapi_unprotect_secret(str(raw.get("api_token_dpapi") or raw.get("api_token") or ""))
        flat_name = str(raw.get("profile_name") or raw.get("active_profile") or "Server Principale").strip() or "Server Principale"
        profiles.append(
            ServerProfile(
                name=flat_name,
                server_url=str(raw.get("server_url") or _DEFAULT_SERVER_URL).strip().rstrip("/") or _DEFAULT_SERVER_URL,
                api_token=flat_token,
                hotel_name=str(raw.get("hotel_name") or "").strip(),
                verify_tls=bool(raw.get("verify_tls", True)),
                auto_update=bool(raw.get("auto_update", True)),
                github_repo_url=str(raw.get("github_repo_url") or "").strip(),
            )
        )
    if not profiles:
        profiles = [ServerProfile()]
    active = str(raw.get("active_profile") or raw.get("profile_name") or profiles[0].name).strip() or profiles[0].name
    if not any(p.name == active for p in profiles):
        active = profiles[0].name
    return ClientConfig(
        active_profile=active,
        profiles=profiles,
        ui_language=str(raw.get("ui_language") or "it").strip().lower() or "it",
        window_geometry=dict(raw.get("window_geometry") or {}),
        local_prefs=dict(raw.get("local_prefs") or {}),
    )


def save_client_config(cfg: ClientConfig) -> str:
    """Salva su disco in modo atomico la configurazione Client cifrando tutti i token con DPAPI (`save_client_config`).

    Args:
        cfg (ClientConfig): Oggetto configurazione Client da persistere.

    Returns:
        str: Percorso su filesystem del file JSON salvato.
    """
    path = get_client_config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    existing_raw: dict[str, Any] = {}
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as fh:
                loaded_raw = json.load(fh)
            if isinstance(loaded_raw, dict):
                existing_raw = loaded_raw
        except Exception:
            existing_raw = {}

    serialized_profiles: list[dict[str, Any]] = []
    for prof in cfg.profiles:
        d = asdict(prof)
        plain_tok = d.pop("api_token", "")
        if plain_tok:
            d["api_token_dpapi"] = dpapi_protect_secret(plain_tok)
        else:
            prev_dpapi = str(existing_raw.get("api_token_dpapi") or "").strip()
            d["api_token_dpapi"] = prev_dpapi if prev_dpapi.startswith(_DPAPI_PREFIX) else ""
        d["server_url"] = (prof.server_url or _DEFAULT_SERVER_URL).strip().rstrip("/")
        serialized_profiles.append(d)

    is_portable_flat_cfg = os.path.basename(path).lower() == "config.json" and len(serialized_profiles) <= 1
    if is_portable_flat_cfg and serialized_profiles:
        active_prof = serialized_profiles[0]
        preserved = {
            k: v
            for k, v in existing_raw.items()
            if k
            not in {
                "server_url",
                "api_token",
                "api_token_dpapi",
                "profile_name",
                "active_profile",
                "profiles",
                "hotel_name",
                "auto_update",
                "ui_language",
                "verify_tls",
                "github_repo_url",
                "window_geometry",
                "local_prefs",
            }
        }
        payload: dict[str, Any] = {
            **preserved,
            "server_url": active_prof["server_url"],
            "api_token_dpapi": active_prof.get("api_token_dpapi", ""),
            "profile_name": active_prof.get("name", "Server Principale"),
            "hotel_name": active_prof.get("hotel_name", ""),
            "auto_update": bool(active_prof.get("auto_update", True)),
            "ui_language": cfg.ui_language,
            "verify_tls": bool(active_prof.get("verify_tls", True)),
        }
        if active_prof.get("github_repo_url"):
            payload["github_repo_url"] = active_prof["github_repo_url"]
        if cfg.window_geometry:
            payload["window_geometry"] = cfg.window_geometry
        if cfg.local_prefs:
            payload["local_prefs"] = cfg.local_prefs
    else:
        payload = {
            "active_profile": cfg.active_profile,
            "profiles": serialized_profiles,
            "ui_language": cfg.ui_language,
            "window_geometry": cfg.window_geometry,
            "local_prefs": cfg.local_prefs,
        }
    atomic_write_json(path, payload, indent=2, ensure_ascii=False)
    return path


def get_active_server_profile() -> ServerProfile:
    """Restituisce il profilo Server attualmente selezionato sul Client (`get_active_server_profile`).

    Returns:
        ServerProfile: Profilo attivo con `server_url` e `api_token` decifrato pronto all'uso.
    """
    cfg = load_client_config()
    for prof in cfg.profiles:
        if prof.name == cfg.active_profile:
            return prof
    return cfg.profiles[0]


def save_server_profile(profile: ServerProfile, *, activate: bool = True) -> ClientConfig:
    """Inserisce o aggiorna un profilo Server nella configurazione locale del Client (`save_server_profile`).

    Args:
        profile (ServerProfile): Profilo da salvare o aggiornare in base a `name`.
        activate (bool): Se `True`, imposta questo profilo come attivo per la connessione.

    Returns:
        ClientConfig: Configurazione Client aggiornata dopo il salvataggio.
    """
    cfg = load_client_config()
    clean_name = (profile.name or "Server").strip() or "Server"
    normalized = ServerProfile(
        name=clean_name,
        server_url=(profile.server_url or _DEFAULT_SERVER_URL).strip().rstrip("/"),
        api_token=(profile.api_token or "").strip(),
        hotel_name=(profile.hotel_name or "").strip(),
        verify_tls=bool(profile.verify_tls),
        auto_update=bool(profile.auto_update),
        github_repo_url=(profile.github_repo_url or "").strip(),
    )
    replaced = False
    for idx, existing in enumerate(cfg.profiles):
        if existing.name == clean_name:
            cfg.profiles[idx] = normalized
            replaced = True
            break
    if not replaced:
        cfg.profiles.append(normalized)
    if activate:
        cfg.active_profile = clean_name
    save_client_config(cfg)
    return cfg


def _is_local_http_url(url: str) -> bool:
    """Verifica se un URL punta al loopback locale senza configurazione LAN remota (`_is_local_http_url`).

    Args:
        url (str): URL base del Server.

    Returns:
        bool: `True` se l'host appartiene a localhost/loopback.
    """
    clean = str(url or "").strip()
    if not clean:
        return True
    if "://" not in clean:
        clean = "http://" + clean
    host = (urllib.parse.urlsplit(clean).hostname or "").strip().lower()
    return (not host) or (host in _LOCAL_HTTP_HOSTS)


def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza se un modulo (anche annidato) è installato senza sollevare `ModuleNotFoundError` (`_has_module_spec`).

    Args:
        module_name (str): Nome completo del modulo Python da verificare.

    Returns:
        bool: `True` se il pacchetto e i genitori esistono e hanno spec valida.
    """
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


def is_http_thin_client() -> bool:
    """Determina se l'applicazione opera esclusivamente in modalità Thin Client HTTP (`is_http_thin_client`).

    Returns:
        bool: `True` se manca `core.db`/`sqlalchemy`, se forzato via env o se il profilo punta a un Server remoto.
    """
    if _SERVER_EXECUTION_CONTEXT.get():
        return False
    if os.environ.get("PAOLOSOFT_FORCE_HTTP_CLIENT") == "1":
        return True
    if os.environ.get("PAOLOSOFT_STANDALONE_LOCAL") == "1":
        return False
    if not (_has_module_spec("sqlalchemy") and _has_module_spec("core.db.engine")):
        return True
    profile = get_active_server_profile()
    return not _is_local_http_url(profile.server_url)


def import_psconnect_json(raw_json: str, *, profile_name: Optional[str] = None) -> ServerProfile:
    """Importa e salva un file o codice di pairing `.psconnect` generato dal Server (`import_psconnect_json`).

    Args:
        raw_json (str): Contenuto JSON del pairing bundle (`paolosoft-pairing-v1`).
        profile_name (Optional[str]): Nome personalizzato opzionale per il profilo importato.

    Returns:
        ServerProfile: Nuovo profilo Server salvato e attivato sul Client.

    Raises:
        ConfigurationFormatError: Se il bundle JSON è malformato o privo di `server_url`.
    """
    try:
        data = json.loads((raw_json or "").lstrip("\ufeff"))
    except json.JSONDecodeError as exc:
        raise ConfigurationFormatError(f"Bundle pairing .psconnect non valido: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationFormatError("Il pairing bundle deve essere un oggetto JSON.")
    schema = str(data.get("schema") or "").strip()
    if schema and schema != "paolosoft-pairing-v1":
        raise ConfigurationFormatError(f"Schema pairing non supportato: '{schema}'.")
    server_url = str(data.get("server_url") or "").strip().rstrip("/")
    if not server_url:
        raise ConfigurationFormatError("Campo 'server_url' mancante nel bundle .psconnect.")
    hotel = str(data.get("hotel_name") or "").strip()
    name = (profile_name or "").strip() or (f"Server {hotel}" if hotel else "Server LAN")
    prof = ServerProfile(
        name=name,
        server_url=server_url,
        api_token=str(data.get("api_token") or "").strip(),
        hotel_name=hotel,
    )
    save_server_profile(prof, activate=True)
    return prof
