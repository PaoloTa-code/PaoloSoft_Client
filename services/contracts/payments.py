"""Modulo `services/contracts/payments.py` dedicato a pagamenti (dell'applicazione PaoloSoft)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional

from core.exceptions import PaymentLinkValidationError


class PaymentStatus(Enum):
    """Enumerazione `PaymentStatus` dei valori ammessi per stato pagamento gateway (`PaymentStatus`).

    Attributes:
        PAID: Parametro relativo a pagato (`PAID`).
        PENDING: Parametro relativo a in attesa (`PENDING`).
        EXPIRED: Parametro relativo a scaduto (`EXPIRED`).
        FAILED: Parametro relativo a fallito (`FAILED`).
        UNKNOWN: Parametro relativo a sconosciuto (`UNKNOWN`).
    """

    PAID = "PAID"
    PENDING = "PENDING"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


@dataclass
class PaymentLinkQuery:
    """DTO puro `PaymentLinkQuery` per la richiesta di generazione link di pagamento (`PaymentLinkQuery`).

    Attributes:
        amount (float): Importo monetario espresso in Euro.
        reference_text (str): Testo causale o riferimento associato al pagamento.
        expires_at (Optional[datetime]): Data/ora opzionale di scadenza del link.
        quote_ref (str): Riferimento preventivo o documento collegato.
        guest_name (str): Nominativo ospite intestatario.
        customer_email (Optional[str]): Indirizzo email opzionale dell'ospite.
        customer_phone (Optional[str]): Recapito telefonico opzionale dell'ospite.
        currency (str): Codice valuta ISO (default `'EUR'`).
    """

    amount: float
    reference_text: str
    expires_at: Optional[datetime] = None
    quote_ref: str = ""
    guest_name: str = ""
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    currency: str = "EUR"

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi di `PaymentLinkQuery`.

        Raises:
            PaymentLinkValidationError: Se l'importo non è positivo o la causale è vuota.
        """
        if self.amount <= 0.0:
            raise PaymentLinkValidationError("Payment link amount must be greater than zero.")
        if not self.reference_text.strip():
            raise PaymentLinkValidationError("Payment link reference text cannot be empty.")


@dataclass
class PaymentLinkResult:
    """DTO puro `PaymentLinkResult` per l'esito della generazione link di pagamento (`PaymentLinkResult`).

    Attributes:
        success (bool): `True` se il link è stato creato con successo.
        payment_url (Optional[str]): URL completo del link di pagamento generato.
        qr_code_url (Optional[str]): URL opzionale del codice QR associato.
        error_message (Optional[str]): Eventuale messaggio diagnostico di errore.
        execution_time_sec (float): Durata dell'operazione in secondi.
    """

    success: bool
    payment_url: Optional[str] = None
    qr_code_url: Optional[str] = None
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0


@dataclass
class PaymentStatusQuery:
    """DTO puro `PaymentStatusQuery` per la verifica dello stato di un link di pagamento (`PaymentStatusQuery`).

    Attributes:
        payment_url (str): URL completo del link di pagamento da verificare.
        reference_text (str): Testo riferimento o causale attesa.
        amount (Optional[float]): Importo atteso espresso in Euro.
        guest_name (str): Nominativo ospite associato.
        quote_ref (str): Riferimento preventivo o documento collegato.
    """

    payment_url: str
    reference_text: str = ""
    amount: Optional[float] = None
    guest_name: str = ""
    quote_ref: str = ""


@dataclass
class PaymentStatusResult:
    """DTO puro `PaymentStatusResult` per l'esito della verifica stato pagamento (`PaymentStatusResult`).

    Attributes:
        status (PaymentStatus): Stato rilevato dal gateway.
        is_paid (bool): `True` se il pagamento risulta approvato/saldato.
        status_label (str): Etichetta testuale descrittiva dello stato.
        transaction_id (Optional[str]): ID univoco transazione restituito dal gateway.
        paid_at (Optional[str]): Timestamp testuale della transazione pagata.
        paid_amount (Optional[float]): Importo effettivamente incassato.
        card_circuit (Optional[str]): Circuito carta rilevato (es. Visa, Mastercard).
        card_last4 (Optional[str]): Ultime 4 cifre della carta utilizzata.
        error_message (Optional[str]): Eventuale messaggio diagnostico di errore.
        execution_time_sec (float): Durata dell'operazione in secondi.
    """

    status: PaymentStatus
    is_paid: bool
    status_label: str
    transaction_id: Optional[str] = None
    paid_at: Optional[str] = None
    paid_amount: Optional[float] = None
    card_circuit: Optional[str] = None
    card_last4: Optional[str] = None
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0


_display_name_resolver: Optional[Callable[[Optional[str]], str]] = None
_verification_lookup: Optional[
    Callable[[Optional[str], Optional[str]], Optional[dict[str, Any]]]
] = None


def register_payment_provider_adapters(
    *,
    display_name_resolver: Optional[Callable[[Optional[str]], str]] = None,
    verification_lookup: Optional[
        Callable[[Optional[str], Optional[str]], Optional[dict[str, Any]]]
    ] = None,
) -> None:
    """Avvia, configura o prepara pagamento provider adattatori (`register_payment_provider_adapters`) (dell'applicazione PaoloSoft).

    Args:
        display_name_resolver (Optional[Callable[[Optional[str]], str]]): Funzione callable o callback per visualizzazione nome risolutore (`display_name_resolver`).
        verification_lookup (Optional[Callable[[Optional[str], Optional[str]], Optional[dict[str, Any]]]]): Parametro relativo a verifica pagamento ricerca (`verification_lookup`).
    """
    global _display_name_resolver, _verification_lookup
    if display_name_resolver is not None:
        _display_name_resolver = display_name_resolver
    if verification_lookup is not None:
        _verification_lookup = verification_lookup


def get_payment_gateway_display_name(provider_id: Optional[str]) -> str:
    """Recupera e restituisce pagamento gateway di pagamento visualizzazione nome (`get_payment_gateway_display_name`) (dell'applicazione PaoloSoft).

    Args:
        provider_id (Optional[str]): Identificativo univoco relativo a provider (`provider_id`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if _display_name_resolver is not None:
        return _display_name_resolver(provider_id)
    pid = (provider_id or "").strip()
    return pid.capitalize() if pid else "Online"


def get_payment_verification(
    document_hash: Optional[str] = None,
    payment_url: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Recupera e restituisce pagamento verifica pagamento (`get_payment_verification`) (dell'applicazione PaoloSoft).

    Args:
        document_hash (Optional[str]): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
        payment_url (Optional[str]): URL completo del link di pagamento generato dal gateway.

    Returns:
        Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    if _verification_lookup is None:
        return None
    return _verification_lookup(document_hash, payment_url)
