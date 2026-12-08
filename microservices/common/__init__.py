"""Modulo `microservices/common/__init__.py` dedicato a inizializzazione (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import importlib
from typing import Any

_EXPORTS: dict[str, tuple[str, str]] = {
    "ServiceApiError": ("microservices.common.http_client", "ServiceApiError"),
    "ServiceClientError": ("microservices.common.http_client", "ServiceClientError"),
    "ServiceHttpClient": ("microservices.common.http_client", "ServiceHttpClient"),
    "ServiceUnavailableError": ("microservices.common.http_client", "ServiceUnavailableError"),
    "close_all_active_http_clients": ("microservices.common.http_client", "close_all_active_http_clients"),
}


def __getattr__(name: str) -> Any:
    """Risolve dinamicamente in modalità lazy i simboli esportati da `microservices.common` (`__getattr__`).

    Args:
        name (str): Nome dell'attributo o simbolo richiesto al modulo.

    Returns:
        Any: Simbolo importato su richiesta senza caricare FastAPI quando non necessario.

    Raises:
        AttributeError: Se il simbolo richiesto non appartiene all'API pubblica di `microservices.common`.
    """
    spec = _EXPORTS.get(name)
    if spec is None:
        raise AttributeError(f"module 'microservices.common' has no attribute {name!r}")
    mod = importlib.import_module(spec[0])
    return getattr(mod, spec[1])


__all__ = list(_EXPORTS.keys())
