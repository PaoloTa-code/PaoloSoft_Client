"""Modulo `features/quotes/domain/money.py` dedicato a importo monetario (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Sequence

_ZERO = Decimal("0")
_TWO_PLACES = Decimal("0.01")
_HUNDRED = Decimal("100")


def to_decimal(value: float | Decimal | int | str | None) -> Decimal:
    """Esegue l'operazione di a decimale (`to_decimal`) (del modulo Preventivi e Conferme).

    Args:
        value (float | Decimal | int | str | None): Valore da assegnare, convertire o validare.

    Returns:
        Decimal: Valore numerico o monetario calcolato.
    """
    if isinstance(value, Decimal):
        return value
    if value is None:
        return _ZERO
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return _ZERO


def to_cents(value: float | Decimal | int | None) -> int:
    """Esegue l'operazione di a centesimi (`to_cents`) (del modulo Preventivi e Conferme).

    Args:
        value (float | Decimal | int | None): Valore da assegnare, convertire o validare.

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    dec = to_decimal(value).quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)
    return int(dec * _HUNDRED)


def from_cents(cents: int) -> float:
    """Esegue l'operazione di da centesimi (`from_cents`) (del modulo Preventivi e Conferme).

    Args:
        cents (int): Parametro relativo a centesimi (`cents`).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    return float((Decimal(int(cents)) / _HUNDRED).quantize(_TWO_PLACES))


def allocate_proportional_cents(total_cents: int, weights: Sequence[int]) -> list[int]:
    """Esegue l'operazione di allocate proportional centesimi (`allocate_proportional_cents`) (del modulo Preventivi e Conferme).

    Args:
        total_cents (int): Importo o valore economico per totale centesimi (`total_cents`).
        weights (Sequence[int]): Parametro relativo a weights (`weights`).

    Returns:
        list[int]: Collezione degli elementi estratti o elaborati.
    """
    n = len(weights)
    if n == 0 or total_cents <= 0:
        return [0] * n
    clean_weights = [max(0, int(w)) for w in weights]
    weight_sum = sum(clean_weights)
    if weight_sum <= 0:
        return [0] * n

    quotients: list[int] = []
    remainders: list[tuple[int, int]] = []
    for idx, w in enumerate(clean_weights):
        numerator = total_cents * w
        q, rem = divmod(numerator, weight_sum)
        quotients.append(q)
        remainders.append((-rem, idx))

    leftover = total_cents - sum(quotients)
    if leftover > 0:
        remainders.sort()
        for _, idx in remainders[:leftover]:
            quotients[idx] += 1
    return quotients


def round_currency(value: float | Decimal | int) -> float:
    """Esegue l'operazione di arrotondamento valuta (`round_currency`) (del modulo Preventivi e Conferme).

    Args:
        value (float | Decimal | int): Valore da assegnare, convertire o validare.

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        return float(dec.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return round(float(value or 0.0), 2)
