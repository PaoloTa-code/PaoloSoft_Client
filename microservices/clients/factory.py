"""Modulo `microservices/clients/factory.py` dedicato a factory (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations
from core.exceptions import UnknownMicroserviceError

from typing import Any, Optional

import httpx

from microservices.clients.base import BaseServiceClient
from microservices.clients.checkin_client import CheckinServiceClient
from microservices.clients.document_client import DocumentServiceClient
from microservices.clients.email_client import EmailServiceClient
from microservices.clients.messaging_client import MessagingServiceClient
from microservices.clients.payments_client import PaymentsServiceClient
from microservices.clients.pms_client import PmsServiceClient


class ServiceClientRegistry:
    """Classe `ServiceClientRegistry` che rappresenta e gestisce servizio client registro (dell'architettura Microservizi FastAPI).

    Attributes:
        pms: Parametro relativo a PMS TeamSystem (`pms`).
        payments: Parametro relativo a pagamenti (`payments`).
        email: Parametro relativo a email (`email`).
        messaging: Parametro relativo a messaggistica istantanea (`messaging`).
        document: Entità di dominio `Document` (Preventivo o Conferma).
        _core_kw: Parametro relativo a nucleo argomenti nominali (`_core_kw`).
        _core (Optional[Any]): Parametro relativo a nucleo (`_core`).
    """

    def __init__(
        self,
        *,
        transports: Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]] = None,
        base_urls: Optional[dict[str, str]] = None,
        unified_base_url: Optional[str] = None,
        api_token: Optional[str] = None,
    ) -> None:
        """Inizializza una nuova istanza di `ServiceClientRegistry` configurando lo stato interno e le dipendenze.

        Args:
            transports (Optional[dict[str, httpx.BaseTransport | httpx.AsyncBaseTransport]]): Parametro relativo a trasporti (`transports`).
            base_urls (Optional[dict[str, str]]): Parametro relativo a base URL (`base_urls`).
            unified_base_url (Optional[str]): URL base unico di fallback verso il Server unificato.
            api_token (Optional[str]): Token API LAN esplicito condiviso da tutti i client del registro.
        """
        tr = transports or {}
        urls = base_urls or {}
        fallback_url = unified_base_url.strip().rstrip("/") if isinstance(unified_base_url, str) and unified_base_url.strip() else None
        kw = lambda key: {
            "transport": tr.get(key),
            "base_url": urls.get(key) or fallback_url,
            "api_token": api_token,
        }
        self.pms = PmsServiceClient(**kw("pms"))
        self.payments = PaymentsServiceClient(**kw("payments"))
        self.email = EmailServiceClient(**kw("email"))
        self.messaging = MessagingServiceClient(**kw("messaging"))
        self.document = DocumentServiceClient(**kw("document"))
        self.checkin = CheckinServiceClient(**kw("core_api"))
        self._core_kw = kw("core_api")
        self._core: Optional[Any] = None

    @property
    def core_api(self):
        """Esegue l'operazione di nucleo API (`core_api`) di `ServiceClientRegistry`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        if self._core is None:
            from microservices.clients.core_client import CoreApiClient

            self._core = CoreApiClient(registry=self, **self._core_kw)
        return self._core

    def get(self, service_key: str) -> BaseServiceClient:
        """Esegue l'operazione di recupero (`get`) di `ServiceClientRegistry`.

        Args:
            service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).

        Returns:
            BaseServiceClient: Istanza di `BaseServiceClient` risultante dall'esecuzione.

        Raises:
            UnknownMicroserviceError: Se si verifica una condizione di errore gestita da `UnknownMicroserviceError`.
        """
        key = (service_key or "").strip().lower()
        mapping: dict[str, Any] = {
            "core_api": self.core_api,
            "pms": self.pms,
            "payments": self.payments,
            "email": self.email,
            "messaging": self.messaging,
            "document": self.document,
            "checkin": self.checkin,
        }
        if key not in mapping:
            raise UnknownMicroserviceError(f"Unknown microservice key: {service_key!r}")
        return mapping[key]


def get_email_client(**kwargs: Any) -> EmailServiceClient:
    """Recupera e restituisce email client (`get_email_client`) (dell'architettura Microservizi FastAPI).

    Args:
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        EmailServiceClient: Istanza di `EmailServiceClient` risultante dall'esecuzione.
    """
    return EmailServiceClient(**kwargs)


def get_messaging_client(**kwargs: Any) -> MessagingServiceClient:
    """Recupera e restituisce messaggistica istantanea client (`get_messaging_client`) (dell'architettura Microservizi FastAPI).

    Args:
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        MessagingServiceClient: Istanza di `MessagingServiceClient` risultante dall'esecuzione.
    """
    return MessagingServiceClient(**kwargs)


def get_pms_client(**kwargs: Any) -> PmsServiceClient:
    """Recupera e restituisce PMS TeamSystem client (`get_pms_client`) (dell'architettura Microservizi FastAPI).

    Args:
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        PmsServiceClient: Istanza di `PmsServiceClient` risultante dall'esecuzione.
    """
    return PmsServiceClient(**kwargs)


def get_payments_client(**kwargs: Any) -> PaymentsServiceClient:
    """Recupera e restituisce pagamenti client (`get_payments_client`) (dell'architettura Microservizi FastAPI).

    Args:
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        PaymentsServiceClient: Istanza di `PaymentsServiceClient` risultante dall'esecuzione.
    """
    return PaymentsServiceClient(**kwargs)


def get_document_client(**kwargs: Any) -> DocumentServiceClient:
    """Recupera e restituisce documento client (`get_document_client`) (dell'architettura Microservizi FastAPI).

    Args:
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        DocumentServiceClient: Istanza di `DocumentServiceClient` risultante dall'esecuzione.
    """
    return DocumentServiceClient(**kwargs)


def get_core_client(**kwargs: Any):
    """Recupera e restituisce nucleo client (`get_core_client`) (dell'architettura Microservizi FastAPI).

    Args:
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from microservices.clients.core_client import CoreApiClient

    return CoreApiClient(**kwargs)


def get_checkin_client(**kwargs: Any) -> CheckinServiceClient:
    """Recupera e restituisce il client HTTP del modulo Check-in da Smartphone (`get_checkin_client`).

    Args:
        **kwargs (Any): Parametri nominali opzionali inoltrati a `CheckinServiceClient`.

    Returns:
        CheckinServiceClient: Istanza del client HTTP Check-in.
    """
    return CheckinServiceClient(**kwargs)
