"""
Qué celdas usa la fórmula de una regla por su valor.

Con "Omitir blancos", si una de ellas está vacía Excel deja pasar todo. No cuentan las que van en
un rango ni las que una función recibe como referencia: SUMA(A3) no, A3+1 sí. De un nombre
cuentan todas sus celdas, vaya donde vaya. Medido en tests/fixtures/excel_validation.json.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass

_CELL = r"\$?[A-Za-z]{1,3}\$?[1-9][0-9]*(?![\w.(!])"
_SHEET = r"(?:'(?:[^']|'')+'|[^\W\d][\w.]*)!"
_RX_TOKEN = re.compile(
    rf"""(?P<text>"(?:[^"]|"")*")
    |(?P<range>(?:{_SHEET})?(?:{_CELL}:{_CELL}|\$?[A-Za-z]{{1,3}}:\$?[A-Za-z]{{1,3}}(?![\w.(])|\$?\d+:\$?\d+))
    |(?P<cell>(?:{_SHEET})?{_CELL})
    |(?P<function>[^\W\d][\w.]*)\(
    |(?P<name>(?:{_SHEET})?[^\W\d][\w.\\]*)
    |(?P<brackets>\[(?:[^\[\]]|\[[^\[\]]*\])*\])
    |(?P<open>\()|(?P<close>\))|(?P<comma>,)|(?P<space>\s+)|(?P<other>.)""",
    re.VERBOSE | re.DOTALL,
)
_LOGICALS = frozenset({"TRUE", "FALSE"})


def _every(_place: int) -> bool:
    return True


# Qué argumentos recibe cada función como referencia, contados desde 0.
_TAKES_REFERENCE: dict[str, Callable[[int], bool]] = {
    **dict.fromkeys(
        ("SUM", "AVERAGE", "AVERAGEA", "COUNT", "COUNTA", "COUNTBLANK", "MAX", "MAXA", "MIN")
        + ("MINA", "PRODUCT", "SUMPRODUCT", "AND", "OR", "ROW", "ROWS", "COLUMN", "COLUMNS"),
        _every,
    ),
    **dict.fromkeys(("OFFSET", "INDEX", "COUNTIF"), lambda place: place == 0),
    **dict.fromkeys(("VLOOKUP", "HLOOKUP", "MATCH"), lambda place: place == 1),
    **dict.fromkeys(("LOOKUP", "IF"), lambda place: place in (1, 2)),
    "SUMIF": lambda place: place != 1,
    "COUNTIFS": lambda place: place % 2 == 0,
    "SUMIFS": lambda place: place == 0 or place % 2 == 1,
}


@dataclass(slots=True)
class _Call:
    """Una función o un paréntesis abierto, y en qué argumento va."""

    function: str
    place: int = 0


def cited_cells(formula: str) -> list[str]:
    """Las celdas sueltas que usa por su valor, como están escritas."""
    tokens = list(_tokens(formula))
    calls, found = [_Call("")], []
    for number, (kind, text) in enumerate(tokens):
        if kind in ("function", "open"):
            calls.append(_Call(text.upper() if kind == "function" else ""))
        elif kind == "close" and len(calls) > 1:
            calls.pop()
        elif kind == "comma":
            calls[-1].place += 1
        elif kind == "cell":
            before = tokens[number - 1][0] if number else ""
            after = tokens[number + 1][0] if number + 1 < len(tokens) else ""
            is_whole = before in ("function", "comma") and after in ("comma", "close")
            takes = _TAKES_REFERENCE.get(calls[-1].function)
            if not (is_whole and takes and takes(calls[-1].place)):
                found.append(text)
    return found


def cited_names(formula: str) -> list[str]:
    """Los nombres definidos que usa, con su hoja si la llevan."""
    return [
        text for kind, text in _tokens(formula) if kind == "name" and text.upper() not in _LOGICALS
    ]


def _tokens(formula: str) -> Iterator[tuple[str, str]]:
    for match in _RX_TOKEN.finditer(formula):
        if match.lastgroup != "space":
            yield match.lastgroup, match[match.lastgroup]
