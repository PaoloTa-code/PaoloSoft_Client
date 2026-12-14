"""Modulo `features/quotes/domain/line_items.py` dedicato a riga elementi (del modulo Preventivi e Conferme)."""
from core.exceptions import LineItemValidationError
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
import re
from typing import Any, Optional
from features.quotes.domain.enums import PricingLogic, RateType
from features.quotes.domain.money import to_decimal
from features.quotes.domain.value_objects import (
    CityTaxPolicy,
    Discount,
    StayPeriod,
    PartyComposition,
    round_currency,
)


def normalize_daily_prices(raw: Any) -> tuple[tuple[str, float], ...]:
    """Normalizza e valida una sequenza di tariffe giornaliere `(YYYY-MM-DD, eur)` (`normalize_daily_prices`).

    Accetta coppie `(day, price)`, dizionari `{"day": ..., "price": ...}` oppure mappe `{day: price}`.
    Le voci vengono ordinate cronologicamente per data ISO e gli importi vengono arrotondati al centesimo.

    Args:
        raw (Any): Input grezzo delle tariffe per notte.

    Returns:
        tuple[tuple[str, float], ...]: Tupla ordinata di coppie `(iso_day, price_eur)`.

    Raises:
        LineItemValidationError: Se una tariffa giornaliera risulta negativa.
    """
    if not raw:
        return ()
    entries: dict[str, float] = {}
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
            price_val = float(price_raw)
        except (TypeError, ValueError):
            continue
        if price_val < 0.0:
            raise LineItemValidationError(f"Room daily price cannot be negative for day {day_s}.")
        entries[day_s] = round_currency(price_val)
    return tuple(sorted(entries.items(), key=lambda pair: pair[0]))


class DocumentComponent(ABC):
    """Componente grafico PyQt6 `DocumentComponent` dedicato a documento componente (del modulo Preventivi e Conferme).
    """

    __slots__ = ()

    @property
    @abstractmethod
    def component_title(self) -> str:
        """Esegue l'operazione di componente titolo (`component_title`) di `DocumentComponent`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @property
    @abstractmethod
    def component_description(self) -> str:
        """Esegue l'operazione di componente descrizione (`component_description`) di `DocumentComponent`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """


class BillableLineItem(DocumentComponent, ABC):
    """Classe `BillableLineItem` che rappresenta e gestisce billable riga elemento (del modulo Preventivi e Conferme).
    """

    __slots__ = ()

    @property
    def is_priced(self) -> bool:
        """Verifica la condizione relativa a priced (`is_priced`) di `BillableLineItem`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return True

    @abstractmethod
    def calculate_line_total(
        self, stay: StayPeriod, party: Optional[PartyComposition] = None
    ) -> float:
        """Calcola riga totale (`calculate_line_total`) di `BillableLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (Optional[PartyComposition]): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """


class AbstractSupplement(BillableLineItem, ABC):
    """Classe `AbstractSupplement` che rappresenta e gestisce abstract supplemento (del modulo Preventivi e Conferme).
    """

    __slots__ = ()

    @property
    @abstractmethod
    def item_name(self) -> str:
        """Esegue l'operazione di elemento nome (`item_name`) di `AbstractSupplement`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @property
    @abstractmethod
    def item_description(self) -> str:
        """Esegue l'operazione di elemento descrizione (`item_description`) di `AbstractSupplement`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @property
    def component_title(self) -> str:
        """Esegue l'operazione di componente titolo (`component_title`) di `AbstractSupplement`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.item_name

    @property
    def component_description(self) -> str:
        """Esegue l'operazione di componente descrizione (`component_description`) di `AbstractSupplement`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.item_description

    @abstractmethod
    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `AbstractSupplement`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """

    def calculate_line_total(
        self, stay: StayPeriod, party: Optional[PartyComposition] = None
    ) -> float:
        """Calcola riga totale (`calculate_line_total`) di `AbstractSupplement`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (Optional[PartyComposition]): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if not self.is_priced:
            return 0.0
        effective_party = party if party is not None else PartyComposition(1, 0, 0)
        return self.calculate_total(stay, effective_party)

    @classmethod
    def create(
        cls,
        supplement_id: Optional[int],
        quantity: int,
        default_price: float,
        pricing_logic: PricingLogic,
        snapshot_supplement_name: str,
        snapshot_supplement_description: str = "",
        *,
        pms_product_id: Optional[str] = None,
        pms_charge_category_id: Optional[str] = None,
        pms_charge_category_name: str = "",
        pms_vat_id: Optional[str] = None,
        pms_vat_rate: Optional[float] = None,
        pms_description: str = "",
        send_to_pms: bool = False,
        target_room_index: Optional[int] = None,
        duration_units: Optional[int] = None,
        is_name_custom: bool = False,
    ) -> "SupplementLineItem":
        """Esegue l'operazione di creazione (`create`) di `AbstractSupplement`.

        Args:
            supplement_id (Optional[int]): Identificativo univoco relativo a supplemento (`supplement_id`).
            quantity (int): Parametro relativo a quantità (`quantity`).
            default_price (float): Importo o valore economico per predefinito prezzo (`default_price`).
            pricing_logic (PricingLogic): Parametro relativo a tariffazione logica di calcolo (`pricing_logic`).
            snapshot_supplement_name (str): Stringa o testo per snapshot supplemento nome (`snapshot_supplement_name`).
            snapshot_supplement_description (str): Parametro relativo a snapshot supplemento descrizione (`snapshot_supplement_description`).
            pms_product_id (Optional[str]): Identificativo eventuale dell'articolo POS su TeamSystem.
            pms_charge_category_id (Optional[str]): Identificativo reparto/categoria addebito su TeamSystem.
            pms_charge_category_name (str): Nome reparto PMS.
            pms_vat_id (Optional[str]): Identificativo aliquota IVA TeamSystem.
            pms_vat_rate (Optional[float]): Aliquota percentuale IVA associata.
            pms_description (str): Descrizione specifica da inviare sul conto PMS.
            send_to_pms (bool): Se `True`, l'addebito viene inserito automaticamente sul conto PMS.
            target_room_index (Optional[int]): Indice 0-based camera target o `None` per conto `MAIN`.
            duration_units (Optional[int]): Eventuale numero esplicito di notti o giorni (`>= 1`) che sostituisce
                la durata intera del soggiorno per logiche `PER_NIGHT`/`PER_DAY` (anche per persona).
            is_name_custom (bool): Se `True`, il nome del supplemento è stato personalizzato manualmente e non
                viene sovrascritto al cambio lingua del documento.

        Returns:
            'SupplementLineItem': Istanza di `'SupplementLineItem'` risultante dall'esecuzione.

        Raises:
            LineItemValidationError: Se si verifica una condizione di errore gestita da `LineItemValidationError`.
        """
        subclass_map: dict[PricingLogic, type[SupplementLineItem]] = {
            PricingLogic.PER_STAY: PerStaySupplementLineItem,
            PricingLogic.PER_NIGHT: PerNightSupplementLineItem,
            PricingLogic.PER_DAY: PerDaySupplementLineItem,
            PricingLogic.PER_PERSON: PerPersonSupplementLineItem,
            PricingLogic.PER_PERSON_PER_NIGHT: PerPersonPerNightSupplementLineItem,
            PricingLogic.PER_PERSON_PER_DAY: PerPersonPerDaySupplementLineItem,
            PricingLogic.PER_UNIT: PerUnitSupplementLineItem,
        }
        if pricing_logic not in subclass_map:
            raise LineItemValidationError(f"Unsupported supplement pricing logic: {pricing_logic}")
        target_cls = subclass_map[pricing_logic]
        return target_cls(
            supplement_id=supplement_id,
            quantity=quantity,
            default_price=default_price,
            pricing_logic=pricing_logic,
            snapshot_supplement_name=snapshot_supplement_name,
            snapshot_supplement_description=snapshot_supplement_description,
            pms_product_id=pms_product_id,
            pms_charge_category_id=pms_charge_category_id,
            pms_charge_category_name=pms_charge_category_name,
            pms_vat_id=pms_vat_id,
            pms_vat_rate=pms_vat_rate,
            pms_description=pms_description,
            send_to_pms=bool(send_to_pms),
            target_room_index=target_room_index,
            duration_units=duration_units,
            is_name_custom=bool(is_name_custom),
        )


class SupplementSectionTemplate(AbstractSupplement, ABC):
    """Classe `SupplementSectionTemplate` che rappresenta e gestisce supplemento sezione documento modello (template) (del modulo Preventivi e Conferme).
    """

    __slots__ = ()

    @property
    @abstractmethod
    def section_title(self) -> str:
        """Esegue l'operazione di sezione documento titolo (`section_title`) di `SupplementSectionTemplate`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @property
    @abstractmethod
    def section_content(self) -> str:
        """Esegue l'operazione di sezione documento contenuto (`section_content`) di `SupplementSectionTemplate`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @property
    def item_name(self) -> str:
        """Esegue l'operazione di elemento nome (`item_name`) di `SupplementSectionTemplate`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.section_title

    @property
    def item_description(self) -> str:
        """Esegue l'operazione di elemento descrizione (`item_description`) di `SupplementSectionTemplate`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.section_content


@dataclass(frozen=True, slots=True)
class RoomLineItem(BillableLineItem):
    """Classe `RoomLineItem` che rappresenta e gestisce camera riga elemento (del modulo Preventivi e Conferme).

    Attributes:
        room_type_id (Optional[int]): Identificativo univoco relativo a camera tipo (`room_type_id`).
        board_basis_id (Optional[int]): Identificativo univoco relativo a trattamento (`board_basis_id`).
        quantity (int): Parametro relativo a quantità (`quantity`).
        unit_price (float): Importo o valore economico per unitario prezzo (`unit_price`).
        rate_type (RateType): Parametro relativo a tariffa tipo (`rate_type`).
        snapshot_room_name (str): Stringa o testo per snapshot camera nome (`snapshot_room_name`).
        snapshot_room_description (str): Parametro relativo a snapshot camera descrizione (`snapshot_room_description`).
        snapshot_board_name (str): Stringa o testo per snapshot trattamento nome (`snapshot_board_name`).
        snapshot_board_description (str): Parametro relativo a snapshot trattamento descrizione (`snapshot_board_description`).
        occupancy (PartyComposition): Payload grezzo di occupazione estratto dal Cruscotto TeamSystem.
        custom_stay (Optional[StayPeriod]): Parametro relativo a personalizzato soggiorno (`custom_stay`).
        rate_plan_id (Optional[int]): Identificativo univoco relativo a tariffa piano tariffario (`rate_plan_id`).
    """
    room_type_id: Optional[int]
    board_basis_id: Optional[int]
    quantity: int
    unit_price: float
    rate_type: RateType
    snapshot_room_name: str
    snapshot_room_description: str
    snapshot_board_name: str
    snapshot_board_description: str
    occupancy: PartyComposition = field(
        default_factory=lambda: PartyComposition(2, 0, 0)
    )
    custom_stay: Optional[StayPeriod] = None
    rate_plan_id: Optional[int] = None
    snapshot_rate_plan_name: str = ""
    snapshot_rate_plan_conditions: str = ""
    stay_note: str = ""
    cleaning_note: str = ""
    meal_note: str = ""
    is_complimentary: bool = False
    daily_prices: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `RoomLineItem`.

        Raises:
            LineItemValidationError: Se si verifica una condizione di errore gestita da `LineItemValidationError`.
        """
        if self.quantity <= 0:
            raise LineItemValidationError("Room quantity must be at least 1.")
        if self.unit_price < 0.0:
            raise LineItemValidationError("Room unit price cannot be negative.")
        object.__setattr__(self, "daily_prices", normalize_daily_prices(self.daily_prices))

    @property
    def has_daily_prices(self) -> bool:
        """Indica se la riga camera dispone di tariffe esplicite notte per notte (`has_daily_prices`).

        Returns:
            bool: `True` se `daily_prices` è valorizzato e la camera non è omaggio.
        """
        return (not self.is_complimentary) and bool(self.daily_prices)

    @property
    def has_variable_daily_prices(self) -> bool:
        """Indica se la riga camera ha tariffe giornaliere diverse tra una notte e l'altra (`has_variable_daily_prices`).

        Returns:
            bool: `True` se non è omaggio e contiene almeno due tariffe distinte al centesimo.
        """
        if self.is_complimentary or len(self.daily_prices) < 2:
            return False
        return len({int(round(p * 100)) for _, p in self.daily_prices}) > 1

    @property
    def daily_prices_unit_total(self) -> float:
        """Calcola il totale per singola camera come somma esatta delle tariffe giornaliere (`daily_prices_unit_total`).

        Returns:
            float: Somma arrotondata al centesimo delle notti in `daily_prices` (`0.0` se assenti o omaggio).
        """
        if self.is_complimentary or not self.daily_prices:
            return 0.0
        return round_currency(
            sum((to_decimal(p) for _, p in self.daily_prices), Decimal("0"))
        )

    @property
    def component_title(self) -> str:
        """Esegue l'operazione di componente titolo (`component_title`) di `RoomLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_room_name

    @property
    def component_description(self) -> str:
        """Esegue l'operazione di componente descrizione (`component_description`) di `RoomLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_room_description

    @property
    def total_guests(self) -> int:
        """Esegue l'operazione di totale ospiti (`total_guests`) di `RoomLineItem`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return self.occupancy.total_guests

    def get_effective_stay(self, doc_stay: StayPeriod) -> StayPeriod:
        """Recupera e restituisce effettivo soggiorno (`get_effective_stay`) di `RoomLineItem`.

        Args:
            doc_stay (StayPeriod): Parametro relativo a documento soggiorno (`doc_stay`).

        Returns:
            StayPeriod: Istanza di `StayPeriod` risultante dall'esecuzione.
        """
        if self.custom_stay is not None:
            return self.custom_stay
        return doc_stay

    def calculate_total(self, stay: StayPeriod) -> float:
        """Calcola totale (`calculate_total`) di `RoomLineItem`.

        Quando sono presenti `daily_prices` esplicite, somma le tariffe esatte di ogni singola notte
        e moltiplica per `quantity` evitando qualsiasi media giornaliera fittizia.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if self.is_complimentary:
            return 0.0
        if self.daily_prices:
            per_room = sum((to_decimal(p) for _, p in self.daily_prices), Decimal("0"))
            return round_currency(per_room * self.quantity)
        from features.quotes.domain.pricing import RoomPricingStrategyFactory

        effective_stay = self.get_effective_stay(stay)
        strategy = RoomPricingStrategyFactory.get_strategy(self.rate_type)
        return round_currency(
            strategy.calculate_total(self.unit_price, self.quantity, effective_stay)
        )

    def calculate_line_total(
        self, stay: StayPeriod, party: Optional[PartyComposition] = None
    ) -> float:
        """Calcola riga totale (`calculate_line_total`) di `RoomLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (Optional[PartyComposition]): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return self.calculate_total(stay)

    def calculate_city_tax_person_nights(
        self, stay: StayPeriod, policy: CityTaxPolicy
    ) -> int:
        """Calcola il numero di persone-notte tassabili per questa riga camera (`calculate_city_tax_person_nights`).

        Args:
            stay (StayPeriod): Periodo soggiorno del documento di riferimento.
            policy (CityTaxPolicy): Regole comunali della Tassa di Soggiorno.

        Returns:
            int: Prodotto `quantity * ospiti_imponibili * notti_imponibili`.
        """
        eff_stay = self.get_effective_stay(stay)
        tax_nights = policy.taxable_nights(eff_stay.nights)
        tax_guests = policy.taxable_guests(self.occupancy)
        return max(0, int(self.quantity)) * tax_guests * tax_nights

    def calculate_city_tax(
        self, stay: StayPeriod, policy: CityTaxPolicy
    ) -> float:
        """Calcola l'importo esatto della Tassa di Soggiorno per questa riga camera (`calculate_city_tax`).

        Args:
            stay (StayPeriod): Periodo soggiorno del documento di riferimento.
            policy (CityTaxPolicy): Regole comunali della Tassa di Soggiorno.

        Returns:
            float: Importo Tassa di Soggiorno in Euro arrotondato al centesimo.
        """
        person_nights = self.calculate_city_tax_person_nights(stay, policy)
        if person_nights <= 0 or policy.rate_per_person_night <= 0.0:
            return 0.0
        return round_currency(to_decimal(policy.rate_per_person_night) * Decimal(person_nights))


@dataclass(frozen=True, slots=True)
class SupplementLineItem(AbstractSupplement, ABC):
    """Classe `SupplementLineItem` che rappresenta e gestisce supplemento riga elemento (del modulo Preventivi e Conferme).

    Attributes:
        supplement_id (Optional[int]): Identificativo univoco relativo a supplemento (`supplement_id`).
        quantity (int): Parametro relativo a quantità (`quantity`).
        default_price (float): Importo o valore economico per predefinito prezzo (`default_price`).
        pricing_logic (PricingLogic): Parametro relativo a tariffazione logica di calcolo (`pricing_logic`).
        snapshot_supplement_name (str): Stringa o testo per snapshot supplemento nome (`snapshot_supplement_name`).
        snapshot_supplement_description (str): Parametro relativo a snapshot supplemento descrizione (`snapshot_supplement_description`).
    """
    supplement_id: Optional[int]
    quantity: int
    default_price: float
    pricing_logic: PricingLogic
    snapshot_supplement_name: str
    snapshot_supplement_description: str = ""
    pms_product_id: Optional[str] = None
    pms_charge_category_id: Optional[str] = None
    pms_charge_category_name: str = ""
    pms_vat_id: Optional[str] = None
    pms_vat_rate: Optional[float] = None
    pms_description: str = ""
    send_to_pms: bool = False
    target_room_index: Optional[int] = None
    duration_units: Optional[int] = None
    is_name_custom: bool = False

    @property
    def uses_duration_units(self) -> bool:
        """Indica se la logica di tariffazione dipende dal numero di notti o giorni (`uses_duration_units`).

        Returns:
            bool: `True` per `PER_NIGHT`, `PER_DAY`, `PER_PERSON_PER_NIGHT`, `PER_PERSON_PER_DAY`.
        """
        return self.pricing_logic in (
            PricingLogic.PER_NIGHT,
            PricingLogic.PER_DAY,
            PricingLogic.PER_PERSON_PER_NIGHT,
            PricingLogic.PER_PERSON_PER_DAY,
        )

    def effective_duration_units(self, stay: StayPeriod) -> int:
        """Restituisce il moltiplicatore effettivo di notti o giorni per il supplemento (`effective_duration_units`).

        Se `duration_units` è valorizzato esplicitamente (es. `3` notti di garage su un soggiorno di `4` notti),
        sostituisce la durata completa del soggiorno; se `None`, eredita `stay.nights` (notte) o `stay.nights + 1` (giorno).

        Args:
            stay (StayPeriod): Periodo del soggiorno di riferimento.

        Returns:
            int: Numero effettivo di notti/giorni applicato (`1` per logiche non giornaliere).
        """
        nights = max(1, int(stay.nights or 1))
        if self.pricing_logic in (PricingLogic.PER_NIGHT, PricingLogic.PER_PERSON_PER_NIGHT):
            return max(1, int(self.duration_units)) if self.duration_units is not None else nights
        if self.pricing_logic in (PricingLogic.PER_DAY, PricingLogic.PER_PERSON_PER_DAY):
            return max(1, int(self.duration_units)) if self.duration_units is not None else (nights + 1)
        return 1

    def calculate_effective_pms_quantity(self, stay: StayPeriod, party: PartyComposition) -> int:
        """Restituisce la quantità intera aggregata equivalente per il conto PMS (`calculate_effective_pms_quantity`).

        Garantisce che `round_currency(unit_price * effective_qty) == calculate_total(stay, party)`.

        Args:
            stay (StayPeriod): Periodo del soggiorno.
            party (PartyComposition): Composizione ospiti.

        Returns:
            int: Quantità moltiplicata per notti/giorni effettivi e ospiti in base a `pricing_logic`.
        """
        q = max(1, int(self.quantity or 1))
        dur = self.effective_duration_units(stay)
        guests = max(1, int(party.total_guests or 1))
        if self.pricing_logic in (PricingLogic.PER_NIGHT, PricingLogic.PER_DAY):
            return q * dur
        if self.pricing_logic == PricingLogic.PER_PERSON:
            return q * guests
        if self.pricing_logic in (PricingLogic.PER_PERSON_PER_NIGHT, PricingLogic.PER_PERSON_PER_DAY):
            return q * guests * dur
        return q

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `SupplementLineItem`.

        Raises:
            LineItemValidationError: Se si verifica una condizione di errore gestita da `LineItemValidationError`.
        """
        if self.quantity <= 0:
            raise LineItemValidationError("Supplement quantity must be at least 1.")
        if self.default_price < 0.0:
            raise LineItemValidationError("Supplement unit price cannot be negative.")
        if self.duration_units is not None:
            try:
                dur = int(self.duration_units)
            except (TypeError, ValueError) as exc:
                raise LineItemValidationError("Supplement duration units must be a positive integer.") from exc
            if dur <= 0:
                raise LineItemValidationError("Supplement duration units must be at least 1.")
            object.__setattr__(self, "duration_units", dur)
        object.__setattr__(self, "is_name_custom", bool(self.is_name_custom))

    @property
    def item_name(self) -> str:
        """Esegue l'operazione di elemento nome (`item_name`) di `SupplementLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_supplement_name

    @property
    def item_description(self) -> str:
        """Esegue l'operazione di elemento descrizione (`item_description`) di `SupplementLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_supplement_description

    @abstractmethod
    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `SupplementLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """


@dataclass(frozen=True, slots=True)
class PerStaySupplementLineItem(SupplementLineItem):
    """Classe `PerStaySupplementLineItem` che rappresenta e gestisce per soggiorno supplemento riga elemento (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `PerStaySupplementLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(self.default_price) * self.quantity)


@dataclass(frozen=True, slots=True)
class PerNightSupplementLineItem(SupplementLineItem):
    """Classe `PerNightSupplementLineItem` che rappresenta e gestisce per notte supplemento riga elemento (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `PerNightSupplementLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(
            to_decimal(self.default_price) * self.quantity * self.effective_duration_units(stay)
        )


@dataclass(frozen=True, slots=True)
class PerDaySupplementLineItem(SupplementLineItem):
    """Classe `PerDaySupplementLineItem` che rappresenta e gestisce per giorno supplemento riga elemento (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `PerDaySupplementLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(
            to_decimal(self.default_price) * self.quantity * self.effective_duration_units(stay)
        )


@dataclass(frozen=True, slots=True)
class PerPersonSupplementLineItem(SupplementLineItem):
    """Classe `PerPersonSupplementLineItem` che rappresenta e gestisce per person supplemento riga elemento (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `PerPersonSupplementLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(self.default_price) * self.quantity * party.total_guests)


@dataclass(frozen=True, slots=True)
class PerPersonPerNightSupplementLineItem(SupplementLineItem):
    """Classe `PerPersonPerNightSupplementLineItem` per supplementi calcolati a persona, a notte."""

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale moltiplicando prezzo, quantità, ospiti e notti (`calculate_total`).

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` del soggiorno.
            party (PartyComposition): Composizione ospiti.

        Returns:
            float: Importo totale calcolato.
        """
        return round_currency(
            to_decimal(self.default_price)
            * self.quantity
            * max(1, party.total_guests)
            * self.effective_duration_units(stay)
        )


@dataclass(frozen=True, slots=True)
class PerPersonPerDaySupplementLineItem(SupplementLineItem):
    """Classe `PerPersonPerDaySupplementLineItem` per supplementi calcolati a persona, al giorno."""

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale moltiplicando prezzo, quantità, ospiti e giorni effettivi (`calculate_total`).

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` del soggiorno.
            party (PartyComposition): Composizione ospiti.

        Returns:
            float: Importo totale calcolato.
        """
        return round_currency(
            to_decimal(self.default_price)
            * self.quantity
            * max(1, party.total_guests)
            * self.effective_duration_units(stay)
        )


@dataclass(frozen=True, slots=True)
class PerUnitSupplementLineItem(SupplementLineItem):
    """Classe `PerUnitSupplementLineItem` che rappresenta e gestisce per unitario supplemento riga elemento (del modulo Preventivi e Conferme).
    """

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `PerUnitSupplementLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(to_decimal(self.default_price) * self.quantity)


@dataclass(frozen=True, slots=True)
class SectionLineItem(SupplementSectionTemplate):
    """Classe `SectionLineItem` che rappresenta e gestisce sezione documento riga elemento (del modulo Preventivi e Conferme).

    Attributes:
        section_id (Optional[int]): Identificativo univoco relativo a sezione documento (`section_id`).
        display_order (int): Parametro relativo a visualizzazione ordine (`display_order`).
        snapshot_title (str): Stringa o testo per snapshot titolo (`snapshot_title`).
        snapshot_content (str): Parametro relativo a snapshot contenuto (`snapshot_content`).
        internal_name (str): Stringa o testo per interno nome (`internal_name`).
        default_price (float): Importo o valore economico per predefinito prezzo (`default_price`).
        pricing_logic (PricingLogic): Parametro relativo a tariffazione logica di calcolo (`pricing_logic`).
        quantity (int): Parametro relativo a quantità (`quantity`).
        is_modified (bool): Flag booleano che indica se la sezione è stata modificata manualmente rispetto al modello originale.
    """

    section_id: Optional[int]
    display_order: int
    snapshot_title: str
    snapshot_content: str
    internal_name: str = ""
    default_price: float = 0.0
    pricing_logic: PricingLogic = PricingLogic.PER_STAY
    quantity: int = 1
    is_modified: bool = False

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `SectionLineItem`.

        Raises:
            LineItemValidationError: Se si verifica una condizione di errore gestita da `LineItemValidationError`.
        """
        if self.quantity <= 0:
            raise LineItemValidationError("Section quantity must be at least 1.")
        if self.default_price < 0.0:
            raise LineItemValidationError("Section price cannot be negative.")

    @property
    def is_priced(self) -> bool:
        """Verifica la condizione relativa a priced (`is_priced`) di `SectionLineItem`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.default_price > 0.0

    @property
    def section_title(self) -> str:
        """Esegue l'operazione di sezione documento titolo (`section_title`) di `SectionLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_title

    @property
    def section_content(self) -> str:
        """Esegue l'operazione di sezione documento contenuto (`section_content`) di `SectionLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_content

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale (`calculate_total`) di `SectionLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (PartyComposition): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if not self.is_priced:
            return 0.0
        from features.quotes.domain.pricing import SupplementPricingStrategyFactory

        strategy = SupplementPricingStrategyFactory.get_strategy(self.pricing_logic)
        return round_currency(strategy.calculate_total(self.default_price, self.quantity, stay, party))


_HHMM_RE = re.compile(r"^\s*(\d{1,2})[:.](\d{2})(?::\d{2})?\s*$")
_SLOT_RANGE_RE = re.compile(
    r"(?:dalle\s+|from\s+)?(\d{1,2})[:.](\d{2})\s*(?:-|–|—|/|alle|to|a)\s*(\d{1,2})[:.](\d{2})",
    re.IGNORECASE,
)


def normalize_hhmm_time(raw: str) -> str:
    """Normalizza una stringa oraria nel formato canonico `HH:MM` (`normalize_hhmm_time`).

    Args:
        raw (str): Orario grezzo (es. `'9:00'`, `'09.30'`, `'18:00:00'`).

    Returns:
        str: Orario normalizzato `'HH:MM'` oppure stringa vuota se non valido.
    """
    m = _HHMM_RE.match(str(raw or ""))
    if not m:
        return ""
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh == 24 and mm == 0:
        return "23:59"
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return f"{hh:02d}:{mm:02d}"
    return ""


def infer_meeting_time_range(
    duration_slot: str = "",
    start_time: str = "",
    end_time: str = "",
) -> tuple[str, str]:
    """Determina la fascia oraria `(from_hhmm, to_hhmm)` valida per una sala meeting (`infer_meeting_time_range`).

    Replica la normalizzazione di TeamSystem Hospitality PMS (`00:00` → `00:00` convertito in
    `00:00` → `23:59`, vincolo stretto `from < to`) con deduzione intelligente da `duration_slot`
    quando gli orari espliciti non sono valorizzati.

    Args:
        duration_slot (str): Descrizione fascia oraria del documento (es. `'Half Day Mattina (4 ore)'`).
        start_time (str): Eventuale ora di inizio esplicita `'HH:MM'`.
        end_time (str): Eventuale ora di fine esplicita `'HH:MM'`.

    Returns:
        tuple[str, str]: Coppia `(start_hhmm, end_hhmm)` garantita valida con `start < end`.
    """
    s_norm = normalize_hhmm_time(start_time)
    e_norm = normalize_hhmm_time(end_time)
    if s_norm and e_norm:
        if s_norm == "00:00" and e_norm == "00:00":
            return "00:00", "23:59"
        if s_norm < e_norm:
            return s_norm, e_norm

    slot_txt = str(duration_slot or "").strip()
    if slot_txt:
        m_rng = _SLOT_RANGE_RE.search(slot_txt)
        if m_rng:
            cand_s = normalize_hhmm_time(f"{m_rng.group(1)}:{m_rng.group(2)}")
            cand_e = normalize_hhmm_time(f"{m_rng.group(3)}:{m_rng.group(4)}")
            if cand_s and cand_e:
                if cand_s == "00:00" and cand_e == "00:00":
                    return "00:00", "23:59"
                if cand_s < cand_e:
                    return cand_s, cand_e

        low = slot_txt.lower()
        if any(tok in low for tok in ("pomerig", "afternoon", " pm")):
            return "14:00", "18:00"
        if any(tok in low for tok in ("mattin", "morning", " am")):
            return "09:00", "13:00"
        if any(tok in low for tok in ("seral", "sera", "evening", "cena", "dinner")):
            return "18:00", "23:00"
        if any(tok in low for tok in ("half day", "mezza giornata", "4 ore", "4h")):
            return "09:00", "13:00"
        if any(tok in low for tok in ("24h", "intera", "tutto il giorno", "full day", "8 ore", "giornata")):
            return "09:00", "18:00"

    return "09:00", "18:00"


@dataclass(frozen=True, slots=True)
class MeetingRoomLineItem(BillableLineItem):
    """Classe `MeetingRoomLineItem` che rappresenta e gestisce sala meeting camera riga elemento (del modulo Preventivi e Conferme).

    Attributes:
        meeting_room_id (Optional[int]): Identificativo univoco relativo a sala meeting camera (`meeting_room_id`).
        quantity (int): Parametro relativo a quantità (`quantity`).
        net_rate (float): Importo o valore economico per netto tariffa (`net_rate`).
        vat_percentage (float): Parametro relativo a aliquota IVA percentuale (`vat_percentage`).
        snapshot_meeting_room_name (str): Stringa o testo per snapshot sala meeting camera nome (`snapshot_meeting_room_name`).
        duration_slot (str): Parametro relativo a duration slot orario (`duration_slot`).
        layout (str): Parametro relativo a allestimento / layout (`layout`).
        occupancy_details (str): Parametro relativo a occupazione dettagli (`occupancy_details`).
        meeting_date (Optional[date]): Data di inizio prenotazione della sala meeting.
        snapshot_meeting_room_description (str): Parametro relativo a snapshot sala meeting camera descrizione (`snapshot_meeting_room_description`).
        max_occupancy (int): Parametro relativo a massimo occupazione (`max_occupancy`).
        meeting_end_date (Optional[date]): Data di fine opzionale per sale prenotate su più giorni (default uguale a `meeting_date`).
        start_time (str): Orario di inizio opzionale (`HH:MM`) per la risorsa oraria PMS.
        end_time (str): Orario di fine opzionale (`HH:MM`) per la risorsa oraria PMS.
        stay_note (str): Nota soggiorno / check-in (`CHECKIN`) specifica della sala meeting sul PMS.
        cleaning_note (str): Nota pulizie / allestimento (`HOUSEKEEPING`) specifica della sala meeting sul PMS.
        meal_note (str): Nota ristorazione / coffee break (`RESTAURANT`) specifica della sala meeting sul PMS.
        pms_resource_type_id (Optional[str]): ID tipologia risorsa oraria TeamSystem (`ResourceType.id`).
        pms_resource_id (Optional[str]): ID sala fisica TeamSystem (`Resource.id`).
        pms_resource_code (str): Codice/nome sala fisica TeamSystem (es. `'Sala Julia Sala'`).
        pms_layout_id (Optional[str]): ID opzionale allestimento configurato su TeamSystem (`ResourceLayout.id`).
    """
    meeting_room_id: Optional[int]
    quantity: int
    net_rate: float
    vat_percentage: float
    snapshot_meeting_room_name: str
    duration_slot: str
    layout: str
    occupancy_details: str
    meeting_date: Optional[date] = None
    snapshot_meeting_room_description: str = ""
    max_occupancy: int = 0
    pms_product_id: Optional[str] = None
    pms_charge_category_id: Optional[str] = None
    pms_charge_category_name: str = ""
    pms_vat_id: Optional[str] = None
    pms_description: str = ""
    send_to_pms: bool = False
    meeting_end_date: Optional[date] = None
    start_time: str = ""
    end_time: str = ""
    stay_note: str = ""
    cleaning_note: str = ""
    meal_note: str = ""
    pms_resource_type_id: Optional[str] = None
    pms_resource_id: Optional[str] = None
    pms_resource_code: str = ""
    pms_layout_id: Optional[str] = None

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `MeetingRoomLineItem`.

        Raises:
            LineItemValidationError: Se si verifica una condizione di errore gestita da `LineItemValidationError`.
        """
        if self.quantity <= 0:
            raise LineItemValidationError("Meeting room quantity must be at least 1.")
        if self.net_rate < 0.0:
            raise LineItemValidationError("Meeting room net rate cannot be negative.")
        if self.vat_percentage < 0.0:
            raise LineItemValidationError("Meeting room VAT percentage cannot be negative.")
        if self.max_occupancy < 0:
            raise LineItemValidationError("Meeting room max occupancy cannot be negative.")
        if (
            self.meeting_date is not None
            and self.meeting_end_date is not None
            and self.meeting_end_date < self.meeting_date
        ):
            raise LineItemValidationError("Meeting room end date cannot be before start date.")

    @property
    def effective_end_date(self) -> Optional[date]:
        """Restituisce la data di fine effettiva della prenotazione sala (`effective_end_date`).

        Returns:
            Optional[date]: `meeting_end_date` se valorizzata, altrimenti `meeting_date`.
        """
        return self.meeting_end_date or self.meeting_date

    @property
    def duration_days(self) -> int:
        """Restituisce il numero di giorni inclusivi coperti dalla sala meeting (`duration_days`).

        Returns:
            int: Numero di giornate (`>= 1`), calcolato come `(end - start).days + 1`.
        """
        if self.meeting_date is None:
            return 1
        end_d = self.effective_end_date or self.meeting_date
        return max(1, (end_d - self.meeting_date).days + 1)

    @property
    def effective_time_range(self) -> tuple[str, str]:
        """Restituisce la fascia oraria effettiva `(start_hhmm, end_hhmm)` della sala (`effective_time_range`).

        Returns:
            tuple[str, str]: Fascia oraria validata `'HH:MM'` per l'invio a TeamSystem PMS.
        """
        return infer_meeting_time_range(self.duration_slot, self.start_time, self.end_time)

    @property
    def component_title(self) -> str:
        """Esegue l'operazione di componente titolo (`component_title`) di `MeetingRoomLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_meeting_room_name

    @property
    def component_description(self) -> str:
        """Esegue l'operazione di componente descrizione (`component_description`) di `MeetingRoomLineItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.snapshot_meeting_room_description

    @property
    def unit_vat_amount(self) -> float:
        """Esegue l'operazione di unitario aliquota IVA importo (`unit_vat_amount`) di `MeetingRoomLineItem`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        from decimal import Decimal
        from features.quotes.domain.money import to_decimal

        return round_currency(
            to_decimal(self.net_rate) * (to_decimal(self.vat_percentage) / Decimal("100"))
        )

    @property
    def unit_gross_rate(self) -> float:
        """Esegue l'operazione di unitario lordo tariffa (`unit_gross_rate`) di `MeetingRoomLineItem`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        from decimal import Decimal
        from features.quotes.domain.money import to_decimal

        net_dec = to_decimal(self.net_rate)
        vat_mult = Decimal("1") + (to_decimal(self.vat_percentage) / Decimal("100"))
        return round_currency(net_dec * vat_mult)

    def calculate_total(self) -> float:
        """Calcola totale (`calculate_total`) di `MeetingRoomLineItem`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        from decimal import Decimal
        from features.quotes.domain.money import to_decimal

        net_dec = to_decimal(self.net_rate)
        vat_mult = Decimal("1") + (to_decimal(self.vat_percentage) / Decimal("100"))
        return round_currency(net_dec * vat_mult * self.quantity)

    def calculate_line_total(
        self, stay: StayPeriod, party: Optional[PartyComposition] = None
    ) -> float:
        """Calcola riga totale (`calculate_line_total`) di `MeetingRoomLineItem`.

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.
            party (Optional[PartyComposition]): Oggetto `PartyComposition` con il conteggio di adulti, bambini e neonati.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return self.calculate_total()


@dataclass
class GroupSeriesItem:
    """Rappresenta un singolo gruppo (partenza/slot) all'interno di una Serie di Gruppi (`GroupSeriesItem`).

    Attributes:
        group_id (Optional[int]): Chiave primaria persistita su `document_groups` (o `None` se non ancora salvato).
        display_order (int): Posizione ordinata del gruppo nella serie (0-based).
        label (str): Etichetta o codice identificativo del gruppo (es. `'Gruppo 1'`, `'TOUR-04'`).
        stay_period (StayPeriod): Periodo di soggiorno predefinito del gruppo.
        rooms (list[RoomLineItem]): Righe camera appartenenti a questo gruppo.
        supplements (list[SupplementLineItem]): Extra/supplementi specifici del gruppo.
        discount (Discount): Sconto opzionale applicato al sottototale del gruppo.
        notes (str): Note operative o commerciali specifiche del gruppo.
        pms_reservation_code (Optional[str]): Codice prenotazione TeamSystem PMS assegnato a questo gruppo.
        pms_inserted_at (Optional[datetime]): Timestamp UTC di inserimento di questo gruppo nel PMS.
        pms_insertion_notes (Optional[str]): Note di esito dell'inserimento PMS del gruppo.
    """

    group_id: Optional[int] = None
    display_order: int = 0
    label: str = ""
    stay_period: StayPeriod = field(
        default_factory=lambda: StayPeriod(date.today(), date.today() + timedelta(days=1))
    )
    rooms: list[RoomLineItem] = field(default_factory=list)
    supplements: list[SupplementLineItem] = field(default_factory=list)
    discount: Discount = field(default_factory=Discount)
    notes: str = ""
    pms_reservation_code: Optional[str] = None
    pms_inserted_at: Optional[datetime] = None
    pms_insertion_notes: Optional[str] = None

    @property
    def effective_stay(self) -> StayPeriod:
        """Restituisce l'intervallo complessivo coperto dalle camere del gruppo (`effective_stay`).

        Returns:
            StayPeriod: Periodo dal primo check-in all'ultimo check-out del gruppo.
        """
        if not self.rooms:
            return self.stay_period
        stays = [r.get_effective_stay(self.stay_period) for r in self.rooms]
        min_in = min(s.check_in for s in stays)
        max_out = max(s.check_out for s in stays)
        if max_out <= min_in:
            return self.stay_period
        return StayPeriod(min_in, max_out)

    @property
    def effective_supplement_stay(self) -> StayPeriod:
        """Restituisce il soggiorno effettivo per il calcolo dei supplementi del gruppo (`effective_supplement_stay`).

        Returns:
            StayPeriod: Periodo equivalente alle notti occupate dalle camere del gruppo.
        """
        if not self.rooms or not any(r.custom_stay is not None for r in self.rooms):
            return self.stay_period
        occupied_nights: set[date] = set()
        for room in self.rooms:
            rs = room.get_effective_stay(self.stay_period)
            for offset in range(rs.nights):
                occupied_nights.add(rs.check_in + timedelta(days=offset))
        if not occupied_nights:
            return self.stay_period
        active_nights = len(occupied_nights)
        if active_nights == self.stay_period.nights:
            return self.stay_period
        base_in = self.stay_period.check_in
        return StayPeriod(base_in, base_in + timedelta(days=active_nights))

    @property
    def total_rooms_count(self) -> int:
        """Restituisce il numero complessivo di camere del gruppo (`total_rooms_count`).

        Returns:
            int: Somma delle quantità di tutte le righe camera del gruppo.
        """
        return sum(max(0, int(r.quantity)) for r in self.rooms)

    @property
    def total_room_nights(self) -> int:
        """Restituisce il totale room-nights del gruppo (`total_room_nights`).

        Returns:
            int: Somma di `quantity * nights` su tutte le camere del gruppo.
        """
        return sum(
            max(0, int(r.quantity)) * r.get_effective_stay(self.stay_period).nights
            for r in self.rooms
        )

    @property
    def total_adults(self) -> int:
        """Restituisce il numero totale di adulti del gruppo (`total_adults`).

        Returns:
            int: Somma di `adults * quantity` sulle camere del gruppo.
        """
        return sum(r.occupancy.adults * r.quantity for r in self.rooms)

    @property
    def total_children(self) -> int:
        """Restituisce il numero totale di bambini del gruppo (`total_children`).

        Returns:
            int: Somma di `children * quantity` sulle camere del gruppo.
        """
        return sum(r.occupancy.children * r.quantity for r in self.rooms)

    @property
    def total_infants(self) -> int:
        """Restituisce il numero totale di neonati del gruppo (`total_infants`).

        Returns:
            int: Somma di `infants * quantity` sulle camere del gruppo.
        """
        return sum(r.occupancy.infants * r.quantity for r in self.rooms)

    @property
    def total_guests(self) -> int:
        """Restituisce il totale ospiti complessivo del gruppo (`total_guests`).

        Returns:
            int: Somma di adulti, bambini e neonati del gruppo.
        """
        return self.total_adults + self.total_children + self.total_infants

    @property
    def effective_party_composition(self) -> PartyComposition:
        """Restituisce la composizione ospiti aggregata del gruppo (`effective_party_composition`).

        Returns:
            PartyComposition: Composizione complessiva del gruppo.
        """
        return PartyComposition(
            adults=self.total_adults,
            children=self.total_children,
            infants=self.total_infants,
        )

    @property
    def rooms_subtotal(self) -> float:
        """Calcola il subtotale delle camere del gruppo in precisione Decimal (`rooms_subtotal`).

        Returns:
            float: Totale camere del gruppo arrotondato ai centesimi.
        """
        return round_currency(
            sum(
                (to_decimal(room.calculate_total(self.stay_period)) for room in self.rooms),
                Decimal("0"),
            )
        )

    @property
    def supplements_subtotal(self) -> float:
        """Calcola il subtotale dei supplementi specifici del gruppo (`supplements_subtotal`).

        Returns:
            float: Totale extra del gruppo arrotondato ai centesimi.
        """
        eff_stay = self.effective_supplement_stay
        eff_party = self.effective_party_composition
        return round_currency(
            sum(
                (
                    to_decimal(supp.calculate_total(eff_stay, eff_party))
                    for supp in self.supplements
                    if supp.is_priced
                ),
                Decimal("0"),
            )
        )

    @property
    def subtotal(self) -> float:
        """Calcola il subtotale lordo del gruppo prima dello sconto di gruppo (`subtotal`).

        Returns:
            float: Somma di `rooms_subtotal` e `supplements_subtotal`.
        """
        return round_currency(
            to_decimal(self.rooms_subtotal) + to_decimal(self.supplements_subtotal)
        )

    @property
    def discount_savings(self) -> float:
        """Calcola l'importo di sconto applicato a questo gruppo (`discount_savings`).

        Returns:
            float: Risparmio dello sconto di gruppo arrotondato ai centesimi.
        """
        return round_currency(self.discount.calculate_savings(self.subtotal))

    @property
    def group_total(self) -> float:
        """Calcola il sottototale netto finale di questo gruppo (`group_total`).

        Returns:
            float: Sottototale del gruppo al netto dell'eventuale sconto di gruppo.
        """
        return round_currency(
            max(Decimal("0"), to_decimal(self.subtotal) - to_decimal(self.discount_savings))
        )

    @property
    def is_pms_inserted(self) -> bool:
        """Indica se questo gruppo della serie è già stato inserito su TeamSystem PMS (`is_pms_inserted`).

        Returns:
            bool: `True` se presente timestamp o codice prenotazione PMS.
        """
        return bool(self.pms_inserted_at is not None or (self.pms_reservation_code or "").strip())

    def calculate_city_tax_person_nights(self, policy: CityTaxPolicy) -> int:
        """Calcola il totale di persone-notte imponibili per tutte le camere del gruppo (`calculate_city_tax_person_nights`).

        Args:
            policy (CityTaxPolicy): Regole comunali della Tassa di Soggiorno.

        Returns:
            int: Somma di persone-notte tassabili del gruppo.
        """
        return sum(
            room.calculate_city_tax_person_nights(self.stay_period, policy)
            for room in self.rooms
        )

    def calculate_city_tax(self, policy: CityTaxPolicy) -> float:
        """Calcola l'importo totale della Tassa di Soggiorno del gruppo (`calculate_city_tax`).

        Args:
            policy (CityTaxPolicy): Regole comunali della Tassa di Soggiorno.

        Returns:
            float: Importo Tassa di Soggiorno del gruppo arrotondato ai centesimi.
        """
        return round_currency(
            sum(
                (to_decimal(room.calculate_city_tax(self.stay_period, policy)) for room in self.rooms),
                Decimal("0"),
            )
        )
