"""Modulo `features/quotes/domain/document.py` dedicato a documento (del modulo Preventivi e Conferme)."""
from core.exceptions import DocumentInvariantError
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, Optional
from features.quotes.domain.enums import DocumentKind
from features.quotes.domain.money import to_decimal
from features.quotes.domain.value_objects import (
    CityTaxPolicy,
    Language,
    GuestName,
    StayPeriod,
    PartyComposition,
    Discount,
    RatePlanSnapshot,
    PaymentTermsSnapshot,
    EndingSnapshot,
    OfferValidity,
    DocumentReference,
    round_currency,
)

from features.quotes.domain.line_items import (
    DocumentComponent,
    BillableLineItem,
    AbstractSupplement,
    GroupSeriesItem,
    RoomLineItem,
    SupplementLineItem,
    SectionLineItem,
    MeetingRoomLineItem,
)


@dataclass
class Document:
    """Classe `Document` che rappresenta e gestisce documento (del modulo Preventivi e Conferme).

    Attributes:
        id (Optional[int]): Parametro relativo a ID (`id`).
        kind (DocumentKind): Parametro relativo a tipologia (`kind`).
        hash_id (str): Identificativo univoco relativo a codice hash (`hash_id`).
        progressive_number (int): Parametro relativo a numero progressivo numero (`progressive_number`).
        status_id (Optional[int]): Identificativo univoco relativo a stato (`status_id`).
        language (Language): Parametro relativo a lingua (`language`).
        guest_name (GuestName): Stringa o testo per ospite nome (`guest_name`).
        stay_period (StayPeriod): Parametro relativo a soggiorno periodo di soggiorno (`stay_period`).
        party_composition (PartyComposition): Parametro relativo a composizione ospiti composizione (`party_composition`).
        rooms (list[RoomLineItem]): Parametro relativo a camere (`rooms`).
        meetings (list[MeetingRoomLineItem]): Parametro relativo a sale meeting (`meetings`).
        supplements (list[SupplementLineItem]): Parametro relativo a supplementi (`supplements`).
        pms_metadata (Optional[dict[str, Any]]): Metadati PMS e fatturazione associati al documento (azienda, agenzia, ospite separato, fatturazione, PA, tag).
    """
    id: Optional[int]
    kind: DocumentKind
    hash_id: str
    progressive_number: int
    status_id: Optional[int]
    language: Language
    guest_name: GuestName
    stay_period: StayPeriod
    party_composition: PartyComposition
    rooms: list[RoomLineItem] = field(default_factory=list)
    meetings: list[MeetingRoomLineItem] = field(default_factory=list)
    supplements: list[SupplementLineItem] = field(default_factory=list)
    sections: list[SectionLineItem] = field(default_factory=list)
    discount: Discount = field(default_factory=Discount)
    rate_plan: RatePlanSnapshot = field(default_factory=RatePlanSnapshot)
    payment_terms: PaymentTermsSnapshot = field(default_factory=PaymentTermsSnapshot)
    ending: EndingSnapshot = field(default_factory=EndingSnapshot)
    validity: Optional[OfferValidity] = None
    is_group: bool = False
    is_group_series: bool = False
    is_multi_option: bool = False
    group_series: list[GroupSeriesItem] = field(default_factory=list)
    source_quote_hash: Optional[str] = None
    caparra_amount: float = 0.0
    guest_notes: str = ""
    payment_link_url: Optional[str] = None
    payment_link_amount: Optional[float] = None
    payment_link_reference: Optional[str] = None
    dispatch_channel: Optional[str] = None
    custom_preview_html: Optional[str] = None
    pms_metadata: Optional[dict[str, Any]] = None
    include_city_tax_in_total: bool = False
    city_tax_policy: CityTaxPolicy = field(default_factory=CityTaxPolicy)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `Document`.

        Raises:
            DocumentInvariantError: Se si verifica una condizione di errore gestita da `DocumentInvariantError`.
        """
        if self.caparra_amount < 0.0:
            raise DocumentInvariantError("Deposit (caparra) amount cannot be negative.")
        if self.progressive_number < 0:
            raise DocumentInvariantError("Progressive number cannot be negative.")
        if self.is_group_series:
            self.is_group = True
            self.is_multi_option = False

    @property
    def all_rooms(self) -> list[RoomLineItem]:
        """Restituisce tutte le camere del documento (incluse quelle annidate nei gruppi di una Serie) (`all_rooms`).

        Returns:
            list[RoomLineItem]: Elenco piatto di tutte le righe camera del documento.
        """
        if self.is_group_series and self.group_series:
            return [room for grp in self.group_series for room in grp.rooms]
        return list(self.rooms)

    @property
    def series_subtotal(self) -> float:
        """Calcola la somma dei sottototali di tutti i gruppi della serie (`series_subtotal`).

        Returns:
            float: Somma esatta in Decimal dei sottototali gruppo (o `0.0` se non serie).
        """
        if not self.is_group_series:
            return 0.0
        return round_currency(
            sum((to_decimal(grp.group_total) for grp in self.group_series), Decimal("0"))
        )

    @property
    def components(self) -> list[DocumentComponent]:
        """Esegue l'operazione di componenti (`components`) di `Document`.

        Returns:
            list[DocumentComponent]: Collezione degli elementi estratti o elaborati.
        """
        return [*self.rooms, *self.meetings, *self.supplements, *self.sections]

    @property
    def billable_items(self) -> list[BillableLineItem]:
        """Esegue l'operazione di billable elementi (`billable_items`) di `Document`.

        Returns:
            list[BillableLineItem]: Collezione degli elementi estratti o elaborati.
        """
        return [*self.rooms, *self.meetings, *self.supplements, *self.sections]

    @property
    def priced_billable_items(self) -> list[BillableLineItem]:
        """Esegue l'operazione di priced billable elementi (`priced_billable_items`) di `Document`.

        Returns:
            list[BillableLineItem]: Collezione degli elementi estratti o elaborati.
        """
        return [item for item in self.billable_items if item.is_priced]

    @property
    def all_supplement_items(self) -> list[AbstractSupplement]:
        """Esegue l'operazione di tutti gli elementi supplemento elementi (`all_supplement_items`) di `Document`.

        Returns:
            list[AbstractSupplement]: Collezione degli elementi estratti o elaborati.
        """
        return [*self.supplements, *self.sections]

    @property
    def reference(self) -> DocumentReference:
        """Esegue l'operazione di riferimento (`reference`) di `Document`.

        Returns:
            DocumentReference: Istanza di `DocumentReference` risultante dall'esecuzione.
        """
        return DocumentReference(
            kind=self.kind,
            progressive_number=self.progressive_number,
            hash_id=self.hash_id,
            source_quote_hash=self.source_quote_hash,
        )

    @property
    def total_adults(self) -> int:
        """Esegue l'operazione di totale adulti (`total_adults`) di `Document`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        if self.is_group_series and self.group_series:
            return sum(grp.total_adults for grp in self.group_series)
        if self.rooms:
            if self.is_multi_option:
                return max(r.occupancy.adults for r in self.rooms)
            return sum(r.occupancy.adults * r.quantity for r in self.rooms)
        return self.party_composition.adults

    @property
    def total_children(self) -> int:
        """Esegue l'operazione di totale bambini (`total_children`) di `Document`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        if self.is_group_series and self.group_series:
            return sum(grp.total_children for grp in self.group_series)
        if self.rooms:
            if self.is_multi_option:
                return max(r.occupancy.children for r in self.rooms)
            return sum(r.occupancy.children * r.quantity for r in self.rooms)
        return self.party_composition.children

    @property
    def total_infants(self) -> int:
        """Esegue l'operazione di totale neonati (`total_infants`) di `Document`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        if self.is_group_series and self.group_series:
            return sum(grp.total_infants for grp in self.group_series)
        if self.rooms:
            if self.is_multi_option:
                return max(r.occupancy.infants for r in self.rooms)
            return sum(r.occupancy.infants * r.quantity for r in self.rooms)
        return self.party_composition.infants

    @property
    def proposal_totals(self) -> list[float]:
        """Esegue l'operazione di proposta totali (`proposal_totals`) di `Document`.

        Returns:
            list[float]: Collezione degli elementi estratti o elaborati.
        """
        return [round_currency(room.calculate_total(self.stay_period)) for room in self.rooms]

    def calculate_proposal_city_tax_person_nights(self, room: RoomLineItem) -> int:
        """Calcola le persone-notte imponibili per la singola proposta multi-opzione (`calculate_proposal_city_tax_person_nights`).

        Args:
            room (RoomLineItem): Riga camera della proposta.

        Returns:
            int: Conteggio persone-notte tassabili per la proposta.
        """
        return room.calculate_city_tax_person_nights(self.stay_period, self.city_tax_policy)

    def calculate_proposal_city_tax(self, room: RoomLineItem) -> float:
        """Calcola l'importo della Tassa di Soggiorno per una singola proposta multi-opzione (`calculate_proposal_city_tax`).

        Args:
            room (RoomLineItem): Riga camera della proposta.

        Returns:
            float: Importo Tassa di Soggiorno arrotondato ai centesimi.
        """
        return room.calculate_city_tax(self.stay_period, self.city_tax_policy)

    def calculate_proposal_breakdown(self, room: RoomLineItem) -> tuple[float, float, float]:
        """Calcola proposta breakdown (`calculate_proposal_breakdown`) di `Document`.

        Quando `include_city_tax_in_total` è attivo, somma la Tassa di Soggiorno calcolata
        per la proposta al totale netto dopo sconto (la tassa comunale non viene mai scontata).

        Args:
            room (RoomLineItem): Parametro relativo a camera (`room`).

        Returns:
            tuple[float, float, float]: Tupla `(subtotale_soggiorno, sconto, totale_finale_proposta)`.
        """
        eff_stay = room.get_effective_stay(self.stay_period)
        eff_party = PartyComposition(
            adults=room.occupancy.adults * room.quantity,
            children=room.occupancy.children * room.quantity,
            infants=room.occupancy.infants * room.quantity,
        )
        r_total = to_decimal(room.calculate_total(self.stay_period))
        s_total = sum(
            (
                to_decimal(supp.calculate_total(eff_stay, eff_party))
                for supp in self.all_supplement_items
                if supp.is_priced
            ),
            Decimal("0"),
        )
        m_total = to_decimal(self.meetings_subtotal)
        prop_sub_dec = r_total + s_total + m_total
        prop_sub = round_currency(prop_sub_dec)
        savings = round_currency(self.discount.calculate_savings(prop_sub))
        prop_accommodation = max(Decimal("0"), to_decimal(prop_sub) - to_decimal(savings))
        prop_tax = (
            to_decimal(self.calculate_proposal_city_tax(room))
            if self.include_city_tax_in_total
            else Decimal("0")
        )
        prop_grand = round_currency(prop_accommodation + prop_tax)
        return prop_sub, savings, prop_grand

    @property
    def proposal_grand_totals(self) -> list[float]:
        """Esegue l'operazione di proposta grand totali (`proposal_grand_totals`) di `Document`.

        Returns:
            list[float]: Collezione degli elementi estratti o elaborati.
        """
        return [self.calculate_proposal_breakdown(room)[2] for room in self.rooms]

    @property
    def total_guests(self) -> int:
        """Esegue l'operazione di totale ospiti (`total_guests`) di `Document`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return self.total_adults + self.total_children + self.total_infants

    @property
    def effective_party_composition(self) -> PartyComposition:
        """Esegue l'operazione di effettivo composizione ospiti composizione (`effective_party_composition`) di `Document`.

        Returns:
            PartyComposition: Istanza di `PartyComposition` risultante dall'esecuzione.
        """
        return PartyComposition(
            adults=self.total_adults,
            children=self.total_children,
            infants=self.total_infants,
        )

    @property
    def effective_supplement_stay(self) -> StayPeriod:
        """Esegue l'operazione di effettivo supplemento soggiorno (`effective_supplement_stay`) di `Document`.

        Returns:
            StayPeriod: Istanza di `StayPeriod` risultante dall'esecuzione.
        """
        if self.is_group_series and self.group_series:
            occupied_nights: set = set()
            for grp in self.group_series:
                gs = grp.effective_stay
                for offset in range(gs.nights):
                    occupied_nights.add(gs.check_in + timedelta(days=offset))
            if not occupied_nights:
                return self.stay_period
            active_nights = len(occupied_nights)
            if active_nights == self.stay_period.nights:
                return self.stay_period
            base_in = self.stay_period.check_in
            return StayPeriod(base_in, base_in + timedelta(days=active_nights))

        if not self.rooms or self.is_multi_option or not any(r.custom_stay is not None for r in self.rooms):
            return self.stay_period

        occupied_nights = set()
        for r in self.rooms:
            rs = r.get_effective_stay(self.stay_period)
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
    def rooms_subtotal(self) -> float:
        """Esegue l'operazione di camere subtotal (`rooms_subtotal`) di `Document`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if self.is_group_series:
            return round_currency(
                sum((to_decimal(grp.rooms_subtotal) for grp in self.group_series), Decimal("0"))
            )
        if self.is_multi_option:
            return 0.0
        return round_currency(
            sum((to_decimal(room.calculate_total(self.stay_period)) for room in self.rooms), Decimal("0"))
        )

    @property
    def meetings_subtotal(self) -> float:
        """Esegue l'operazione di sale meeting subtotal (`meetings_subtotal`) di `Document`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(sum((to_decimal(m.calculate_total()) for m in self.meetings), Decimal("0")))

    @property
    def supplements_subtotal(self) -> float:
        """Esegue l'operazione di supplementi subtotal (`supplements_subtotal`) di `Document`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        party = self.effective_party_composition
        eff_stay = self.effective_supplement_stay
        return round_currency(
            sum(
                (
                    to_decimal(supp.calculate_total(eff_stay, party))
                    for supp in self.all_supplement_items
                    if supp.is_priced
                ),
                Decimal("0"),
            )
        )

    @property
    def subtotal(self) -> float:
        """Esegue l'operazione di subtotal (`subtotal`) di `Document`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if self.is_multi_option:
            return 0.0
        if self.is_group_series:
            return round_currency(
                to_decimal(self.series_subtotal)
                + to_decimal(self.meetings_subtotal)
                + to_decimal(self.supplements_subtotal)
            )
        return round_currency(
            to_decimal(self.rooms_subtotal)
            + to_decimal(self.meetings_subtotal)
            + to_decimal(self.supplements_subtotal)
        )

    @property
    def city_tax_person_nights(self) -> int:
        """Calcola le persone-notte complessive soggette a Tassa di Soggiorno (`city_tax_person_nights`).

        Returns:
            int: Conteggio persone-notte tassabili (`0` per preventivi multi-opzione o sole sale meeting).
        """
        if self.is_multi_option:
            return 0
        if self.is_group_series and self.group_series:
            return sum(grp.calculate_city_tax_person_nights(self.city_tax_policy) for grp in self.group_series)
        if not self.rooms:
            return 0
        return sum(
            room.calculate_city_tax_person_nights(self.stay_period, self.city_tax_policy)
            for room in self.rooms
        )

    @property
    def city_tax_amount(self) -> float:
        """Calcola l'importo complessivo della Tassa di Soggiorno secondo le regole comunali (`city_tax_amount`).

        Returns:
            float: Importo Tassa di Soggiorno in Euro arrotondato ai centesimi.
        """
        if self.is_multi_option:
            return 0.0
        person_nights = self.city_tax_person_nights
        if person_nights <= 0 or self.city_tax_policy.rate_per_person_night <= 0.0:
            return 0.0
        return round_currency(
            to_decimal(self.city_tax_policy.rate_per_person_night) * Decimal(person_nights)
        )

    @property
    def included_city_tax_amount(self) -> float:
        """Restituisce l'importo della Tassa di Soggiorno effettivamente incluso nel `grand_total` (`included_city_tax_amount`).

        Returns:
            float: `city_tax_amount` se `include_city_tax_in_total` è `True`, altrimenti `0.0`.
        """
        if not self.include_city_tax_in_total:
            return 0.0
        return self.city_tax_amount

    @property
    def accommodation_total(self) -> float:
        """Calcola il totale soggiorno/servizi al netto degli sconti ed esclusa la Tassa di Soggiorno (`accommodation_total`).

        Returns:
            float: Importo netto soggiorno + sale meeting + supplementi dopo sconto.
        """
        if self.is_multi_option:
            return 0.0
        savings = self.discount.calculate_savings(self.subtotal)
        return round_currency(max(Decimal("0"), to_decimal(self.subtotal) - to_decimal(savings)))

    @property
    def gross_total_before_discount(self) -> float:
        """Calcola il totale lordo prima dello sconto (coerente con `grand_total` per la visualizzazione barrata) (`gross_total_before_discount`).

        Returns:
            float: `subtotal + included_city_tax_amount` arrotondato ai centesimi.
        """
        if self.is_multi_option:
            return 0.0
        return round_currency(
            to_decimal(self.subtotal) + to_decimal(self.included_city_tax_amount)
        )

    @property
    def grand_total(self) -> float:
        """Calcola il totale complessivo finale del documento (`grand_total`).

        Returns:
            float: Totale complessivo in Euro arrotondato ai centesimi.
        """
        if self.is_multi_option:
            return 0.0
        return round_currency(
            to_decimal(self.accommodation_total) + to_decimal(self.included_city_tax_amount)
        )

    @property
    def balance_due(self) -> float:
        """Esegue l'operazione di balance in scadenza (`balance_due`) di `Document`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(
            max(Decimal("0"), to_decimal(self.grand_total) - max(Decimal("0"), to_decimal(self.caparra_amount)))
        )
