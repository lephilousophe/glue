from __future__ import annotations

from fractions import Fraction


def round_up(value: float) -> int:
    int_value = int(value)
    diff = 1 if value > 0 else -1
    return int_value + diff if value != int_value else int_value


def nearest_fration(value: float) -> str:
    """
    Return the nearest fraction.

    Note: used for Opera CSS pixel-ratio media queries.
    """
    f = Fraction(value)
    return f'{f.numerator}/{f.denominator}'
