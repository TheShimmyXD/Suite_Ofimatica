"""Formato condicional: qué celdas cumplen una regla y cómo se ven.

Medido en Excel el 2026-12-23 (tests/fixtures/excel_rules.json).
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum

from domain.conditional.bars import DataBar
from domain.sheets.cells import CellError, Value
from domain.sheets.references import Area
from domain.sheets.styles import Border, CellStyle, Color, ColorKind, Fill, Font, Side

# Dos números que coinciden en 15 cifras son iguales para Excel.
_DIGITS = 15
_WHITE = Color(ColorKind.RGB, "FFFFFFFF")


class RuleKind(Enum):
    """Los tipos que la suite muestra, con el nombre que les da el archivo."""

    COMPARISON = "cellIs"
    FORMULA = "expression"
    REPEATED = "duplicateValues"
    BAR = "dataBar"


@dataclass(frozen=True, slots=True)
class FontChange:
    """Lo que una regla cambia de la letra. None: lo deja como está."""

    bold: bool | None = None
    italic: bool | None = None
    strike: bool | None = None
    # "none" quita el subrayado.
    underline: str | None = None
    color: Color | None = None


@dataclass(frozen=True, slots=True)
class LookChange:
    """El formato de una regla (dxf). None: lo deja como está."""

    font: FontChange = FontChange()
    # Al revés que en una celda, background es el color de un relleno liso.
    fill: Fill | None = None
    left: Side | None = None
    right: Side | None = None
    top: Side | None = None
    bottom: Side | None = None
    number_format: str | None = None


@dataclass(frozen=True, slots=True)
class Rule:
    """
    Una regla de una hoja. formulas están escritas para la primera celda de areas: la fila y la
    columna menores entre todas.
    """

    kind: RuleKind
    areas: tuple[Area, ...]
    priority: int
    stops: bool = False
    look: LookChange = LookChange()
    operator: str = ""
    formulas: tuple[str, ...] = ()
    bar: DataBar | None = None

    def covers(self, row: int, column: int) -> bool:
        return any(
            area.top <= row <= area.bottom and area.left <= column <= area.right
            for area in self.areas
        )


@dataclass(frozen=True, slots=True)
class SheetRules:
    """Las reglas de una hoja, de la que manda a la última, y los tipos que no se muestran."""

    rules: tuple[Rule, ...] = ()
    unsupported: tuple[str, ...] = ()


# -- Qué celdas cumplen ----------------------------------------


def is_met(value: Value) -> bool:
    """Si el resultado de la fórmula de una regla cuenta como verdadero. Un texto, nunca."""
    return isinstance(value, bool | float | int) and bool(value)


def compares(value: Value, operator: str, operands: Sequence[Value]) -> bool:
    """Si una celda cumple una regla de comparación. Un error no cumple ninguna."""
    if isinstance(value, CellError) or any(isinstance(item, CellError) for item in operands):
        return False
    # Una referencia a una celda vacía vale 0; la celda que se mira, 0 o texto vacío.
    signs = [_order(value, 0.0 if item is None else item) for item in operands]
    if operator in ("between", "notBetween"):
        # Los extremos valen en cualquier orden: dentro es no quedar del mismo lado de los dos.
        inside = signs[0] * signs[1] <= 0
        return inside if operator == "between" else not inside
    return _TESTS[operator](signs[0])


_TESTS: dict[str, Callable[[int], bool]] = {
    "equal": lambda sign: sign == 0,
    "notEqual": lambda sign: sign != 0,
    "greaterThan": lambda sign: sign > 0,
    "greaterThanOrEqual": lambda sign: sign >= 0,
    "lessThan": lambda sign: sign < 0,
    "lessThanOrEqual": lambda sign: sign <= 0,
}
OPERATORS = frozenset(_TESTS) | {"between", "notBetween"}


def _order(value: Value, other: Value) -> int:
    """-1, 0 o 1: un número va antes que un texto, y un texto antes que un valor lógico."""
    if value is None:
        value = "" if isinstance(other, str) else False if isinstance(other, bool) else 0.0
    mine, its = _sort_key(value), _sort_key(other)
    return (mine > its) - (mine < its)


def _sort_key(value: Value) -> tuple[int, object]:
    if isinstance(value, bool):
        return 2, value
    if isinstance(value, str):
        return 1, _text_key(value)
    return 0, rounded(value)


def _text_key(text: str) -> tuple[str, str]:
    """Primero las letras sin tilde y después las tildes, sin distinguir mayúsculas."""
    whole = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in whole if not unicodedata.combining(c)), whole


def rounded(number: float) -> float:
    """El número con las cifras que Excel compara."""
    return float(f"{number:.{_DIGITS}g}")


def find_repeated(
    values: Iterable[tuple[tuple[int, int], Value]], as_number: Callable[[str], float | None]
) -> set[tuple[int, int]]:
    """
    Las celdas cuyo valor está más de una vez. as_number dice qué número es un texto: "1" y 1
    se repiten. Un texto con comodines cuenta los que coinciden con él.
    """
    keys = {spot: _repeated_key(value, as_number) for spot, value in values}
    counts = Counter(key for key in keys.values() if key is not None)
    found = {spot for spot, key in keys.items() if key is not None and counts[key] > 1}
    texts = {key[1]: count for key, count in counts.items() if key[0] == "text"}
    for spot, key in keys.items():
        if key is None or key[0] != "text" or not re.search(r"[*?]", key[1]):
            continue
        pattern = _wildcards(key[1])
        if sum(count for text, count in texts.items() if pattern.fullmatch(text)) > 1:
            found.add(spot)
    return found


def _repeated_key(
    value: Value, as_number: Callable[[str], float | None]
) -> tuple[str, object] | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "logical", value
    if isinstance(value, CellError):
        return "error", value.code
    if isinstance(value, str):
        number = as_number(value)
        return ("text", value.casefold()) if number is None else ("number", rounded(number))
    return "number", rounded(value)


def _wildcards(text: str) -> re.Pattern[str]:
    """* es cualquier texto, ? una letra y ~ quita lo especial del que sigue."""
    parts = re.findall(r"~[*?~]|.", text, re.DOTALL)
    special = {"*": ".*", "?": "."}
    return re.compile("".join(special.get(p) or re.escape(p[-1]) for p in parts), re.DOTALL)


# -- Cómo se ven -----------------------------------------------


def changed_style(style: CellStyle, looks: Sequence[LookChange]) -> CellStyle:
    """El estilo de una celda con las reglas que cumple, de la que manda a la última."""
    if not looks:
        return style
    number = _first(look.number_format for look in looks)
    changed = replace(
        style,
        font=_font(style.font, [look.font for look in looks]),
        fill=_fill(style.fill, [look.fill for look in looks if look.fill is not None]),
        border=_border(style.border, looks),
    )
    if number is None:
        return changed
    return replace(
        changed, number_format=number, number_format_id=-1, number_format_is_builtin=False
    )


def _first[T](items: Iterable[T | None]) -> T | None:
    """Cada propiedad la pone la primera regla que la trae."""
    return next((item for item in items if item is not None), None)


def _font(font: Font, changes: Sequence[FontChange]) -> Font:
    found: Mapping[str, object] = {
        name: _first(getattr(change, name) for change in changes)
        for name in ("bold", "italic", "strike", "underline", "color")
    }
    result = replace(font, **{name: value for name, value in found.items() if value is not None})
    return replace(result, underline=None) if result.underline == "none" else result


def _fill(fill: Fill, changes: Sequence[Fill]) -> Fill:
    """El patrón, el fondo y la trama se toman por separado: pueden venir de tres reglas."""
    if not changes:
        return fill
    if changes[0].gradient is not None:
        return changes[0]
    own = None if fill.pattern in (None, "none") else fill.pattern
    pattern = _first(change.pattern for change in changes) or own or "solid"
    if pattern == "none":
        return Fill()
    # En una celda, el color de un relleno liso es el de la trama; en una regla, el del fondo.
    back, ink = fill.background, fill.foreground
    if own == "solid":
        back, ink = ink, back
    back = _first(change.background for change in changes) or back
    ink = _first(change.foreground for change in changes) or ink
    if pattern == "solid":
        return Fill(pattern, _WHITE if back is None or back.kind is ColorKind.AUTO else back)
    return Fill(pattern, ink, back)


def _border(border: Border, looks: Sequence[LookChange]) -> Border:
    return Border(
        *(
            _first(getattr(look, side) for look in looks) or getattr(border, side)
            for side in ("left", "right", "top", "bottom")
        )
    )
