"""Modulo `features/quotes/domain/line_items.py` dedicato a riga elementi (del modulo Preventivi e Conferme)."""
from core.exceptions import LineItemValidationError
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import Optional
from features.quotes.domain.enums import PricingLogic, RateType
from features.quotes.domain.money import to_decimal
from features.quotes.domain.value_objects import (
    StayPeriod,
    PartyComposition,
    round_currency,
)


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

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `RoomLineItem`.

        Raises:
            LineItemValidationError: Se si verifica una condizione di errore gestita da `LineItemValidationError`.
        """
        if self.quantity <= 0:
            raise LineItemValidationError("Room quantity must be at least 1.")
        if self.unit_price < 0.0:
            raise LineItemValidationError("Room unit price cannot be negative.")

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

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` che rappresenta l'intervallo di date del soggiorno.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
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

    def calculate_effective_pms_quantity(self, stay: StayPeriod, party: PartyComposition) -> int:
        """Restituisce la quantità intera aggregata equivalente per il conto PMS (`calculate_effective_pms_quantity`).

        Garantisce che `round_currency(unit_price * effective_qty) == calculate_total(stay, party)`.

        Args:
            stay (StayPeriod): Periodo del soggiorno.
            party (PartyComposition): Composizione ospiti.

        Returns:
            int: Quantità moltiplicata per notti/giorni/ospiti in base a `pricing_logic`.
        """
        q = max(1, int(self.quantity or 1))
        nights = max(1, int(stay.nights or 1))
        guests = max(1, int(party.total_guests or 1))
        if self.pricing_logic == PricingLogic.PER_NIGHT:
            return q * nights
        if self.pricing_logic == PricingLogic.PER_DAY:
            return q * (nights + 1)
        if self.pricing_logic == PricingLogic.PER_PERSON:
            return q * guests
        if self.pricing_logic == PricingLogic.PER_PERSON_PER_NIGHT:
            return q * guests * nights
        if self.pricing_logic == PricingLogic.PER_PERSON_PER_DAY:
            return q * guests * (nights + 1)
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
        return round_currency(to_decimal(self.default_price) * self.quantity * stay.nights)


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
        return round_currency(to_decimal(self.default_price) * self.quantity * (stay.nights + 1))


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
            to_decimal(self.default_price) * self.quantity * max(1, party.total_guests) * stay.nights
        )


@dataclass(frozen=True, slots=True)
class PerPersonPerDaySupplementLineItem(SupplementLineItem):
    """Classe `PerPersonPerDaySupplementLineItem` per supplementi calcolati a persona, al giorno."""

    def calculate_total(self, stay: StayPeriod, party: PartyComposition) -> float:
        """Calcola totale moltiplicando prezzo, quantità, ospiti e giorni (`calculate_total`).

        Args:
            stay (StayPeriod): Oggetto `StayPeriod` del soggiorno.
            party (PartyComposition): Composizione ospiti.

        Returns:
            float: Importo totale calcolato.
        """
        return round_currency(
            to_decimal(self.default_price) * self.quantity * max(1, party.total_guests) * (stay.nights + 1)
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
        meeting_date (Optional[date]): Data o timestamp di riferimento per sala meeting data (`meeting_date`).
        snapshot_meeting_room_description (str): Parametro relativo a snapshot sala meeting camera descrizione (`snapshot_meeting_room_description`).
        max_occupancy (int): Parametro relativo a massimo occupazione (`max_occupancy`).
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
