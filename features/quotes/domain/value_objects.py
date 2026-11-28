"""Modulo `features/quotes/domain/value_objects.py` dedicato a valore oggetti (del modulo Preventivi e Conferme)."""
from core.exceptions import DocumentInvariantError
from dataclasses import dataclass
from datetime import date, time
import hashlib
from typing import Optional
from core.localization import Language, LocalizedText
from features.quotes.domain.enums import DiscountType, DocumentKind
from features.quotes.domain.money import round_currency
from features.quotes.domain.pricing import DiscountStrategyFactory


def generate_document_hash_id(
    first_name: str,
    last_name: str,
    progressive_num: int,
    prefix: str,
    date_created_str: str,
) -> str:
    """Costruisce e restituisce documento codice hash ID (`generate_document_hash_id`) (del modulo Preventivi e Conferme).

    Args:
        first_name (str): Stringa o testo per primo nome (`first_name`).
        last_name (str): Stringa o testo per ultimo nome (`last_name`).
        progressive_num (int): Valore numerico o indice per numero progressivo numero (`progressive_num`).
        prefix (str): Parametro relativo a prefisso (`prefix`).
        date_created_str (str): Stringa o testo per data creato stringa (`date_created_str`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    raw_string = f"{first_name}{last_name}{progressive_num}{prefix}{date_created_str}"
    digest = hashlib.sha256(raw_string.encode("utf-8")).hexdigest()[:8].upper()
    return f"{prefix}{digest}"


@dataclass(frozen=True, slots=True)
class GuestName:
    """Classe `GuestName` che rappresenta e gestisce ospite nome (del modulo Preventivi e Conferme).

    Attributes:
        first_name (str): Stringa o testo per primo nome (`first_name`).
        last_name (str): Stringa o testo per ultimo nome (`last_name`).
        phone (str): Parametro relativo a telefono (`phone`).
        email (str): Parametro relativo a email (`email`).
    """
    first_name: str
    last_name: str
    phone: str = ""
    email: str = ""

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `GuestName`.

        Raises:
            DocumentInvariantError: Se si verifica una condizione di errore gestita da `DocumentInvariantError`.
        """
        if not self.first_name.strip() or not self.last_name.strip():
            raise DocumentInvariantError("First and last name cannot be empty.")

    @property
    def full_name(self) -> str:
        """Esegue l'operazione di completo nome (`full_name`) di `GuestName`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return f"{self.first_name} {self.last_name}"


@dataclass(frozen=True, slots=True)
class StayPeriod:
    """Classe `StayPeriod` che rappresenta e gestisce soggiorno periodo di soggiorno (del modulo Preventivi e Conferme).

    Attributes:
        check_in (date): Data di arrivo (check-in) prevista per il soggiorno.
        check_out (date): Data di partenza (check-out) prevista per il soggiorno.
    """
    check_in: date
    check_out: date

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `StayPeriod`.

        Raises:
            DocumentInvariantError: Se si verifica una condizione di errore gestita da `DocumentInvariantError`.
        """
        if self.check_in > self.check_out:
            raise DocumentInvariantError("Check-out date cannot be before check-in date.")

    @property
    def nights(self) -> int:
        """Esegue l'operazione di notti (`nights`) di `StayPeriod`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return (self.check_out - self.check_in).days

    @property
    def days(self) -> int:
        """Esegue l'operazione di giorni (`days`) di `StayPeriod`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return self.nights + 1

    @property
    def is_day_use(self) -> bool:
        """Verifica la condizione relativa a giorno utilizzo (`is_day_use`) di `StayPeriod`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.nights == 0


@dataclass(frozen=True, slots=True)
class PartyComposition:
    """Classe `PartyComposition` che rappresenta e gestisce composizione ospiti composizione (del modulo Preventivi e Conferme).

    Attributes:
        adults (int): Parametro relativo a adulti (`adults`).
        children (int): Parametro relativo a bambini (`children`).
        infants (int): Parametro relativo a neonati (`infants`).
    """
    adults: int = 0
    children: int = 0
    infants: int = 0

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `PartyComposition`.

        Raises:
            DocumentInvariantError: Se si verifica una condizione di errore gestita da `DocumentInvariantError`.
        """
        if self.adults < 0 or self.children < 0 or self.infants < 0:
            raise DocumentInvariantError("Guest counts cannot be negative.")

    @property
    def total_guests(self) -> int:
        """Esegue l'operazione di totale ospiti (`total_guests`) di `PartyComposition`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return self.adults + self.children + self.infants


@dataclass(frozen=True, slots=True)
class Discount:
    """Classe `Discount` che rappresenta e gestisce sconto (del modulo Preventivi e Conferme).

    Attributes:
        kind (DiscountType): Parametro relativo a tipologia (`kind`).
        amount (float): Importo monetario espresso in Euro.
        reason (str): Parametro relativo a motivazione (`reason`).
    """
    kind: DiscountType = DiscountType.NONE
    amount: float = 0.0
    reason: str = ""

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `Discount`.

        Raises:
            DocumentInvariantError: Se si verifica una condizione di errore gestita da `DocumentInvariantError`.
        """
        if self.amount < 0.0:
            raise DocumentInvariantError("Discount amount cannot be negative.")
        if self.kind == DiscountType.PERCENTAGE and self.amount > 100.0:
            raise DocumentInvariantError("Percentage discount cannot exceed 100%.")

    def calculate_savings(self, subtotal: float) -> float:
        """Calcola savings (`calculate_savings`) di `Discount`.

        Args:
            subtotal (float): Parametro relativo a subtotal (`subtotal`).

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        strategy = DiscountStrategyFactory.get_strategy(self.kind)
        return strategy.calculate_savings(self.amount, subtotal)


@dataclass(frozen=True, slots=True)
class RatePlanSnapshot:
    """Classe `RatePlanSnapshot` che rappresenta e gestisce tariffa piano tariffario snapshot (del modulo Preventivi e Conferme).

    Attributes:
        rate_plan_id (Optional[int]): Identificativo univoco relativo a tariffa piano tariffario (`rate_plan_id`).
        name (str): Parametro relativo a nome (`name`).
        conditions (str): Parametro relativo a conditions (`conditions`).
    """
    rate_plan_id: Optional[int] = None
    name: str = ""
    conditions: str = ""


@dataclass(frozen=True, slots=True)
class PaymentTermsSnapshot:
    """Classe `PaymentTermsSnapshot` che rappresenta e gestisce pagamento terms snapshot (del modulo Preventivi e Conferme).

    Attributes:
        payment_method_id (Optional[int]): Identificativo univoco relativo a pagamento metodo (`payment_method_id`).
        instructions (str): Parametro relativo a instructions (`instructions`).
    """
    payment_method_id: Optional[int] = None
    instructions: str = ""


@dataclass(frozen=True, slots=True)
class EndingSnapshot:
    """Classe `EndingSnapshot` che rappresenta e gestisce chiusura documento snapshot (del modulo Preventivi e Conferme).

    Attributes:
        ending_id (Optional[int]): Identificativo univoco relativo a chiusura documento (`ending_id`).
        text (str): Stringa di testo da analizzare, formattare o visualizzare.
    """
    ending_id: Optional[int] = None
    text: str = ""


@dataclass(frozen=True, slots=True)
class OfferValidity:
    """Classe `OfferValidity` che rappresenta e gestisce offerta validità offerta (del modulo Preventivi e Conferme).

    Attributes:
        expiration_date (date): Data di scadenza dell'opzione o dell'offerta.
        expiration_time (time): Orario di scadenza dell'opzione nel formato `HH:MM`.
    """
    expiration_date: date
    expiration_time: time


@dataclass(frozen=True, slots=True)
class DocumentReference:
    """Classe `DocumentReference` che rappresenta e gestisce documento riferimento (del modulo Preventivi e Conferme).

    Attributes:
        kind (DocumentKind): Parametro relativo a tipologia (`kind`).
        progressive_number (int): Parametro relativo a numero progressivo numero (`progressive_number`).
        hash_id (str): Identificativo univoco relativo a codice hash (`hash_id`).
        source_quote_hash (Optional[str]): Codice hash del preventivo originario da cui deriva la conferma.
    """
    kind: DocumentKind
    progressive_number: int
    hash_id: str
    source_quote_hash: Optional[str] = None

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `DocumentReference`.

        Raises:
            DocumentInvariantError: Se si verifica una condizione di errore gestita da `DocumentInvariantError`.
        """
        if self.progressive_number < 0:
            raise DocumentInvariantError("Progressive number cannot be negative.")
        if not self.hash_id.strip():
            raise DocumentInvariantError("Document hash_id cannot be empty.")
