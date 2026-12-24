"""Calcula las fórmulas de las reglas de una hoja: formato condicional y validación de datos."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence

from app.calculation import Calculation
from domain.formulas.inspection import Unsupported, functions_in
from domain.formulas.moving import on_sheet
from domain.formulas.translate import copy_formula
from domain.sheets.cells import Value
from services.formulas.engine import FormulaEngineError

logger = logging.getLogger(__name__)

Spot = tuple[int, int]
Check = Callable[[str], Unsupported | None]

_RX_NUMBER = re.compile(r"-?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?")
_RX_TEXT = re.compile(r'"((?:[^"]|"")*)"')
# Su dirección se cuenta desde la hoja de la regla, y el motor la calcula en otra.
_APART = frozenset({"INDIRECT"})


def constant(text: str) -> Value:
    """El valor de una fórmula que es solo un número, un texto o un lógico; None si no lo es."""
    if _RX_NUMBER.fullmatch(text):
        return float(text)
    if match := _RX_TEXT.fullmatch(text):
        return match[1].replace('""', '"')
    return {"TRUE": True, "FALSE": False}.get(text)


def blocked(text: str, check: Check) -> bool:
    """Si la suite no calcula la fórmula de una regla."""
    return bool(_APART & functions_in(text)) or check(text) is not None


def text_at(text: str, first: Spot, spot: Spot, sheet: str) -> str:
    """La fórmula de una regla, escrita para first, como la lee la celda spot de esa hoja."""
    # Medido: lo que se sale de la hoja vuelve a entrar por el otro lado.
    moved = copy_formula(text, spot[0] - first[0], spot[1] - first[1], wraps=True)
    return on_sheet(moved, sheet)


def results(
    calculation: Calculation, slot: int, formulas: Sequence[tuple[int, int, str]]
) -> list[Value] | None:
    """Lo que da cada fórmula en su celda; None si el motor no puede. No debe quedar nada pendiente."""
    try:
        return calculation.engine.evaluate_apart(slot, formulas)
    except FormulaEngineError as exc:
        # Por una regla no se deja de ver la hoja.
        logger.warning("Una regla no se pudo calcular: %s", type(exc).__name__)
        return None
