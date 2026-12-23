"""
Continúa lo elegido al arrastrar el controlador de relleno, como lo hace Excel.

Lo elegido se parte en grupos seguidos de la misma clase (números, fechas, textos de una misma
serie) y cada grupo sigue por su cuenta. Medido en tests/fixtures/excel_copying.json.
"""

from __future__ import annotations

import calendar
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from itertools import pairwise

from domain.formats.format_code import Kind, Section
from domain.formulas.calendar import from_serial, to_serial
from domain.sheets.cells import Value
from domain.sheets.series_text import Counted, counted, with_width

_HOUR = 1 / 24
_MONTHS = 12
# Diferencia entre dos fechas u horas que se toma por la misma: menos de un segundo.
_SAME = 1e-6
# Con una fecha y sin día en el formato, Excel avanza por meses solo en este.
_MONTH_FORMAT = "mmm-yy"


class Moment(Enum):
    """Qué avanza una fecha sola."""

    DAY = "day"
    MONTH = "month"
    HOUR = "hour"


@dataclass(frozen=True, slots=True)
class Seed:
    """
    Una de las celdas elegidas. has_formula: la fórmula se copia y corta la serie; moment, si su
    formato es de fecha u hora.
    """

    value: Value = None
    has_formula: bool = False
    moment: Moment | None = None


@dataclass(frozen=True, slots=True)
class Filled:
    """De qué celda elegida toma el formato y la fórmula una nueva, y su valor."""

    source: int
    value: Value


def moment_of(section: Section | None, code: str) -> Moment | None:
    """Qué avanza una fecha con ese formato. None si no es de fecha."""
    if section is None or not section.is_date:
        return None
    if code.casefold() == _MONTH_FORMAT:
        return Moment.MONTH
    letters = {token.text[:1].lower() for token in section.tokens if token.kind is Kind.DATE}
    return Moment.DAY if letters & set("ymd") else Moment.HOUR


def continue_series(
    seeds: Sequence[Seed],
    count: int,
    *,
    backwards: bool = False,
    copies: bool = False,
    lone_number_grows: bool = False,
) -> list[Filled]:
    """
    Las count celdas que siguen, de la más cercana a la más lejana; hacia arriba o a la izquierda
    con backwards. copies repite lo elegido (Ctrl). Un número solo se repite, salvo que haya más
    cosas elegidas: eso lo dice lone_number_grows.
    """
    size = len(seeds)
    makers: dict[int, Callable[[int], Value]] = {}
    if not copies:
        for spots, kind in _groups(seeds):
            is_lone = size == 1 and kind == "number"
            if not is_lone or lone_number_grows:
                makers |= _continued(seeds, spots, kind)
    found = []
    for step in range(count):
        place = -1 - step if backwards else size + step
        cycle, source = divmod(place, size)
        make = makers.get(source)
        found.append(Filled(source, make(cycle) if make else seeds[source].value))
    return found


def _groups(seeds: Sequence[Seed]) -> list[tuple[list[int], object]]:
    """Las posiciones de cada grupo y su clase. Las vacías no cortan un grupo."""
    groups: list[tuple[list[int], object]] = []
    last: object = None
    for spot, seed in enumerate(seeds):
        if seed.value is None and not seed.has_formula:
            continue
        kind = _kind(seed)
        if kind is not None and kind == last:
            groups[-1][0].append(spot)
        elif kind is not None:
            groups.append(([spot], kind))
        last = kind
    return groups


def _kind(seed: Seed) -> object:
    value = seed.value
    if seed.has_formula:
        return None
    if isinstance(value, str):
        item = counted(value)
        return item.key if item else None
    if isinstance(value, int | float) and not isinstance(value, bool):
        return "number" if seed.moment is None else "date"
    return None


def _continued(
    seeds: Sequence[Seed], spots: list[int], kind: object
) -> dict[int, Callable[[int], Value]]:
    """Por posición del grupo, su valor tras tantas vueltas (negativas hacia atrás)."""
    values = [seeds[spot].value for spot in spots]
    if kind == "number":
        return _numbers([float(value) for value in values], spots)
    if kind == "date":
        make = _dates([float(value) for value in values], seeds[spots[0]].moment)
    else:
        make = _texts([counted(value) for value in values])
    if make is None:
        return {}
    size = len(spots)
    return {
        spot: lambda cycle, place=place: make(cycle * size + place)
        for place, spot in enumerate(spots)
    }


def _numbers(values: list[float], spots: list[int]) -> dict[int, Callable[[int], Value]]:
    """Con dos números sigue su diferencia; con más, la recta que mejor pasa por ellos."""
    if len(values) < 3:
        step = values[1] - values[0] if len(values) == 2 else 1.0
        return {
            spot: lambda cycle, place=place: values[0] + step * (cycle * len(values) + place)
            for place, spot in enumerate(spots)
        }
    # Una vacía en medio cuenta para la recta.
    places = [spot - spots[0] for spot in spots]
    span, middle = places[-1] + 1, sum(places) / len(places)
    average = sum(values) / len(values)
    slope = sum((x - middle) * (y - average) for x, y in zip(places, values, strict=True)) / sum(
        (x - middle) ** 2 for x in places
    )
    start = average - slope * middle
    return {
        spot: lambda cycle, place=place: start + slope * (cycle * span + place)
        for place, spot in zip(places, spots, strict=True)
    }


def _texts(items: list[Counted | None]) -> Callable[[int], Value] | None:
    """None si los textos no llevan un paso fijo: entonces se repiten."""
    known = [item for item in items if item is not None]
    first, step = known[0], 1
    if len(known) > 1:
        steps = {_step(before, after) for before, after in pairwise(known)}
        if len(steps) > 1:
            return None
        step = steps.pop()
    writer = with_width(known)
    return lambda place: writer.text(first.number + step * place)


def _step(before: Counted, after: Counted) -> int:
    step = after.number - before.number
    if before.cycle is None:
        return step
    # Por el camino más corto: de enero a diciembre es uno hacia atrás.
    return (step + before.cycle // 2) % before.cycle - before.cycle // 2


def _dates(values: list[float], moment: Moment | None) -> Callable[[int], Value] | None:
    first = values[0]
    if len(values) == 1:
        if moment is Moment.MONTH:
            return _by_months(first, 1, 0.0, to_end=False)
        step = _HOUR if moment is Moment.HOUR else 1.0
        return lambda place: _not_negative(first + step * place)
    if moment is not Moment.HOUR and (found := _monthly(values)):
        return found
    steps = [after - before for before, after in pairwise(values)]
    if max(steps) - min(steps) > _SAME:
        return None
    return lambda place: _not_negative(first + steps[0] * place)


def _monthly(values: list[float]) -> Callable[[int], Value] | None:
    """Si van de mes en mes, o de varios en varios: el mismo día, o siempre el último."""
    dates = [from_serial(math.floor(value)) for value in values]
    months = [year * _MONTHS + month for year, month, _ in dates]
    steps = {after - before for before, after in pairwise(months)}
    if len(steps) > 1 or steps == {0}:
        return None
    is_same_day = len({day for _, _, day in dates}) == 1
    to_end = all(day == _month_days(year, month) for year, month, day in dates)
    if not is_same_day and not to_end:
        return None
    hours = values[1] % 1 - values[0] % 1
    return _by_months(values[0], steps.pop(), hours, to_end=to_end)


def _by_months(first: float, step: int, hours: float, *, to_end: bool) -> Callable[[int], Value]:
    year, month, day = from_serial(math.floor(first))

    def make(place: int) -> Value:
        years, new_month = divmod(year * _MONTHS + month - 1 + step * place, _MONTHS)
        last = _month_days(years, new_month + 1)
        serial = to_serial(years, new_month + 1, last if to_end else min(day, last))
        return float(serial or 0) + first % 1 + hours * place

    return make


def _month_days(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _not_negative(value: float) -> float:
    """Una hora antes de las 0:00 es del día anterior: 23:00."""
    return value - math.floor(value) if value < 0 else value
