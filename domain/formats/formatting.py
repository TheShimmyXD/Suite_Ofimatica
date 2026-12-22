"""La función TEXT de Excel, y más adelante lo que muestra cada celda."""

from __future__ import annotations

from domain.formats.dates import write_date
from domain.formats.format_code import Condition, FormatError, Kind, Section, parse_format
from domain.formats.numbers import write_general, write_number

_NOT_NEGATIVE, _POSITIVE, _NEGATIVE = Condition(">=", 0), Condition(">", 0), Condition("<", 0)


def format_value(value: float | str, code: str) -> str:
    """Un número o un texto con el formato code. Lanza FormatError donde Excel da #VALUE!."""
    parsed = parse_format(code)
    if isinstance(value, str):
        if parsed.text is None:
            return value
        return "".join(
            value if token.kind is Kind.TEXT else token.text for token in parsed.text.tokens
        )
    if not parsed.numbers:
        return write_general(value)
    section, minus = _choose(value, parsed.numbers)
    if section is None:
        return write_general(value)
    if section.is_date:
        return write_date(value, section)
    return write_number(value, section, minus=minus)


def _choose(number: float, sections: tuple[Section, ...]) -> tuple[Section | None, bool]:
    """La sección que le toca al número y si lleva el signo. None: ninguna, y se usa General."""
    first, *others = sections
    condition = first.condition
    if not others:
        if condition is None:
            return first, True
        return (first, not condition.only_negatives) if condition.accepts(number) else (None, True)
    if condition is None:
        condition = _POSITIVE if len(others) > 1 or others[0].condition else _NOT_NEGATIVE
    if condition.accepts(number):
        return first, not condition.only_negatives
    second = others[0].condition
    if len(others) == 1:
        if second is not None and not second.accepts(number):
            raise FormatError("ninguna sección le sirve al número")
        return others[0], not (condition.leaves_no_minus or second and second.only_negatives)
    second = second or _NEGATIVE
    if second.accepts(number):
        return others[0], not (condition.leaves_no_minus or second.only_negatives)
    return others[1], True
