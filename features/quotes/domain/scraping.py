"""Modulo `features/quotes/domain/scraping.py` dedicato a scraping disponibilità web (del modulo Preventivi e Conferme)."""
from core.exceptions import ScrapingOccupancyValidationError
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional
from features.quotes.domain.enums import RateType
from features.quotes.domain.value_objects import Language, PartyComposition, StayPeriod, round_currency


def _normalize_scraped_daily_prices(raw: Any) -> tuple[tuple[str, float], ...]:
    """Normalizza un elenco di prezzi giornalieri in tuple ordinate `(iso_day, eur)` (`_normalize_scraped_daily_prices`).

    Args:
        raw (Any): Sequenza di coppie `(day, price)`, dizionari `{"day": ..., "price": ...}` o mappa `{day: price}`.

    Returns:
        tuple[tuple[str, float], ...]: Coppie ordinate per data ISO con importi arrotondati al centesimo.
    """
    if not raw:
        return ()
    entries: list[tuple[str, float]] = []
    items = raw.items() if isinstance(raw, dict) else raw
    for item in items:
        day_raw: Any = None
        price_raw: Any = None
        if isinstance(item, dict):
            day_raw = item.get("day") or item.get("date")
            price_raw = item.get("price") if "price" in item else item.get("price_eur")
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            day_raw, price_raw = item[0], item[1]
        if day_raw is None or price_raw is None:
            continue
        day_s = day_raw.isoformat() if isinstance(day_raw, date) else str(day_raw).strip()[:10]
        try:
            date.fromisoformat(day_s)
            price_f = round_currency(max(0.0, float(price_raw)))
        except (TypeError, ValueError):
            continue
        entries.append((day_s, price_f))
    entries.sort(key=lambda pair: pair[0])
    return tuple(entries)


@dataclass(frozen=True, slots=True)
class AvailabilityQuery:
    """Classe `AvailabilityQuery` che rappresenta e gestisce disponibilità query (del modulo Preventivi e Conferme).

    Attributes:
        stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
        occupancy (tuple[PartyComposition, ...]): Payload grezzo di occupazione estratto dal Cruscotto TeamSystem.
        language (Language): Parametro relativo a lingua (`language`).
        property_url (str): URL opzionale del Booking Engine della struttura (vuoto = default configurato sul Server).
    """

    stay: StayPeriod
    occupancy: tuple[PartyComposition, ...] = (PartyComposition(adults=2, children=0, infants=0),)
    language: Language = Language.IT
    property_url: str = ""

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `AvailabilityQuery`.

        Raises:
            ScrapingOccupancyValidationError: Se si verifica una condizione di errore gestita da `ScrapingOccupancyValidationError`.
        """
        if not self.occupancy:
            raise ScrapingOccupancyValidationError("Occupancy must contain at least one room configuration.")

    @property
    def total_adults(self) -> int:
        """Esegue l'operazione di totale adulti (`total_adults`) di `AvailabilityQuery`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return sum(p.adults for p in self.occupancy)

    @property
    def total_children(self) -> int:
        """Esegue l'operazione di totale bambini (`total_children`) di `AvailabilityQuery`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return sum(p.children for p in self.occupancy)

    @property
    def total_infants(self) -> int:
        """Esegue l'operazione di totale neonati (`total_infants`) di `AvailabilityQuery`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return sum(p.infants for p in self.occupancy)

    @property
    def total_rooms(self) -> int:
        """Esegue l'operazione di totale camere (`total_rooms`) di `AvailabilityQuery`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return len(self.occupancy)


@dataclass(frozen=True, slots=True)
class ScrapedRoomOffer:
    """Classe `ScrapedRoomOffer` che rappresenta e gestisce estratto via web camera offerta (del modulo Preventivi e Conferme).

    Attributes:
        raw_room_name (str): Stringa o testo per grezzo camera nome (`raw_room_name`).
        raw_rate_plan_name (str): Stringa o testo per grezzo tariffa piano tariffario nome (`raw_rate_plan_name`).
        raw_board_name (str): Stringa o testo per grezzo trattamento nome (`raw_board_name`).
        price (float): Parametro relativo a prezzo (`price`).
        rate_type (RateType): Parametro relativo a tariffa tipo (`rate_type`).
        nights (int): Parametro relativo a notti (`nights`).
        matched_room_type_id (Optional[int]): Identificativo univoco relativo a corrispondente camera tipo (`matched_room_type_id`).
        matched_rate_plan_id (Optional[int]): Identificativo univoco relativo a corrispondente tariffa piano tariffario (`matched_rate_plan_id`).
        matched_board_basis_id (Optional[int]): Identificativo univoco relativo a corrispondente trattamento (`matched_board_basis_id`).
        currency (str): Parametro relativo a valuta (`currency`).
        cancellation_summary (str): Parametro relativo a cancellazione riepilogo (`cancellation_summary`).
        metadata (dict[str, Any]): Parametro relativo a metadati (`metadata`).
    """

    raw_room_name: str
    raw_rate_plan_name: str
    raw_board_name: str
    price: float
    rate_type: RateType = RateType.PER_STAY
    nights: int = 1
    matched_room_type_id: Optional[int] = None
    matched_rate_plan_id: Optional[int] = None
    matched_board_basis_id: Optional[int] = None
    currency: str = "EUR"
    cancellation_summary: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    daily_prices: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        """Normalizza `daily_prices` in coppie ordinate `(YYYY-MM-DD, eur)` subito dopo l'inizializzazione."""
        object.__setattr__(self, "daily_prices", _normalize_scraped_daily_prices(self.daily_prices))

    @property
    def has_daily_prices(self) -> bool:
        """Indica se l'offerta contiene il dettaglio prezzi notte per notte (`has_daily_prices`).

        Returns:
            bool: `True` se `daily_prices` è popolato.
        """
        return bool(self.daily_prices)

    @property
    def has_variable_daily_prices(self) -> bool:
        """Indica se le tariffe giornaliere variano tra una notte e l'altra (`has_variable_daily_prices`).

        Returns:
            bool: `True` se sono presenti almeno due prezzi giornalieri distinti al centesimo.
        """
        if len(self.daily_prices) < 2:
            return False
        return len({int(round(p * 100)) for _, p in self.daily_prices}) > 1

    @property
    def min_daily_price(self) -> Optional[float]:
        """Restituisce la tariffa minima tra le notti dell'offerta (`min_daily_price`).

        Returns:
            Optional[float]: Prezzo minimo giornaliero oppure `None` se assente.
        """
        if not self.daily_prices:
            return None
        return min(p for _, p in self.daily_prices)

    @property
    def max_daily_price(self) -> Optional[float]:
        """Restituisce la tariffa massima tra le notti dell'offerta (`max_daily_price`).

        Returns:
            Optional[float]: Prezzo massimo giornaliero oppure `None` se assente.
        """
        if not self.daily_prices:
            return None
        return max(p for _, p in self.daily_prices)

    @property
    def per_night_price(self) -> float:
        """Esegue l'operazione di per notte prezzo (`per_night_price`) di `ScrapedRoomOffer`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if self.rate_type == RateType.PER_NIGHT:
            return self.price
        return round(self.price / max(1, self.nights), 2)

    @property
    def total_stay_price(self) -> float:
        """Esegue l'operazione di totale soggiorno prezzo (`total_stay_price`) di `ScrapedRoomOffer`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if self.daily_prices:
            return round_currency(sum(p for _, p in self.daily_prices))
        if self.rate_type == RateType.PER_STAY:
            return self.price
        return round(self.price * max(1, self.nights), 2)


@dataclass(frozen=True, slots=True)
class ScrapedAvailabilityResult:
    """Classe `ScrapedAvailabilityResult` che rappresenta e gestisce estratto via web disponibilità risultato (del modulo Preventivi e Conferme).

    Attributes:
        query (AvailabilityQuery): Oggetto query contenente i criteri di ricerca, importo o stato pagamento.
        offers (tuple[ScrapedRoomOffer, ...]): Parametro relativo a offers (`offers`).
        source_provider (str): Parametro relativo a sorgente provider (`source_provider`).
        raw_response_info (str): Parametro relativo a grezzo risposta informazioni (`raw_response_info`).
        error_message (Optional[str]): Parametro relativo a errore messaggio (`error_message`).
    """

    query: AvailabilityQuery
    offers: tuple[ScrapedRoomOffer, ...]
    source_provider: str = "TeamSystem"
    raw_response_info: str = ""
    error_message: Optional[str] = None

    @property
    def total_offers_found(self) -> int:
        """Esegue l'operazione di totale offers trovato (`total_offers_found`) di `ScrapedAvailabilityResult`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return len(self.offers)

    @property
    def has_availability(self) -> bool:
        """Verifica la condizione relativa a disponibilità (`has_availability`) di `ScrapedAvailabilityResult`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return len(self.offers) > 0
