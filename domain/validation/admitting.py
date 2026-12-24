"""
Qué admite Excel en una celda con validación de datos.

Medido el 2026-12-24 (tests/fixtures/excel_validation.json).
"""

from __future__ import annotations

from collections.abc import Sequence

from domain.conditional.rules import compares, is_met
from domain.formulas.spanish import FALSE, TRUE, number_to_text
from domain.sheets.cells import CellError, Value
from domain.validation.rules import CheckKind, Validation

_NUMBERS = frozenset({CheckKind.WHOLE, CheckKind.DECIMAL, CheckKind.DATE, CheckKind.TIME})


def admits(
    rule: Validation,
    value: Value,
    operands: Sequence[Value] = (),
    listed: Sequence[Value] = (),
    *,
    cites_blank: bool = False,
) -> bool:
    """
    Si un valor cumple la regla. operands son los resultados de sus fórmulas; listed, lo que hay
    en las celdas de donde sale su lista. cites_blank es que una fórmula usa una celda vacía.
    """
    if rule.kind is CheckKind.ANY or (value is None and rule.allows_blank):
        return True
    # Con "Omitir blancos", una celda vacía en la regla la deja sin efecto.
    is_open = cites_blank and rule.allows_blank
    if rule.kind in _NUMBERS:
        number = 0.0 if value is None else value
        if not _is_number(number, whole=rule.kind is CheckKind.WHOLE):
            return False
        return is_open or _compares(number, rule.operator, operands)
    if is_open:
        return True
    if rule.kind is CheckKind.CUSTOM:
        return bool(operands) and is_met(operands[0])
    if rule.kind is CheckKind.LENGTH:
        text = shown_plain(value)
        return text is not None and _compares(float(len(text)), rule.operator, operands)
    if rule.items is not None:
        # Una lista escrita en la regla se compara como texto, y distingue mayúsculas.
        text = shown_plain(value)
        return bool(text) and text.strip(" ") in {item.strip(" ") for item in rule.items}
    return any(_is_same(value, item) for item in listed)


def shown_plain(value: Value) -> str | None:
    """El valor como texto, sin su formato; None si es un error."""
    if value is None:
        return ""
    if isinstance(value, CellError):
        return None
    if isinstance(value, bool):
        return TRUE if value else FALSE
    return value if isinstance(value, str) else number_to_text(value)


def _is_number(value: Value, *, whole: bool) -> bool:
    """Un valor lógico también pasa; un número escrito como texto, no."""
    if isinstance(value, bool):
        return True
    return isinstance(value, float | int) and (not whole or float(value).is_integer())


def _compares(value: float | bool, operator: str, operands: Sequence[Value]) -> bool:
    if isinstance(value, bool):
        # Una celda vacía vale lo que le convenga al otro lado: 0 o FALSO.
        operands = [False if item is None else item for item in operands]
    if any(isinstance(item, CellError) for item in operands):
        return False
    if operator not in ("between", "notBetween"):
        return len(operands) > 0 and compares(value, operator, operands[:1])
    if len(operands) < 2:
        return False
    # Al revés que en el formato condicional, con los extremos cambiados no entra nada.
    low, high = operands[:1], operands[1:2]
    inside = compares(value, "greaterThanOrEqual", low) and compares(value, "lessThanOrEqual", high)
    return inside if operator == "between" else not inside


def _is_same(value: Value, item: Value) -> bool:
    """Si un valor es el de una celda de la lista. No distingue mayúsculas, sí tildes y tipos."""
    if value is None or isinstance(value, CellError):
        return False
    if isinstance(value, str) and isinstance(item, str):
        return value.casefold() == item.casefold()
    return type(value) is type(item) and value == item
