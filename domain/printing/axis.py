"""Dónde empieza cada fila, o cada columna, en el papel."""

from __future__ import annotations

from collections.abc import Callable


class Axis:
    """También las que no van en la página: hacia atrás se cuenta desde la primera."""

    def __init__(self, first: int, start: float, size_of: Callable[[int], int]) -> None:
        self._starts = {first: start}
        self._low = self._high = first
        self.size = size_of

    def start(self, number: int) -> float:
        while self._high < number:
            at = self._starts[self._high]
            self._high += 1
            self._starts[self._high] = at + self.size(self._high - 1)
        while self._low > number:
            at = self._starts[self._low]
            self._low -= 1
            self._starts[self._low] = at - self.size(self._low)
        return self._starts[number]

    def reaching(self, first: int, point: float, most: int) -> int:
        """La línea en que cae ese punto, desde first y sin pasar de most."""
        # Los puntos salen de sumas con decimales: uno en el comienzo de una línea es de ella.
        while first < most and self.start(first + 1) <= point + _SLACK:
            first += 1
        return first


_SLACK = 0.01
