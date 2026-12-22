"""La búsqueda aproximada de MATCH, paso a paso como la hace Excel."""

from __future__ import annotations

from collections.abc import Sequence


def approximate_match(value: object, items: Sequence[object], *, descending: bool) -> int | None:
    """
    La posición, desde 1, del último que no se pasa de value; None si no hay ninguno.

    Se salta los de otro tipo. Se comprobó en Excel con 120 listas al azar, casi todas en
    desorden: ahí el resultado depende del camino que sigue la búsqueda.
    """
    return _descending(value, items) if descending else _ascending(value, items)


def _descending(value: object, items: Sequence[object]) -> int | None:
    """Recorre desde el principio y para en el primero menor que value."""
    target, wanted, best = _comparable(value), _kind(value), None
    for position, item in enumerate(items, 1):
        if _kind(item) != wanted:
            continue
        if _comparable(item) < target:
            break
        best = position
        if _comparable(item) == target:
            break
    return best


def _ascending(value: object, items: Sequence[object]) -> int | None:
    """Parte por la mitad, aunque los datos no estén en orden."""
    target, wanted = _comparable(value), _kind(value)
    low, high, best = 0, len(items) - 1, None
    while low <= high:
        middle = (low + high) // 2
        found = next((i for i in range(middle, high + 1) if _kind(items[i]) == wanted), None)
        if found is None:
            high = middle - 1
            continue
        item = _comparable(items[found])
        if item == target:
            while found < high and _same(items[found + 1], target, wanted):
                found += 1
            return found + 1
        if item < target:
            best, low = found + 1, found + 1
        else:
            high = middle - 1
    return best


def _kind(value: object) -> type | None:
    """El lógico va aparte del número, aunque en Python sea uno."""
    if isinstance(value, bool):
        return bool
    return float if isinstance(value, int | float) else str if isinstance(value, str) else None


def _comparable(value: object) -> object:
    return value.casefold() if isinstance(value, str) else value


def _same(item: object, target: object, wanted: type | None) -> bool:
    return _kind(item) == wanted and _comparable(item) == target
