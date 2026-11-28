"""Modulo `tests/test_pricing.py` dedicato a test tariffazione (dell'applicazione PaoloSoft)."""
from datetime import date
from features.quotes.domain.enums import RateType, PricingLogic
from features.quotes.domain.value_objects import StayPeriod, PartyComposition
from features.quotes.domain.line_items import RoomLineItem, AbstractSupplement, MeetingRoomLineItem


def test_room_line_item_per_stay_and_per_night() -> None:
    """Esegue l'operazione di test camera riga elemento per soggiorno e per notte (`test_room_line_item_per_stay_and_per_night`) (dell'applicazione PaoloSoft).
    """
    stay = StayPeriod(date(2026, 8, 1), date(2026, 8, 5))  # 4 nights
    room_stay = RoomLineItem(
        room_type_id=1,
        board_basis_id=1,
        quantity=2,
        unit_price=500.0,
        rate_type=RateType.PER_STAY,
        snapshot_room_name="Deluxe",
        snapshot_room_description="Desc",
        snapshot_board_name="BB",
        snapshot_board_description="Breakfast",
    )
    assert room_stay.calculate_total(stay) == 1000.0

    room_night = RoomLineItem(
        room_type_id=1,
        board_basis_id=1,
        quantity=2,
        unit_price=150.0,
        rate_type=RateType.PER_NIGHT,
        snapshot_room_name="Deluxe",
        snapshot_room_description="Desc",
        snapshot_board_name="BB",
        snapshot_board_description="Breakfast",
    )
    assert room_night.calculate_total(stay) == 1200.0


def test_supplement_line_item_all_logics() -> None:
    """Esegue l'operazione di test supplemento riga elemento tutti gli elementi logics (`test_supplement_line_item_all_logics`) (dell'applicazione PaoloSoft).
    """
    stay = StayPeriod(date(2026, 8, 1), date(2026, 8, 4))  # 3 nights, 4 days
    party = PartyComposition(adults=2, children=1, infants=0)  # 3 guests

    s_stay = AbstractSupplement.create(1, 2, 50.0, PricingLogic.PER_STAY, "Culla", "")
    assert s_stay.calculate_total(stay, party) == 100.0

    s_night = AbstractSupplement.create(2, 1, 20.0, PricingLogic.PER_NIGHT, "Parcheggio", "")
    assert s_night.calculate_total(stay, party) == 60.0

    s_person = AbstractSupplement.create(3, 1, 15.0, PricingLogic.PER_PERSON, "Spa", "")
    assert s_person.calculate_total(stay, party) == 45.0

    s_day = AbstractSupplement.create(4, 1, 30.0, PricingLogic.PER_DAY, "Spiaggia", "")
    assert s_day.calculate_total(stay, party) == 120.0

    s_unit_1 = AbstractSupplement.create(5, 1, 55.0, PricingLogic.PER_UNIT, "Transfer Service", "")
    assert s_unit_1.calculate_total(stay, party) == 55.0

    s_unit_2 = AbstractSupplement.create(5, 2, 55.0, PricingLogic.PER_UNIT, "Transfer Service", "")
    assert s_unit_2.calculate_total(stay, party) == 110.0



def test_meeting_room_line_item() -> None:
    """Esegue l'operazione di test sala meeting camera riga elemento (`test_meeting_room_line_item`) (dell'applicazione PaoloSoft).
    """
    item_1 = MeetingRoomLineItem(
        meeting_room_id=1,
        quantity=1,
        net_rate=400.0,
        vat_percentage=22.0,
        snapshot_meeting_room_name="Julia",
        duration_slot="Half Day Pomeridiano (4 ore)",
        layout="a Platea",
        occupancy_details="30 pax disposti a platea",
        meeting_date=date(2026, 4, 22),
    )
    assert item_1.unit_vat_amount == 88.0
    assert item_1.unit_gross_rate == 488.0
    assert item_1.calculate_total() == 488.0

    item_2 = MeetingRoomLineItem(
        meeting_room_id=1,
        quantity=2,
        net_rate=400.0,
        vat_percentage=22.0,
        snapshot_meeting_room_name="Julia",
        duration_slot="Full Day (8 ore)",
        layout="a Platea",
        occupancy_details="30 pax disposti a platea",
        meeting_date=date(2026, 4, 22),
    )
    assert item_2.unit_vat_amount == 88.0
    assert item_2.unit_gross_rate == 488.0
    assert item_2.calculate_total() == 976.0


def test_pricing_strategy_classes_and_factories() -> None:
    """Esegue l'operazione di test tariffazione strategia classes e factories (`test_pricing_strategy_classes_and_factories`) (dell'applicazione PaoloSoft).
    """
    from features.quotes.domain.pricing import (
        RoomPricingStrategyFactory,
        PerStayRoomPricingStrategy,
        PerNightRoomPricingStrategy,
        SupplementPricingStrategyFactory,
        PerStaySupplementPricingStrategy,
        PerNightSupplementPricingStrategy,
        PerPersonSupplementPricingStrategy,
        PerDaySupplementPricingStrategy,
        DiscountStrategyFactory,
        NoDiscountStrategy,
        FixedDiscountStrategy,
        PercentageDiscountStrategy,
    )
    from features.quotes.domain.enums import RateType, PricingLogic, DiscountType

    # Room factory
    assert isinstance(RoomPricingStrategyFactory.get_strategy(RateType.PER_STAY), PerStayRoomPricingStrategy)
    assert isinstance(RoomPricingStrategyFactory.get_strategy(RateType.PER_NIGHT), PerNightRoomPricingStrategy)

    # Supplement factory
    assert isinstance(SupplementPricingStrategyFactory.get_strategy(PricingLogic.PER_STAY), PerStaySupplementPricingStrategy)
    assert isinstance(SupplementPricingStrategyFactory.get_strategy(PricingLogic.PER_UNIT), PerStaySupplementPricingStrategy)
    assert isinstance(SupplementPricingStrategyFactory.get_strategy(PricingLogic.PER_NIGHT), PerNightSupplementPricingStrategy)
    assert isinstance(SupplementPricingStrategyFactory.get_strategy(PricingLogic.PER_PERSON), PerPersonSupplementPricingStrategy)
    assert isinstance(SupplementPricingStrategyFactory.get_strategy(PricingLogic.PER_DAY), PerDaySupplementPricingStrategy)

    # Discount factory
    assert isinstance(DiscountStrategyFactory.get_strategy(DiscountType.NONE), NoDiscountStrategy)
    assert isinstance(DiscountStrategyFactory.get_strategy(DiscountType.FIXED), FixedDiscountStrategy)
    assert isinstance(DiscountStrategyFactory.get_strategy(DiscountType.PERCENTAGE), PercentageDiscountStrategy)


