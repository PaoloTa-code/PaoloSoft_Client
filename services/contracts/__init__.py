"""Modulo `services/contracts/__init__.py` dedicato a inizializzazione (dell'applicazione PaoloSoft)."""
from services.contracts.payments import (
    get_payment_gateway_display_name,
    get_payment_verification,
    register_payment_provider_adapters,
)
from services.contracts.pms import (
    BasePmsClient,
    PMS_RESERVATION_STATUSES,
    PmsClientFactoryProtocol,
    PmsCredentialsConfigProtocol,
    PmsInsertionResult,
    PmsOptionExpirationBatchResult,
    PmsOptionExpirationItemResult,
    PmsProgressCallback,
    PmsReservationRequest,
    PmsRoomReservationItem,
    apply_option_release_statement_to_note,
    format_option_release_statement,
    get_default_pms_client_factory,
    register_pms_provider_adapters,
    resolve_default_pms_config,
    round_currency,
)

from services.contracts.whatsapp import WhatsAppTransport

__all__ = [
    "WhatsAppTransport",
    "BasePmsClient",
    "PMS_RESERVATION_STATUSES",
    "PmsClientFactoryProtocol",
    "PmsCredentialsConfigProtocol",
    "PmsInsertionResult",
    "PmsOptionExpirationBatchResult",
    "PmsOptionExpirationItemResult",
    "PmsProgressCallback",
    "PmsReservationRequest",
    "PmsRoomReservationItem",
    "apply_option_release_statement_to_note",
    "format_option_release_statement",
    "get_default_pms_client_factory",
    "get_payment_gateway_display_name",
    "get_payment_verification",
    "register_payment_provider_adapters",
    "register_pms_provider_adapters",
    "resolve_default_pms_config",
    "round_currency",
]
