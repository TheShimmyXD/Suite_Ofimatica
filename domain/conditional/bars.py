"""Las barras de datos: hasta dónde llega la de cada celda.

Medido en píxeles sobre lo que pinta Excel el 2026-12-23 (tests/fixtures/excel_rules.json).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from domain.sheets.styles import Color


class LimitKind(Enum):
    """De dónde sale un extremo de la barra, con el nombre que le da el archivo."""

    MIN = "min"
    MAX = "max"
    # El menor o el mayor, pero contando el 0.
    AUTO_MIN = "autoMin"
    AUTO_MAX = "autoMax"
    NUMBER = "num"
    PERCENT = "percent"
    PERCENTILE = "percentile"
    FORMULA = "formula"


@dataclass(frozen=True, slots=True)
class Limit:
    """formula es un número o una fórmula; vacía en los que salen de los datos."""

    kind: LimitKind
    formula: str = ""


@dataclass(frozen=True, slots=True)
class DataBar:
    """Una regla de barras. Los colores en None no están: ni borde, ni otro para los negativos."""

    low: Limit
    high: Limit
    color: Color
    # Qué parte del ancho ocupan la más corta y la más larga.
    shortest: float = 0.1
    longest: float = 0.9
    gradient: bool = True
    shows_value: bool = True
    border: Color | None = None
    negative: Color | None = None
    negative_border: Color | None = None
    axis: Color | None = None
    # Sin eje, todas empiezan en el mismo lado; en el medio, el 0 va siempre en el centro.
    has_axis: bool = False
    centered: bool = False
    right_to_left: bool = False


@dataclass(frozen=True, slots=True)
class BarSpan:
    """
    La barra de una celda. origin es dónde está el 0, de 0 a 1 del ancho; share, qué parte ocupa
    del lado que le toca: a la izquierda del 0 si backwards, a la derecha si no.
    """

    origin: float
    share: float
    backwards: bool = False
    is_negative: bool = False
    # El 0 lleva una línea: hay valores a los dos lados.
    shows_axis: bool = False


def limit_value(limit: Limit, numbers: Sequence[float], given: float | None) -> float | None:
    """El valor de un extremo. given es lo que da su fórmula. None: no se puede saber."""
    if not numbers:
        return None
    least, most = min(numbers), max(numbers)
    match limit.kind:
        case LimitKind.MIN:
            return least
        case LimitKind.MAX:
            return most
        case LimitKind.AUTO_MIN:
            return min(least, 0.0)
        case LimitKind.AUTO_MAX:
            return max(most, 0.0)
    if given is None:
        return None
    if limit.kind is LimitKind.PERCENT:
        return least + (most - least) * given / 100
    if limit.kind is LimitKind.PERCENTILE:
        return _percentile(sorted(numbers), given / 100)
    return given


def _percentile(numbers: Sequence[float], share: float) -> float:
    place = min(max(share, 0.0), 1.0) * (len(numbers) - 1)
    first = int(place)
    after = numbers[min(first + 1, len(numbers) - 1)]
    return numbers[first] + (after - numbers[first]) * (place - first)


def bar_span(
    bar: DataBar, value: float, low: float, high: float, has_negatives: bool
) -> BarSpan | None:
    """La barra de un valor; None si no tiene largo y no se ve."""
    low, high = min(low, high), max(low, high)
    is_negative = bar.has_axis and value < 0
    if bar.has_axis and low < 0:
        if bar.centered:
            high = max(-low, high)
            low = -high
        if high > 0:
            origin, limit = -low / (high - low), low if value < 0 else high
            share = min(max(value / limit, 0.0), 1.0)
            return BarSpan(origin, share, value < 0, is_negative, has_negatives)
        # Todos negativos: salen de la derecha y no hay eje.
        share = _share(high, value, low, high)
        return BarSpan(1.0, share, True, is_negative) if share else None
    share = _share(value, low, low, high)
    length = bar.shortest + (bar.longest - bar.shortest) * share
    return BarSpan(0.0, length, False, value < 0 and bar.negative is not None) if length else None


def _share(more: float, less: float, low: float, high: float) -> float:
    """Con los dos extremos iguales, todas quedan a la mitad."""
    if high == low:
        return 0.5
    return min(max((more - less) / (high - low), 0.0), 1.0)
