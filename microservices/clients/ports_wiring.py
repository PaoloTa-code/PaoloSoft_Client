"""Modulo `microservices/clients/ports_wiring.py` dedicato a porte applicative collegamento dipendenze (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

from core.service_ports import register_service_client_factories


def register_microservice_client_ports() -> None:
    """Avvia, configura o prepara microservizio client porte applicative (`register_microservice_client_ports`) (dell'architettura Microservizi FastAPI).
    """
    from microservices.clients.checkin_client import CheckinServiceClient
    from microservices.clients.core_client import CoreApiClient
    from microservices.clients.document_client import DocumentServiceClient
    from microservices.clients.email_client import EmailServiceClient
    from microservices.clients.messaging_client import MessagingServiceClient
    from microservices.clients.payments_client import PaymentsServiceClient
    from microservices.clients.pms_client import PmsServiceClient

    register_service_client_factories(
        {
            "core_api": CoreApiClient,
            "pms": PmsServiceClient,
            "payments": PaymentsServiceClient,
            "email": EmailServiceClient,
            "messaging": MessagingServiceClient,
            "document": DocumentServiceClient,
            "checkin": CheckinServiceClient,
        }
    )
