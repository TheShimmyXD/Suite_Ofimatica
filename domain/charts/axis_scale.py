"""
La escala que Excel pone sola en el eje de valores. Medida en tests/fixtures/excel_axes.json.

Deja aire por encima del mayor (un veinteavo de lo que abarca el eje) y arranca en 0, salvo que
los datos queden todos lejos de él: entonces baja media diferencia desde el menor.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass

# Si la diferencia es menor que esta parte del mayor, el eje no arranca en 0.
_FAR_FROM_ZERO = 1 / 6
_AIR = 0.05
_STEPS = (1.0, 2.0, 5.0)
# Con cuántos pasos se queda Excel aunque quepan más, y lo que pide cada uno, en puntos: ajustado
# a 927 ejes con letra de 8 a 16.
MOST_STEPS = 10
_LOST, _LINE, _TIGHT = 8.0, 1.56, 3.0
# Acostado: lo que ocupa un paso y lo que separa dos números, en alturas de letra.
_ACROSS, _APART = 3.6, 0.55
# Lo que se perdona al comparar con un múltiplo del paso.
_CLOSE = 1e-9


@dataclass(frozen=True, slots=True)
class Scale:
    """De dónde a dónde va un eje y cada cuánto lleva una marca."""

    low: float
    high: float
    step: float

    def marks(self) -> tuple[float, ...]:
        count = math.floor((self.high - self.low) / self.step + _CLOSE)
        # Redondeado a la cifra del paso: 0.1 * 3 no es 0.3.
        digits = max(0, 2 - math.floor(math.log10(self.step)))
        return tuple(
            round(self.low + place * self.step, digits) + 0.0 for place in range(count + 1)
        )

    def share(self, value: float) -> float:
        """Dónde queda un valor, de 0 (el mínimo) a 1 (el máximo)."""
        return (value - self.low) / (self.high - self.low)


def most_steps(length: float, size: float) -> int:
    """Cuántos pasos admite Excel en un eje vertical. El largo y la letra van en puntos."""
    room = (length - _LOST) / max(size * _LINE - _TIGHT, 1.0)
    return min(max(math.floor(room), 1), MOST_STEPS)


def most_steps_across(length: float, size: float, label: float = 0.0) -> int:
    """
    Lo mismo en un eje acostado. label es el ancho del número más largo, en puntos: solo cuenta
    si no cabe en lo que cada paso ocupa de todas formas.
    """
    return min(max(math.floor(length / max(size * _ACROSS, label + size * _APART)), 1), MOST_STEPS)


def automatic_scale(low: float, high: float, most: int, *, by_points: bool = False) -> Scale:
    """
    La escala de unos datos que van de low a high si se admiten most pasos. El tope se compara con
    el tramo antes de redondearlo. by_points es la de un gráfico de dispersión, que lejos de 0 deja
    abajo el mismo aire que arriba.
    """
    if low == high == 0:
        return Scale(0.0, 1.0, next(step for step in steps() if 1 / step <= most + _CLOSE))
    start, end = _ends(low, high)
    if by_points:
        air = (high - low) * _AIR
        start, end = low - air if start > 0 else start, high + air if end < 0 else end
    step = next(step for step in steps(end - start) if (end - start) / step <= most + _CLOSE)
    bottom = math.floor(start / step + _CLOSE) * step
    return Scale(bottom, math.ceil(end / step - _CLOSE) * step, step)


def _ends(low: float, high: float) -> tuple[float, float]:
    """Hasta dónde tiene que llegar el eje, antes de redondear al paso."""
    if high <= 0:
        start, end = _ends(-high, -low)
        return -end, -start
    if low < 0:
        air = (high - low) * _AIR
        return low - air, high + air
    if low == high or (high - low) / high > _FAR_FROM_ZERO:
        return 0.0, high + high * _AIR
    return low - (high - low) / 2, high + (high - low) * _AIR


def steps(span: float = 1.0) -> Iterator[float]:
    """Los pasos posibles, de menor a mayor: 1, 2 y 5 en cada potencia de diez."""
    power = math.floor(math.log10(span)) - 2
    while True:
        for digit in _STEPS:
            yield digit * 10.0**power
        power += 1
