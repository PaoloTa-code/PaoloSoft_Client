"""Modulo `microservices/clients/__init__.py` dedicato a inizializzazione (dell'architettura Microservizi FastAPI)."""
from microservices.clients.base import (
    BaseServiceClient,
    clear_client_overrides,
    enable_in_memory_asgi_transports,
    is_in_memory_asgi_transports_enabled,
    register_lazy_asgi_transport_factory,
    set_service_transport_override,
)
from microservices.clients.core_client import CoreApiClient
from microservices.clients.document_client import DocumentServiceClient
from microservices.clients.email_client import EmailServiceClient
from microservices.clients.factory import (
    ServiceClientRegistry,
    get_core_client,
    get_document_client,
    get_email_client,
    get_messaging_client,
    get_payments_client,
    get_pms_client,
)
from microservices.clients.messaging_client import MessagingServiceClient
from microservices.clients.payments_client import PaymentsServiceClient
from microservices.clients.pms_client import HttpPmsClientAdapter, PmsServiceClient

__all__ = [
    "BaseServiceClient",
    "CoreApiClient",
    "DocumentServiceClient",
    "EmailServiceClient",
    "HttpPmsClientAdapter",
    "MessagingServiceClient",
    "PaymentsServiceClient",
    "PmsServiceClient",
    "ServiceClientRegistry",
    "clear_client_overrides",
    "enable_in_memory_asgi_transports",
    "get_core_client",
    "get_document_client",
    "get_email_client",
    "get_messaging_client",
    "get_payments_client",
    "get_pms_client",
    "is_in_memory_asgi_transports_enabled",
    "register_lazy_asgi_transport_factory",
    "set_service_transport_override",
]
