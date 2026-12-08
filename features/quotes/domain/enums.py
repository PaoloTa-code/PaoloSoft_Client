"""Modulo `features/quotes/domain/enums.py` dedicato a enums (del modulo Preventivi e Conferme)."""
import enum

__all__: list[str] = [
    "PricingLogic",
    "DiscountType",
    "RateType",
    "DocumentKind",
]


class PricingLogic(enum.Enum):
    """Classe `PricingLogic` che rappresenta e gestisce tariffazione logica di calcolo (del modulo Preventivi e Conferme).

    Attributes:
        PER_DAY: Parametro relativo a per giorno (`PER_DAY`).
        PER_NIGHT: Parametro relativo a per notte (`PER_NIGHT`).
        PER_STAY: Parametro relativo a per soggiorno (`PER_STAY`).
        PER_PERSON: Parametro relativo a per person (`PER_PERSON`).
        PER_PERSON_PER_NIGHT: Parametro relativo a per persona a notte (`PER_PERSON_PER_NIGHT`).
        PER_PERSON_PER_DAY: Parametro relativo a per persona al giorno (`PER_PERSON_PER_DAY`).
        PER_UNIT: Parametro relativo a per unitario (`PER_UNIT`).
    """
    PER_DAY = "PER_DAY"
    PER_NIGHT = "PER_NIGHT"
    PER_STAY = "PER_STAY"
    PER_PERSON = "PER_PERSON"
    PER_PERSON_PER_NIGHT = "PER_PERSON_PER_NIGHT"
    PER_PERSON_PER_DAY = "PER_PERSON_PER_DAY"
    PER_UNIT = "PER_UNIT"


class DiscountType(enum.Enum):
    """Classe `DiscountType` che rappresenta e gestisce sconto tipo (del modulo Preventivi e Conferme).

    Attributes:
        NONE: Parametro relativo a nessuno (`NONE`).
        FIXED: Parametro relativo a fixed (`FIXED`).
        PERCENTAGE: Parametro relativo a percentuale (`PERCENTAGE`).
    """
    NONE = "NONE"
    FIXED = "FIXED"
    PERCENTAGE = "PERCENTAGE"


class RateType(enum.Enum):
    """Classe `RateType` che rappresenta e gestisce tariffa tipo (del modulo Preventivi e Conferme).

    Attributes:
        PER_STAY: Parametro relativo a per soggiorno (`PER_STAY`).
        PER_NIGHT: Parametro relativo a per notte (`PER_NIGHT`).
    """
    PER_STAY = "PER_STAY"
    PER_NIGHT = "PER_NIGHT"


class DocumentKind(enum.Enum):
    """Classe `DocumentKind` che rappresenta e gestisce documento tipologia (del modulo Preventivi e Conferme).

    Attributes:
        QUOTATION: Parametro relativo a quotation (`QUOTATION`).
        CONFIRMATION: Parametro relativo a conferma (`CONFIRMATION`).
    """
    QUOTATION = "Q"
    CONFIRMATION = "C"


