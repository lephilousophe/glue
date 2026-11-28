from __future__ import annotations

import enum
from collections.abc import Callable
from fractions import Fraction
from typing import Generic, TypeVar, cast, overload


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


class _Missing(enum.Enum):
    token = 0
_missing = _Missing.token

Object = TypeVar('Object')
PropertyType = TypeVar('PropertyType')

class cached_property(Generic[Object, PropertyType]):
    """
    Decorator inspired/copied from mitsuhiko/werkzeug.

    A decorator that converts a function into a lazy property.  The
    function wrapped is called the first time to retrieve the result
    and then that calculated result is used the next time you access
    the value"""

    def __init__(self, func: Callable[[Object], PropertyType], name: str | None = None, doc: str | None = None) -> None:
        self.__name__ = name or func.__name__
        self.__module__ = func.__module__
        self.__doc__ = doc or func.__doc__
        self.func = func

    @overload
    def __get__(self, obj: Object, type: type[Object] | None=None) -> PropertyType: ...
    @overload
    def __get__(self, obj: None, type: type[Object]) -> cached_property[Object, PropertyType]: ...

    def __get__(self, obj: Object|None, type: type[Object] | None=None) -> PropertyType | cached_property[Object, PropertyType]:
        if obj is None:
            return self
        value_ = cast('PropertyType | _Missing', obj.__dict__.get(self.__name__, _missing))
        if value_ is _missing:
            value = self.func(obj)
            obj.__dict__[self.__name__] = value
        else:
            value = value_
        return value
