"""Escribe una fecha o una hora con una sección ya leída."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from domain.formats.format_code import FormatError, Kind, Section, Token
from domain.formats.names import DateNames
from domain.formulas.calendar import LAST_DAY, from_serial

_MINUTE, _HOUR, _DAY = 60, 60 * 60, 24 * 60 * 60
_NOON = 12
_WEEK = 7
_BUDDHIST_YEARS = 543
_INITIAL = 5


class _Moment:
    """Las partes de un número de serie, con el segundo redondeado a lo que pide el formato."""

    def __init__(self, serial: float, decimals: int) -> None:
        unit = Decimal(1).scaleb(-decimals)
        self.total = (Decimal(serial) * _DAY).quantize(unit, ROUND_HALF_UP)
        self.serial = int(self.total // _DAY)
        if serial < 0 or self.serial > LAST_DAY:
            raise FormatError("fuera del calendario de Excel")
        self.year, self.month, self.day = from_serial(self.serial)
        left = self.total % _DAY
        self.hour, self.minute = int(left // _HOUR), int(left % _HOUR // _MINUTE)
        self.second, self.fraction = int(left % _MINUTE), left % 1


def write_date(serial: float, section: Section) -> str:
    decimals = max((len(t.text) for t in section.tokens if t.kind is Kind.DECIMAL), default=0)
    moment = _Moment(serial, decimals)
    twelve = section.has(Kind.HALF_DAY)
    return "".join(_part(token, moment, section.names, twelve) for token in section.tokens)


def _part(token: Token, moment: _Moment, names: DateNames, twelve: bool) -> str:
    size = len(token.text)
    match token.kind:
        case Kind.LITERAL:
            return token.text
        case Kind.DECIMAL:
            return "," + f"{moment.fraction:.{size}f}"[2:]
        case Kind.HALF_DAY:
            return names.morning if moment.hour < _NOON else names.afternoon
        case Kind.MINUTES:
            return str(moment.minute).zfill(size)
        case Kind.ELAPSED:
            unit = {"h": _HOUR, "m": _MINUTE, "s": 1}[token.text[0]]
            return str(int(moment.total // unit)).zfill(size)
    match token.text[0]:
        case "y":
            return _year(moment.year, size)
        case "e":
            return str(moment.year)
        case "b":
            return _year(moment.year + _BUDDHIST_YEARS, size)
        case "m" if size == _INITIAL:
            return names.months[moment.month - 1][0]
        case "m":
            return _named(moment.month, size, names.months, names.short_months, moment.month - 1)
        case "d":
            return _named(moment.day, size, names.days, names.short_days, moment.serial % _WEEK)
        case "a":
            return (names.short_days if size == 3 else names.days)[moment.serial % _WEEK]
        case "h":
            hour = (moment.hour % _NOON or _NOON) if twelve else moment.hour
            return _padded(hour, size)
        case "s":
            return _padded(moment.second, size)
    # La era, g, no existe en español.
    return ""


def _padded(number: int, size: int) -> str:
    return str(number).zfill(min(size, 2))


def _year(year: int, size: int) -> str:
    return str(year) if size > 2 else f"{year % 100:02}"


def _named(
    number: int, size: int, names: tuple[str, ...], short: tuple[str, ...], index: int
) -> str:
    """d y dd son cifras; ddd, el nombre corto; dddd, el largo."""
    if size <= 2:
        return str(number).zfill(size)
    if size == 3:
        return short[index]
    return names[index]
