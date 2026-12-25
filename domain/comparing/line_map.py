"""Qué fila (o columna) de una versión es cuál en la otra."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Run:
    """count líneas seguidas que están en las dos versiones, desde old en una y new en la otra."""

    old: int
    new: int
    count: int


@dataclass(frozen=True, slots=True)
class LineMap:
    """
    Los tramos que comparten las dos versiones, en orden. El último sigue hasta el final de la
    hoja: después de lo escrito solo hay líneas vacías. size es cuántas líneas tiene la hoja.
    """

    runs: tuple[Run, ...]
    size: int
    _olds: list[int] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "_olds", [run.old for run in self.runs])

    @classmethod
    def of_pairs(cls, pairs: Iterable[tuple[int, int]], size: int) -> LineMap:
        """De las líneas iguales, en orden y contadas desde 1."""
        runs: list[Run] = []
        for old, new in pairs:
            last = runs[-1] if runs else None
            if last and (last.old + last.count, last.new + last.count) == (old, new):
                runs[-1] = Run(last.old, last.new, last.count + 1)
            else:
                runs.append(Run(old, new, 1))
        return cls.of_runs(runs or [Run(1, 1, 1)], size)

    @classmethod
    def of_runs(cls, runs: Iterable[Run], size: int) -> LineMap:
        *kept, last = [run for run in runs if run.count > 0]
        endless = Run(last.old, last.new, size - max(last.old, last.new) + 1)
        return cls((*kept, endless), size)

    @property
    def is_identity(self) -> bool:
        return len(self.runs) == 1 and self.runs[0].old == self.runs[0].new == 1

    def inverted(self) -> LineMap:
        """De la versión nueva a la vieja."""
        return LineMap(tuple(Run(run.new, run.old, run.count) for run in self.runs), self.size)

    def line(self, number: int) -> int | None:
        """Dónde queda una línea; None si se borró."""
        place = bisect_right(self._olds, number) - 1
        if place < 0:
            return None
        run = self.runs[place]
        step = number - run.old
        return run.new + step if step < run.count else None

    def start(self, number: int) -> int | None:
        """Dónde empieza un rango que empezaba ahí: si esa línea se borró, en la que le sigue."""
        found = self.line(number)
        if found is None:
            place = bisect_right(self._olds, number)
            found = self.runs[place].new if place < len(self.runs) else None
        return found

    def end(self, number: int) -> int | None:
        """Dónde acaba un rango que acababa ahí: si esa línea se borró, en la anterior."""
        found = self.line(number)
        if found is None:
            place = bisect_right(self._olds, number) - 1
            found = self.runs[place].new + self.runs[place].count - 1 if place >= 0 else None
        return found

    def span(self, first: int, last: int) -> tuple[int, int] | None:
        """Dónde queda un tramo, como lo corre Excel; None si no queda nada."""
        if last == self.size and first < last:
            start = 1 if first == 1 else self.start(first)
            return None if start is None else (start, last)
        start, end = self.start(first), self.end(last)
        return None if start is None or end is None or start > end else (start, end)

    def inserted(self) -> list[tuple[int, int]]:
        """La primera y la última de cada grupo de líneas que solo tiene la versión nueva."""
        return self.inverted().removed()

    def removed(self) -> list[tuple[int, int]]:
        """Lo mismo con las que solo tiene la vieja."""
        found, following = [], 1
        for run in self.runs:
            if run.old > following:
                found.append((following, run.old - 1))
            following = run.old + run.count
        return found
