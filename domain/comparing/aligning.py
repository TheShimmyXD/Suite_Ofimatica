"""
Empareja las filas (o columnas) de dos versiones, aunque se hayan insertado, borrado o editado.

Cada línea es el conjunto de lo que tiene escrito. Primero se emparejan las iguales y, entre
ellas, las que más se parecen. Una línea solo cuenta como insertada o borrada si corrió a otras.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from collections.abc import Hashable, Iterator, Sequence

from domain.comparing.line_map import LineMap

Line = frozenset[tuple[int, int]]
Pair = tuple[int, int]
# Las cuatro esquinas del trozo que falta emparejar: old desde y hasta, new desde y hasta.
Gap = tuple[int, int, int, int]

# Comparar todas con todas solo sale a cuenta en un trozo de este tamaño.
_MAX_PAIRS = 60_000
# Lo que cuesta dar una línea por insertada o borrada; emparejar dos que no se parecen cuesta 1.
# Más de la mitad: dos ediciones seguidas no son una fila borrada y otra insertada.
_ALONE = 0.75
# Lo que sobra después de la última pareja, al final de la hoja, no corrió a nadie: se escribió
# (o se borró) en filas vacías.
_AT_THE_END = 0.5
# De una línea más larga se compara una parte: basta para saber si se parecen.
_LONG = 512
_SAMPLE = 8


def align(old: Sequence[Line], new: Sequence[Line], size: int) -> LineMap:
    """old y new son las líneas de cada versión, desde la primera, con las vacías en medio."""
    pairs: list[Pair] = []
    pending: list[Gap] = [(0, len(old), 0, len(new))]
    while pending:
        gap = _without_equal_ends(old, new, pending.pop(), pairs)
        old_from, old_to, new_from, new_to = gap
        if old_from == old_to or new_from == new_to:
            continue
        if (old_to - old_from) * (new_to - new_from) <= _MAX_PAIRS:
            pairs += _closest(old, new, gap)
            continue
        anchors = _anchors(old, new, gap)
        if not anchors:
            pairs += zip(range(old_from, old_to), range(new_from, new_to), strict=False)
            continue
        pairs += anchors
        pending += _between(anchors, gap)
    return LineMap.of_pairs(((a + 1, b + 1) for a, b in sorted(pairs)), size)


def increasing(items: Sequence[int]) -> list[int]:
    """Las posiciones de la serie creciente más larga."""
    tails: list[int] = []
    ends: list[int] = []
    before: list[int] = []
    for place, item in enumerate(items):
        rank = bisect_left(tails, item)
        before.append(ends[rank - 1] if rank else -1)
        if rank == len(tails):
            tails.append(item)
            ends.append(place)
        else:
            tails[rank], ends[rank] = item, place
    found, place = [], ends[-1] if ends else -1
    while place >= 0:
        found.append(place)
        place = before[place]
    return found[::-1]


def likeness(old: Line, new: Line) -> float:
    """De 0 (nada en común) a 1 (iguales)."""
    if old == new:
        return 1.0
    if not old or not new:
        return 0.0
    longest = max(len(old), len(new))
    if longest > _LONG:
        old, new = _sampled(old), _sampled(new)
        longest = max(len(old), len(new), 1)
    return len(old & new) / longest


def _sampled(line: Line) -> Line:
    return frozenset(item for item in line if hash(item) % _SAMPLE == 0)


def _without_equal_ends(
    old: Sequence[Line], new: Sequence[Line], gap: Gap, pairs: list[Pair]
) -> Gap:
    """El trozo sin las líneas iguales con que empieza y acaba, que van a pairs."""
    old_from, old_to, new_from, new_to = gap
    while old_from < old_to and new_from < new_to and old[old_from] == new[new_from]:
        pairs.append((old_from, new_from))
        old_from, new_from = old_from + 1, new_from + 1
    while old_from < old_to and new_from < new_to and old[old_to - 1] == new[new_to - 1]:
        old_to, new_to = old_to - 1, new_to - 1
        pairs.append((old_to, new_to))
    return old_from, old_to, new_from, new_to


def _closest(old: Sequence[Line], new: Sequence[Line], gap: Gap) -> list[Pair]:
    """Las parejas que menos cambios piden en total."""
    old_from, old_to, new_from, new_to = gap
    height, width = old_to - old_from, new_to - new_from
    is_last = old_to == len(old) and new_to == len(new)
    costs = [step * _ALONE for step in range(width + 1)]
    # Por cada línea de old, cómo se llegó a cada una de new: 0 pareja, 1 borrada, 2 insertada.
    ways: list[bytearray] = []
    # Lo que cuesta cada comienzo de old contra todo new.
    ends = [costs[-1]]
    for a in range(old_from, old_to):
        row, way = [costs[0] + _ALONE], bytearray(b"\x01")
        for step in range(width):
            paired = costs[step] + 1 - likeness(old[a], new[new_from + step])
            removed, inserted = costs[step + 1] + _ALONE, row[step] + _ALONE
            best = min(paired, removed, inserted)
            row.append(best)
            way.append(0 if best == paired else 1 if best == removed else 2)
        costs = row
        ways.append(way)
        ends.append(row[-1])
    a, b = _best_end(ends, costs) if is_last else (height, width)
    found = []
    while a > 0 and b > 0:
        way = ways[a - 1][b]
        if way == 0:
            found.append((old_from + a - 1, new_from + b - 1))
        a, b = a - (way != 2), b - (way != 1)
    return found[::-1]


def _best_end(ends: Sequence[float], costs: Sequence[float]) -> Pair:
    """Hasta dónde llegan las parejas, si lo que sobra de una de las dos va después de todas."""
    height, width = len(ends) - 1, len(costs) - 1
    options = [
        *((cost + (height - a) * _AT_THE_END, (a, width)) for a, cost in enumerate(ends)),
        *((cost + (width - b) * _AT_THE_END, (height, b)) for b, cost in enumerate(costs)),
    ]
    return min(options)[1]


def _anchors(old: Sequence[Line], new: Sequence[Line], gap: Gap) -> list[Pair]:
    """Parejas seguras en un trozo grande: líneas únicas o, si no hay, con algo escrito único."""
    old_from, old_to, new_from, new_to = gap
    in_old = _once((line, a) for a in range(old_from, old_to) if (line := old[a]))
    in_new = _once((line, b) for b in range(new_from, new_to) if (line := new[b]))
    pairs = [(a, in_new[line]) for line, a in in_old.items() if line in in_new]
    if not pairs:
        cells_old = _once((item, a) for a in range(old_from, old_to) for item in old[a])
        cells_new = _once((item, b) for b in range(new_from, new_to) for item in new[b])
        votes: dict[int, Counter[int]] = defaultdict(Counter)
        for item, a in cells_old.items():
            if item in cells_new:
                votes[a][cells_new[item]] += 1
        pairs = [
            (a, min(found, key=lambda b, found=found: (-found[b], b))) for a, found in votes.items()
        ]
    pairs.sort()
    return [pairs[place] for place in increasing([b for _, b in pairs])]


def _once(items: Iterator[tuple[Hashable, int]]) -> dict[Hashable, int]:
    """Lo que sale una sola vez, con su línea."""
    found: dict[Hashable, int] = {}
    repeated: set[Hashable] = set()
    for item, line in items:
        if item in found:
            repeated.add(item)
        else:
            found[item] = line
    return {item: line for item, line in found.items() if item not in repeated}


def _between(anchors: Sequence[Pair], gap: Gap) -> Iterator[Gap]:
    """Los trozos que quedan entre las parejas."""
    old_from, old_to, new_from, new_to = gap
    for a, b in [*anchors, (old_to, new_to)]:
        yield old_from, a, new_from, b
        old_from, new_from = a + 1, b + 1
