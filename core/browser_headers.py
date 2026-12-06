"""Modulo `core/browser_headers.py` per la validazione, normalizzazione e gestione degli header HTTP personalizzati di Playwright e Layer 1 per TeamSystem e Teya (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

from collections.abc import Iterable, Mapping
import hashlib
import json
import re
from typing import Any, Optional

from core.exceptions import ConfigurationFormatError

DEFAULT_PLAYWRIGHT_USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/128.0.0.0 Safari/537.36"
)

SUPPORTED_HEADER_PROVIDERS: frozenset[str] = frozenset({"teamsystem", "teya"})

# Header vietati perché hop-by-hop HTTP o gestiti automaticamente dal motore di sessione/autenticazione
FORBIDDEN_CUSTOM_HEADER_NAMES: frozenset[str] = frozenset(
    {
        "host",
        "content-length",
        "transfer-encoding",
        "connection",
        "upgrade",
        "te",
        "trailer",
        "proxy-authorization",
        "cookie",
        "authorization",
    }
)

# Header di navigazione documento o gestiti per singola richiesta dal browser/client HTTP:
# se incollati da Chrome DevTools non devono MAI sovrascrivere `Accept: application/json`
# sulle chiamate API Layer 1 né gli header XHR interni di Playwright/WebView.
_PER_REQUEST_NAVIGATION_HEADERS: frozenset[str] = frozenset(
    {
        "accept",
        "accept-encoding",
        "origin",
        "referer",
        "sec-fetch-dest",
        "sec-fetch-mode",
        "sec-fetch-site",
        "sec-fetch-user",
        "upgrade-insecure-requests",
    }
)

# Header protetti nelle chiamate Layer 1 dirette (non possono essere sovrascritti da header personalizzati)
DEFAULT_PROTECTED_LAYER1_HEADERS: frozenset[str] = frozenset(
    {
        "authorization",
        "cookie",
        "content-type",
        "content-length",
        "host",
        "hic-tenant",
        "hic-property",
        "idempotency-key",
    }
    | _PER_REQUEST_NAVIGATION_HEADERS
)

_HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9!#$%&'*+\-.^_`|~]+$")
_CONTROL_CHARS_RE = re.compile(r"[\r\n\x00]")

COMMON_HEADER_PRESETS: tuple[tuple[str, str, str], ...] = (
    (
        "User-Agent (Chrome Windows)",
        "User-Agent",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
    ),
    (
        "Accept-Language (Italiano)",
        "Accept-Language",
        "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
    ),
    (
        "Sec-CH-UA (Chrome 134)",
        "Sec-CH-UA",
        '"Chromium";v="134", "Not:A-Brand";v="24", "Google Chrome";v="134"',
    ),
    (
        "Sec-CH-UA-Platform (Windows)",
        "Sec-CH-UA-Platform",
        '"Windows"',
    ),
    (
        "Sec-CH-UA-Mobile (Desktop)",
        "Sec-CH-UA-Mobile",
        "?0",
    ),
)


def normalize_header_provider(provider: str) -> str:
    """Normalizza e valida il nome del provider target per gli header browser (`normalize_header_provider`).

    Args:
        provider (str): Identificativo provider (`'teamsystem'` oppure `'teya'`).

    Returns:
        str: Identificativo provider normalizzato in minuscolo.

    Raises:
        ConfigurationFormatError: Se il provider non è supportato.
    """
    clean = str(provider or "").strip().lower()
    if clean in ("pms", "teamsystem_pms", "ts"):
        clean = "teamsystem"
    elif clean in ("payments", "teya_business"):
        clean = "teya"
    if clean not in SUPPORTED_HEADER_PROVIDERS:
        raise ConfigurationFormatError(
            f"Provider header browser non supportato: '{provider}'. Valori ammessi: teamsystem, teya."
        )
    return clean


def parse_headers_text(raw_text: str) -> dict[str, str]:
    """Analizza un testo multi-riga `Nome-Header: Valore` in un dizionario validato (`parse_headers_text`).

    Ignora righe vuote e commenti che iniziano con `#`.

    Args:
        raw_text (str): Testo con coppie `Nome: Valore` separate da ritorno a capo.

    Returns:
        dict[str, str]: Mappa normalizzata e validata degli header HTTP.

    Raises:
        ConfigurationFormatError: Se una riga è malformata o contiene header vietati.
    """
    pairs: list[tuple[str, str]] = []
    for idx, raw_line in enumerate(str(raw_text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ConfigurationFormatError(
                f"Riga {idx} degli header non valida (manca ':'): '{line}'."
            )
        name, value = line.split(":", 1)
        pairs.append((name.strip(), value.strip()))
    return normalize_and_validate_headers(pairs)


def format_headers_text(headers: Optional[Mapping[str, str]]) -> str:
    """Serializza una mappa di header HTTP nel formato testuale multi-riga `Nome: Valore` (`format_headers_text`).

    Args:
        headers (Optional[Mapping[str, str]]): Dizionario degli header personalizzati.

    Returns:
        str: Rappresentazione testuale leggibile pronta per l'editor UI o log.
    """
    if not headers:
        return ""
    lines = [f"{str(k).strip()}: {str(v).strip()}" for k, v in headers.items() if str(k).strip()]
    return "\n".join(lines)


def normalize_and_validate_headers(raw_headers: Any) -> dict[str, str]:
    """Valida e normalizza gli header HTTP personalizzati proteggendo sicurezza e gestione sessioni (`normalize_and_validate_headers`).

    Supporta:
    - `None` -> `{}`
    - `dict` / `Mapping` `{nome: valore}`
    - `str` multi-riga (`Nome: Valore`) o stringa JSON
    - sequenza di coppie `(nome, valore)`

    Blocca caratteri di controllo CRLF/NUL (protezione header injection) e header gestiti
    dal protocollo/sessione (`Host`, `Content-Length`, `Cookie`, `Authorization`, ecc.).

    Args:
        raw_headers (Any): Input grezzo degli header HTTP personalizzati.

    Returns:
        dict[str, str]: Dizionario pulito e deduplicato (case-insensitive) degli header validi.

    Raises:
        ConfigurationFormatError: Se nomi, valori o struttura degli header violano le regole HTTP o di sessione.
    """
    if raw_headers is None:
        return {}

    if isinstance(raw_headers, str):
        cleaned_str = raw_headers.strip()
        if not cleaned_str:
            return {}
        if cleaned_str.startswith("{"):
            try:
                parsed = json.loads(cleaned_str)
            except Exception as exc:
                raise ConfigurationFormatError(f"JSON header HTTP non valido: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ConfigurationFormatError("Il JSON degli header HTTP deve essere un oggetto chiave-valore.")
            raw_items: Iterable[tuple[Any, Any]] = parsed.items()
        else:
            return parse_headers_text(cleaned_str)
    elif isinstance(raw_headers, Mapping):
        raw_items = raw_headers.items()
    elif isinstance(raw_headers, (list, tuple)):
        items_list: list[tuple[Any, Any]] = []
        for entry in raw_headers:
            if isinstance(entry, (list, tuple)) and len(entry) == 2:
                items_list.append((entry[0], entry[1]))
            elif isinstance(entry, Mapping) and "name" in entry:
                items_list.append((entry.get("name"), entry.get("value", "")))
            else:
                raise ConfigurationFormatError(
                    "Ogni voce della lista header deve essere una coppia (nome, valore) o un dizionario {'name', 'value'}."
                )
        raw_items = items_list
    else:
        raise ConfigurationFormatError(
            f"Formato header HTTP non supportato ({type(raw_headers).__name__}): atteso dizionario o testo 'Nome: Valore'."
        )

    normalized: dict[str, str] = {}
    key_by_lower: dict[str, str] = {}

    for raw_name, raw_value in raw_items:
        name = str(raw_name if raw_name is not None else "").strip()
        value = str(raw_value if raw_value is not None else "").strip()
        if not name and not value:
            continue
        if not name:
            raise ConfigurationFormatError("Trovato un header HTTP con nome vuoto.")
        if _CONTROL_CHARS_RE.search(name) or _CONTROL_CHARS_RE.search(value):
            raise ConfigurationFormatError(
                f"Header HTTP '{name}' contiene caratteri di controllo CR/LF/NUL non consentiti."
            )
        if not _HEADER_NAME_RE.match(name):
            raise ConfigurationFormatError(
                f"Nome header HTTP non valido secondo RFC 7230: '{name}'."
            )
        low = name.lower()
        if low in FORBIDDEN_CUSTOM_HEADER_NAMES:
            if low in ("cookie", "authorization"):
                raise ConfigurationFormatError(
                    f"L'header '{name}' è gestito automaticamente dal sistema di sessione/token e non può essere impostato manualmente."
                )
            raise ConfigurationFormatError(
                f"L'header HTTP di protocollo '{name}' non può essere sovrascritto manualmente."
            )
        if not value:
            raise ConfigurationFormatError(f"Il valore dell'header HTTP '{name}' non può essere vuoto.")

        prev_key = key_by_lower.get(low)
        if prev_key is not None and prev_key in normalized:
            del normalized[prev_key]
        key_by_lower[low] = name
        normalized[name] = value

    return normalized


def split_playwright_headers(
    headers: Optional[Mapping[str, str]],
    *,
    fallback_user_agent: Optional[str] = None,
) -> tuple[str, dict[str, str], Optional[str]]:
    """Separa `User-Agent`, `extra_http_headers` e `Accept-Language` per `browser.new_context(...)` (`split_playwright_headers`).

    In Playwright `User-Agent` va configurato nel parametro dedicato `user_agent` del contesto
    (non duplicato in `extra_http_headers`) affinché `navigator.userAgent` e le richieste HTTP siano allineati.

    Args:
        headers (Optional[Mapping[str, str]]): Eventuali header HTTP personalizzati configurati per il provider.
        fallback_user_agent (Optional[str]): User-Agent di ripiego se non personalizzato.

    Returns:
        tuple[str, dict[str, str], Optional[str]]: Tripla `(effective_user_agent, extra_http_headers, accept_language)`.
    """
    effective_ua = (fallback_user_agent or "").strip() or DEFAULT_PLAYWRIGHT_USER_AGENT
    extra: dict[str, str] = {}
    accept_lang: Optional[str] = None

    if headers:
        for raw_k, raw_v in headers.items():
            k = str(raw_k or "").strip()
            v = str(raw_v or "").strip()
            if not k or not v:
                continue
            low = k.lower()
            if low in FORBIDDEN_CUSTOM_HEADER_NAMES or low in _PER_REQUEST_NAVIGATION_HEADERS or low == "content-type":
                continue
            if low == "user-agent":
                effective_ua = v
            else:
                extra[k] = v
                if low == "accept-language":
                    accept_lang = v

    return effective_ua, extra, accept_lang


def extract_accept_languages(accept_language: Optional[str]) -> list[str]:
    """Estrae l'elenco ordinato di codici lingua per `navigator.languages` da un header `Accept-Language` (`extract_accept_languages`).

    Args:
        accept_language (Optional[str]): Valore header `Accept-Language` (es. `'en-US,en;q=0.9,it;q=0.8'`).

    Returns:
        list[str]: Elenco di lingue ordinate, oppure default italiano `['it-IT', 'it', 'en-US', 'en']`.
    """
    default_langs = ["it-IT", "it", "en-US", "en"]
    raw = str(accept_language or "").strip()
    if not raw:
        return default_langs
    parsed: list[str] = []
    for part in raw.split(","):
        token = part.split(";", 1)[0].strip()
        if token and token != "*" and token not in parsed:
            parsed.append(token)
    return parsed or default_langs


def merge_http_request_headers(
    base_headers: Mapping[str, str],
    custom_headers: Optional[Mapping[str, str]],
    *,
    protected_keys: Iterable[str] = DEFAULT_PROTECTED_LAYER1_HEADERS,
) -> dict[str, str]:
    """Fonde gli header personalizzati in una richiesta HTTP Layer 1 proteggendo gli header di sessione e protocollo (`merge_http_request_headers`).

    Sostituisce in modo case-insensitive gli header personalizzabili (es. `User-Agent`, `Accept-Language`,
    `Sec-CH-UA`, `Origin`, `Referer`, header `X-*`), mantenendo intatti gli header critici come
    `Authorization`, `Cookie`, `hic-tenant`, `hic-property`, `Content-Type` e `Idempotency-Key`.

    Args:
        base_headers (Mapping[str, str]): Header di base costruiti dal client Layer 1.
        custom_headers (Optional[Mapping[str, str]]): Header personalizzati configurati dall'utente.
        protected_keys (Iterable[str]): Chiavi (case-insensitive) che non possono mai essere sovrascritte.

    Returns:
        dict[str, str]: Dizionario finale degli header HTTP pronto per `urllib` / `httpx`.
    """
    merged: dict[str, str] = {str(k): str(v) for k, v in base_headers.items()}
    if not custom_headers:
        return merged

    protected = {str(k).strip().lower() for k in protected_keys} | FORBIDDEN_CUSTOM_HEADER_NAMES
    existing_by_lower = {k.lower(): k for k in merged}

    for raw_k, raw_v in custom_headers.items():
        k = str(raw_k or "").strip()
        v = str(raw_v or "").strip()
        if not k or not v:
            continue
        low = k.lower()
        if low in protected:
            continue
        prev = existing_by_lower.get(low)
        if prev is not None and prev in merged:
            del merged[prev]
        merged[k] = v
        existing_by_lower[low] = k

    return merged


def compute_headers_fingerprint(headers: Optional[Mapping[str, str]]) -> str:
    """Calcola un'impronta SHA-256 stabile (16 caratteri hex) per rilevare modifiche agli header rispetto alla sessione in cache (`compute_headers_fingerprint`).

    Args:
        headers (Optional[Mapping[str, str]]): Mappa degli header HTTP personalizzati attivi.

    Returns:
        str: Impronta esadecimale di 16 caratteri, oppure stringa vuota `''` se non ci sono header personalizzati.
    """
    if not headers:
        return ""
    canonical = sorted(
        (str(k).strip().lower(), str(v).strip())
        for k, v in headers.items()
        if str(k).strip() and str(v).strip()
    )
    if not canonical:
        return ""
    raw = json.dumps(canonical, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


__all__ = [
    "COMMON_HEADER_PRESETS",
    "DEFAULT_PLAYWRIGHT_USER_AGENT",
    "DEFAULT_PROTECTED_LAYER1_HEADERS",
    "FORBIDDEN_CUSTOM_HEADER_NAMES",
    "SUPPORTED_HEADER_PROVIDERS",
    "compute_headers_fingerprint",
    "extract_accept_languages",
    "format_headers_text",
    "merge_http_request_headers",
    "normalize_and_validate_headers",
    "normalize_header_provider",
    "parse_headers_text",
    "split_playwright_headers",
]
