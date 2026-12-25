"""
Dónde entraron o salieron las líneas cuando al lado hay otras iguales.

Si entre tres filas vacías aparece una cuarta, por lo escrito no se sabe cuál es la nueva. Lo
dicen las fórmulas, que al insertar se corrieron, y el formato de las filas vecinas.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence

from domain.comparing.aligning import Line
from domain.comparing.line_map import LineMap, Run

# Hasta dónde se busca a cada lado.
_REACH = 200
_EMPTY: Line = frozenset()

# Por cada borde de un rango: si es donde acaba, su línea vieja y la nueva.
Marks = Counter[tuple[bool, int, int]]


def settle(
    moved: LineMap,
    old: Sequence[Line],
    new: Sequence[Line],
    marks: Marks,
    looks_equal: Callable[[int, int], bool],
) -> LineMap:
    """El mismo mapa con cada grupo de líneas nuevas o borradas en el sitio que mejor explica todo."""
    runs = list(moved.runs)
    for place in range(len(runs) - 1):
        before, after = runs[place], runs[place + 1]
        up, down = _reach_up(before, after, old, new), _reach_down(before, after, old, new)
        if up == down == 0:
            continue
        first = min(after.old - up, before.old + before.count) - 1
        last = max(after.old, before.old + before.count + down) + 1
        near = [(mark, count) for mark, count in marks.items() if first <= mark[1] <= last]

        def cost(
            step: int, before: Run = before, after: Run = after, near: list = near,
            lines: range = range(first, last + 1),
        ) -> int:  # fmt: skip
            tried = LineMap(_slid(before, after, step), moved.size)
            wrong = sum(
                count
                for (is_end, line, found), count in near
                if (tried.end(line) if is_end else tried.start(line)) != found
            )
            return wrong + sum(
                not looks_equal(line, place)
                for line in lines
                if line > 0 and (place := tried.line(line)) is not None
            )

        best = min(range(-up, down + 1), key=lambda step, cost=cost: (cost(step), abs(step)))
        runs[place], runs[place + 1] = _moved_edge(before, after, best)
    return LineMap.of_runs(runs, moved.size)


def _moved_edge(before: Run, after: Run, step: int) -> tuple[Run, Run]:
    """Las step primeras líneas de after pasan a before; al revés si step es negativo."""
    return (
        Run(before.old, before.new, before.count + step),
        Run(after.old + step, after.new + step, after.count - step),
    )


def _slid(before: Run, after: Run, step: int) -> tuple[Run, ...]:
    return tuple(run for run in _moved_edge(before, after, step) if run.count > 0)


def _reach_up(before: Run, after: Run, old: Sequence[Line], new: Sequence[Line]) -> int:
    step = 0
    while step < min(before.count, _REACH) and (
        _line(old, after.old - step - 1) == _line(new, after.new - step - 1)
    ):
        step += 1
    return step


def _reach_down(before: Run, after: Run, old: Sequence[Line], new: Sequence[Line]) -> int:
    step, first_old, first_new = 0, before.old + before.count, before.new + before.count
    while (
        step < min(after.count - 1, _REACH)
        and max(first_old - len(old), first_new - len(new)) + step <= 0
        and _line(old, first_old + step) == _line(new, first_new + step)
    ):
        step += 1
    return step


def _line(lines: Sequence[Line], number: int) -> Line:
    return lines[number - 1] if 1 <= number <= len(lines) else _EMPTY
