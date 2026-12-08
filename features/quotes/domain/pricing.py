"""Modulo `features/quotes/domain/pricing.py` dedicato a tariffazione (del modulo Preventivi e Conferme)."""
from core.exceptions import UnsupportedPricingStrategyError
from abc import ABC, abstractmethod
from decimal import Decimal
from typing import Protocol
from features.quotes.domain.money import round_currency, to_decimal


class StayPeriodLike(Protocol):
    """Protocollo strutturale `StayPeriodLike` che definisce il contratto per soggiorno periodo di soggiorno like (del modulo Preventivi e Conferme).

    Attributes:
        nights (int): Parametro relativo a notti (`nights`).
    """
    nights: int


class PartyCompositionLike(Protocol):
    """Protocollo strutturale `PartyCompositionLike` che definisce il contratto per composizione ospiti composizione like (del modulo Preventivi e Conferme).

    Attributes:
        total_guests (int): Parametro relativo a totale ospiti (`total_guests`).
    """
    total_guests: int


class RoomPricingStrategy(ABC):
    """Classe `RoomPricingStrategy` che rappresenta e gestisce camera tariffazione strategia (del modulo Preventivi e Conferme).
    """

    @abstractmethod
    def calculate_total(self, unit_price: float, quantity: int, stay: StayPeriodLike) -> float:
        """Calcola totale (`calculate_total`) di `RoomPricingStrategy`.

        Args:
            unit_price (float): Importo o valore economico per unitario prezzo (`unit_price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        pass


class PerStayRoomPricingStrategy(RoomPricingStrategy):
    """Classe `PerStayRoomPricingStrategy` che rappresenta e gestisce per soggiorno camera tariffazione strategia (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, unit_price: float, quantity: int, stay: StayPeriodLike) -> float:
        """Calcola totale (`calculate_total`) di `PerStayRoomPricingStrategy`.

        Args:
            unit_price (float): Importo o valore economico per unitario prezzo (`unit_price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(unit_price) * quantity)


class PerNightRoomPricingStrategy(RoomPricingStrategy):
    """Classe `PerNightRoomPricingStrategy` che rappresenta e gestisce per notte camera tariffazione strategia (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, unit_price: float, quantity: int, stay: StayPeriodLike) -> float:
        """Calcola totale (`calculate_total`) di `PerNightRoomPricingStrategy`.

        Args:
            unit_price (float): Importo o valore economico per unitario prezzo (`unit_price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(unit_price) * quantity * stay.nights)


class RoomPricingStrategyFactory:
    """Factory `RoomPricingStrategyFactory` per l'istanziazione e risoluzione di camera tariffazione strategia factory (del modulo Preventivi e Conferme).

    Attributes:
        _strategies (dict): Parametro relativo a strategie (`_strategies`).
    """

    _strategies: dict = {}

    @classmethod
    def get_strategy(cls, rate_type) -> RoomPricingStrategy:
        """Recupera e restituisce strategia (`get_strategy`) di `RoomPricingStrategyFactory`.

        Args:
            rate_type: Parametro relativo a tariffa tipo (`rate_type`).

        Returns:
            RoomPricingStrategy: Istanza di `RoomPricingStrategy` risultante dall'esecuzione.

        Raises:
            UnsupportedPricingStrategyError: Se si verifica una condizione di errore gestita da `UnsupportedPricingStrategyError`.
        """
        from features.quotes.domain.enums import RateType
        val = rate_type.value if hasattr(rate_type, "value") else str(rate_type)
        if val == RateType.PER_STAY.value:
            return PerStayRoomPricingStrategy()
        elif val == RateType.PER_NIGHT.value:
            return PerNightRoomPricingStrategy()
        raise UnsupportedPricingStrategyError(f"Room rate type '{rate_type}' not supported.")


class SupplementPricingStrategy(ABC):
    """Classe `SupplementPricingStrategy` che rappresenta e gestisce supplemento tariffazione strategia (del modulo Preventivi e Conferme).
    """

    @abstractmethod
    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola totale (`calculate_total`) di `SupplementPricingStrategy`.

        Args:
            price (float): Parametro relativo a prezzo (`price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyCompositionLike): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        pass


class PerStaySupplementPricingStrategy(SupplementPricingStrategy):
    """Classe `PerStaySupplementPricingStrategy` che rappresenta e gestisce per soggiorno supplemento tariffazione strategia (del modulo Preventivi e Conferme).
    """

    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola totale (`calculate_total`) di `PerStaySupplementPricingStrategy`.

        Args:
            price (float): Parametro relativo a prezzo (`price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyCompositionLike): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(price) * quantity)


class PerNightSupplementPricingStrategy(SupplementPricingStrategy):
    """Classe `PerNightSupplementPricingStrategy` che rappresenta e gestisce per notte supplemento tariffazione strategia (del modulo Preventivi e Conferme).
    """

    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola totale (`calculate_total`) di `PerNightSupplementPricingStrategy`.

        Args:
            price (float): Parametro relativo a prezzo (`price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyCompositionLike): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(price) * quantity * stay.nights)


class PerPersonSupplementPricingStrategy(SupplementPricingStrategy):
    """Classe `PerPersonSupplementPricingStrategy` che rappresenta e gestisce per person supplemento tariffazione strategia (del modulo Preventivi e Conferme).
    """

    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola totale (`calculate_total`) di `PerPersonSupplementPricingStrategy`.

        Args:
            price (float): Parametro relativo a prezzo (`price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyCompositionLike): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(price) * quantity * party.total_guests)


class PerDaySupplementPricingStrategy(SupplementPricingStrategy):
    """Classe `PerDaySupplementPricingStrategy` che rappresenta e gestisce per giorno supplemento tariffazione strategia (del modulo Preventivi e Conferme).
    """

    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola totale (`calculate_total`) di `PerDaySupplementPricingStrategy`.

        Args:
            price (float): Parametro relativo a prezzo (`price`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            stay (StayPeriodLike): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyCompositionLike): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(price) * quantity * (stay.nights + 1))


class PerPersonPerNightSupplementPricingStrategy(SupplementPricingStrategy):
    """Strategia di tariffazione `PerPersonPerNightSupplementPricingStrategy` per calcoli a persona a notte."""

    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola il totale moltiplicando prezzo, quantità, ospiti e notti (`calculate_total`).

        Args:
            price (float): Prezzo unitario.
            quantity (int): Quantità selezionata.
            stay (StayPeriodLike): Intervallo di soggiorno (`nights`).
            party (PartyCompositionLike): Composizione ospiti (`total_guests`).

        Returns:
            float: Totale arrotondato a 2 decimali.
        """
        return round_currency(to_decimal(price) * quantity * max(1, party.total_guests) * stay.nights)


class PerPersonPerDaySupplementPricingStrategy(SupplementPricingStrategy):
    """Strategia di tariffazione `PerPersonPerDaySupplementPricingStrategy` per calcoli a persona al giorno."""

    def calculate_total(
        self, price: float, quantity: int, stay: StayPeriodLike, party: PartyCompositionLike
    ) -> float:
        """Calcola il totale moltiplicando prezzo, quantità, ospiti e giorni (`calculate_total`).

        Args:
            price (float): Prezzo unitario.
            quantity (int): Quantità selezionata.
            stay (StayPeriodLike): Intervallo di soggiorno (`nights + 1` giorni).
            party (PartyCompositionLike): Composizione ospiti (`total_guests`).

        Returns:
            float: Totale arrotondato a 2 decimali.
        """
        return round_currency(to_decimal(price) * quantity * max(1, party.total_guests) * (stay.nights + 1))


class SupplementPricingStrategyFactory:
    """Factory `SupplementPricingStrategyFactory` per l'istanziazione e risoluzione di supplemento tariffazione strategia factory (del modulo Preventivi e Conferme).
    """

    @classmethod
    def get_strategy(cls, pricing_logic) -> SupplementPricingStrategy:
        """Recupera e restituisce strategia (`get_strategy`) di `SupplementPricingStrategyFactory`.

        Args:
            pricing_logic: Parametro relativo a tariffazione logica di calcolo (`pricing_logic`).

        Returns:
            SupplementPricingStrategy: Istanza di `SupplementPricingStrategy` risultante dall'esecuzione.

        Raises:
            UnsupportedPricingStrategyError: Se si verifica una condizione di errore gestita da `UnsupportedPricingStrategyError`.
        """
        from features.quotes.domain.enums import PricingLogic
        val = pricing_logic.value if hasattr(pricing_logic, "value") else str(pricing_logic)
        if val in (PricingLogic.PER_STAY.value, PricingLogic.PER_UNIT.value):
            return PerStaySupplementPricingStrategy()
        elif val == PricingLogic.PER_NIGHT.value:
            return PerNightSupplementPricingStrategy()
        elif val == PricingLogic.PER_PERSON.value:
            return PerPersonSupplementPricingStrategy()
        elif val == PricingLogic.PER_DAY.value:
            return PerDaySupplementPricingStrategy()
        elif val == PricingLogic.PER_PERSON_PER_NIGHT.value:
            return PerPersonPerNightSupplementPricingStrategy()
        elif val == PricingLogic.PER_PERSON_PER_DAY.value:
            return PerPersonPerDaySupplementPricingStrategy()
        raise UnsupportedPricingStrategyError(f"Supplement pricing logic '{pricing_logic}' not supported.")


class DiscountStrategy(ABC):
    """Classe `DiscountStrategy` che rappresenta e gestisce sconto strategia (del modulo Preventivi e Conferme).
    """

    @abstractmethod
    def calculate_savings(self, amount: float, subtotal: float) -> float:
        """Calcola savings (`calculate_savings`) di `DiscountStrategy`.

        Args:
            amount (float): Importo monetario espresso in Euro.
            subtotal (float): Parametro relativo a subtotal (`subtotal`).

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        pass


class NoDiscountStrategy(DiscountStrategy):
    """Classe `NoDiscountStrategy` che rappresenta e gestisce nessun sconto strategia (del modulo Preventivi e Conferme).
    """
    def calculate_savings(self, amount: float, subtotal: float) -> float:
        """Calcola savings (`calculate_savings`) di `NoDiscountStrategy`.

        Args:
            amount (float): Importo monetario espresso in Euro.
            subtotal (float): Parametro relativo a subtotal (`subtotal`).

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return 0.0


class FixedDiscountStrategy(DiscountStrategy):
    """Classe `FixedDiscountStrategy` che rappresenta e gestisce fixed sconto strategia (del modulo Preventivi e Conferme).
    """
    def calculate_savings(self, amount: float, subtotal: float) -> float:
        """Calcola savings (`calculate_savings`) di `FixedDiscountStrategy`.

        Args:
            amount (float): Importo monetario espresso in Euro.
            subtotal (float): Parametro relativo a subtotal (`subtotal`).

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(min(to_decimal(amount), to_decimal(subtotal)))


class PercentageDiscountStrategy(DiscountStrategy):
    """Classe `PercentageDiscountStrategy` che rappresenta e gestisce percentuale sconto strategia (del modulo Preventivi e Conferme).
    """
    def calculate_savings(self, amount: float, subtotal: float) -> float:
        """Calcola savings (`calculate_savings`) di `PercentageDiscountStrategy`.

        Args:
            amount (float): Importo monetario espresso in Euro.
            subtotal (float): Parametro relativo a subtotal (`subtotal`).

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        sub_dec = to_decimal(subtotal)
        pct_dec = to_decimal(amount) / Decimal("100")
        return round_currency(min(sub_dec, sub_dec * pct_dec))


class DiscountStrategyFactory:
    """Factory `DiscountStrategyFactory` per l'istanziazione e risoluzione di sconto strategia factory (del modulo Preventivi e Conferme).
    """

    @classmethod
    def get_strategy(cls, discount_type) -> DiscountStrategy:
        """Recupera e restituisce strategia (`get_strategy`) di `DiscountStrategyFactory`.

        Args:
            discount_type: Parametro relativo a sconto tipo (`discount_type`).

        Returns:
            DiscountStrategy: Istanza di `DiscountStrategy` risultante dall'esecuzione.
        """
        from features.quotes.domain.enums import DiscountType
        val = discount_type.value if hasattr(discount_type, "value") else str(discount_type)
        if val == DiscountType.NONE.value:
            return NoDiscountStrategy()
        elif val == DiscountType.FIXED.value:
            return FixedDiscountStrategy()
        elif val == DiscountType.PERCENTAGE.value:
            return PercentageDiscountStrategy()
        return NoDiscountStrategy()
