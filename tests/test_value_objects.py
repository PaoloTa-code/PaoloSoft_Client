"""Modulo `tests/test_value_objects.py` dedicato a test valore oggetti (dell'applicazione PaoloSoft)."""
from core.exceptions import DocumentInvariantError
from datetime import date
import pytest
from features.quotes.domain.enums import DiscountType
from features.quotes.domain.value_objects import (
    GuestName,
    StayPeriod,
    PartyComposition,
    Discount,
)


def test_guest_name_valid() -> None:
    """Esegue l'operazione di test ospite nome valido (`test_guest_name_valid`) (dell'applicazione PaoloSoft).
    """
    guest = GuestName("Mario", "Rossi")
    assert guest.full_name == "Mario Rossi"


def test_guest_name_empty_raises() -> None:
    """Esegue l'operazione di test ospite nome vuoto raises (`test_guest_name_empty_raises`) (dell'applicazione PaoloSoft).
    """
    with pytest.raises(DocumentInvariantError):
        GuestName("", "Rossi")
    with pytest.raises(DocumentInvariantError):
        GuestName("Mario", "   ")


def test_stay_period_nights() -> None:
    """Esegue l'operazione di test soggiorno periodo di soggiorno notti (`test_stay_period_nights`) (dell'applicazione PaoloSoft).
    """
    stay = StayPeriod(date(2026, 7, 10), date(2026, 7, 15))
    assert stay.nights == 5


def test_stay_period_same_day_zero_nights() -> None:
    """Esegue l'operazione di test soggiorno periodo di soggiorno medesimo giorno zero notti (`test_stay_period_same_day_zero_nights`) (dell'applicazione PaoloSoft).
    """
    stay = StayPeriod(date(2026, 7, 10), date(2026, 7, 10))
    assert stay.nights == 0


def test_stay_period_invalid_raises() -> None:
    """Esegue l'operazione di test soggiorno periodo di soggiorno non valido raises (`test_stay_period_invalid_raises`) (dell'applicazione PaoloSoft).
    """
    with pytest.raises(DocumentInvariantError):
        StayPeriod(date(2026, 7, 15), date(2026, 7, 10))


def test_party_composition() -> None:
    """Esegue l'operazione di test composizione ospiti composizione (`test_party_composition`) (dell'applicazione PaoloSoft).
    """
    party = PartyComposition(adults=2, children=1, infants=1)
    assert party.total_guests == 4


def test_party_composition_negative_raises() -> None:
    """Esegue l'operazione di test composizione ospiti composizione negativo raises (`test_party_composition_negative_raises`) (dell'applicazione PaoloSoft).
    """
    with pytest.raises(DocumentInvariantError):
        PartyComposition(adults=-1, children=0, infants=0)


def test_discount_calculations() -> None:
    """Esegue l'operazione di test sconto calculations (`test_discount_calculations`) (dell'applicazione PaoloSoft).
    """
    d_none = Discount(DiscountType.NONE, 50.0, "Ignored when NONE")
    assert d_none.calculate_savings(1000.0) == 0.0

    d_fixed = Discount(DiscountType.FIXED, 150.0, "Early Bird")
    assert d_fixed.calculate_savings(1000.0) == 150.0
    assert d_fixed.calculate_savings(100.0) == 100.0

    d_pct = Discount(DiscountType.PERCENTAGE, 10.0, "10% Off")
    assert d_pct.calculate_savings(1000.0) == 100.0
