"""Escribe un valor con su formato: lo usan la función TEXT y lo que muestra cada celda."""

from __future__ import annotations

import re

from domain.formats.dates import write_date
from domain.formats.format_code import (
    FILL,
    Condition,
    FormatCode,
    FormatError,
    Kind,
    Section,
    parse_format,
)
from domain.formats.numbers import write_general, write_number

# Una celda la rellena; en un texto no se ve.
_RX_FILL = re.compile(f"{FILL}.", re.DOTALL)
_NOT_NEGATIVE, _POSITIVE, _NEGATIVE = Condition(">=", 0), Condition(">", 0), Condition("<", 0)


def format_value(value: float | str, code: str) -> str:
    """Un número o un texto con el formato code. Lanza FormatError donde Excel da #VALUE!."""
    return plain_text_of(value, parse_format(code))


def plain_text_of(value: float | str, parsed: FormatCode) -> str:
    """Igual, con el formato ya leído."""
    text, _ = write_value(value, parsed)
    return _RX_FILL.sub("", text)


def write_value(value: float | str, parsed: FormatCode) -> tuple[str, Section | None]:
    """El texto, con sus rellenos marcados, y la sección usada. None: ninguna, y sale General."""
    if isinstance(value, str):
        if parsed.text is None:
            return value, None
        parts = (value if token.kind is Kind.TEXT else token.text for token in parsed.text.tokens)
        return "".join(parts), parsed.text
    if not parsed.numbers:
        return write_general(value), None
    section, minus = _choose(value, parsed.numbers)
    if section is None:
        return write_general(value), None
    if section.is_date:
        return write_date(value, section), section
    return write_number(value, section, minus=minus), section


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
