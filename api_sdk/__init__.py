"""Pacchetto SDK Client HTTP isolato da database e automazioni locali del Server (`api_sdk`)."""
from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import (
    ClientConfig,
    ServerProfile,
    dpapi_protect_secret,
    dpapi_unprotect_secret,
    get_active_server_profile,
    get_client_config_dir,
    get_client_config_path,
    import_psconnect_json,
    is_http_thin_client,
    load_client_config,
    save_client_config,
    save_server_profile,
)

__all__ = [
    "ClientConfig",
    "PaoloSoftApiClient",
    "ServerProfile",
    "dpapi_protect_secret",
    "dpapi_unprotect_secret",
    "get_active_server_profile",
    "get_client_config_dir",
    "get_client_config_path",
    "import_psconnect_json",
    "is_http_thin_client",
    "load_client_config",
    "save_client_config",
    "save_server_profile",
]
