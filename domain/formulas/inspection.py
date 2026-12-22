"""Mira el texto de las fórmulas: qué funciones y nombres usan, y cuáles no se pueden calcular."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from enum import Enum

from domain.sheets.cells import Formula, FormulaKind, Sheet

_RX_TEXT = re.compile(r'"(?:[^"]|"")*"')
# [1] es el primer libro enlazado. Ventas[1] es una columna: por eso no puede ir tras una palabra.
_RX_OTHER_WORKBOOK = re.compile(r"(?:(?<![\w\]])\[\d+\][\w.:]*|'\[\d+\](?:[^']|'')*')!")
_RX_NOT_WORDS = re.compile(r"'(?:[^']|'')*'|\[(?:[^\[\]]|\[[^\[\]]*\])*\]")
_RX_WORD = re.compile(r"([^\W\d][\w.\\?]*|\\[\w.\\?]*)(\(|!)?")
# Excel lo antepone a las funciones posteriores a 2007; en pantalla no se ve.
_RX_NEWER = re.compile(r"^(?:_XLFN\.|_XLWS\.)+")


class Problem(Enum):
    FUNCTION = "función sin soporte"
    NAME = "nombre que no se puede calcular"
    OTHER_WORKBOOK = "referencia a otro libro"
    MALFORMED = "fórmula mal escrita"
    DATA_TABLE = "tabla de datos"


@dataclass(frozen=True, slots=True)
class Unsupported:
    """Por qué una fórmula no se calcula. detail es la función o el nombre, si lo hay."""

    problem: Problem
    detail: str = ""

    def __str__(self) -> str:
        return f"{self.problem.value} {self.detail}".rstrip()


def functions_in(text: str) -> set[str]:
    """Funciones que usa, en mayúsculas y con el prefijo que traigan en el archivo."""
    return {word.upper() for word, after in _words(text) if after == "("}


def names_in(text: str) -> set[str]:
    """Palabras que pueden ser un nombre definido, en mayúsculas. Incluye celdas como A1."""
    return {word.upper() for word, after in _words(text) if not after}


def uses_other_workbook(text: str) -> bool:
    return _RX_OTHER_WORKBOOK.search(_RX_TEXT.sub('""', text)) is not None


def linked_books_in(text: str) -> set[int]:
    """Números de los libros enlazados que usa: [2]Hoja1!A1 es el segundo."""
    found = _RX_OTHER_WORKBOOK.findall(_RX_TEXT.sub('""', text))
    return {int(match[match.index("[") + 1 : match.index("]")]) for match in found}


def shown_name(function: str) -> str:
    """La función como la escribe el usuario: _XLFN.XLOOKUP es XLOOKUP."""
    return _RX_NEWER.sub("", function)


def formulas_in(sheet: Sheet) -> Iterator[tuple[tuple[int, int], Formula, str]]:
    """Posición, fórmula y texto. A las de un grupo compartido les da el de su primera celda."""
    groups = {
        cell.formula.group: cell.formula.text
        for cells in sheet.rows.values()
        for cell in cells.values()
        if cell.formula is not None
        and cell.formula.kind is FormulaKind.SHARED
        and cell.formula.text
    }
    for row, cells in sheet.rows.items():
        for column, cell in cells.items():
            formula = cell.formula
            if formula is None:
                continue
            shared = formula.kind is FormulaKind.SHARED
            yield (row, column), formula, groups.get(formula.group, "") if shared else formula.text


def find_unsupported(
    sheet: Sheet, why: Callable[[str], Unsupported | None]
) -> dict[tuple[int, int], Unsupported]:
    """Celdas cuya fórmula no se puede calcular. why juzga un texto y puede recordar los vistos."""
    found = {}
    for position, formula, text in formulas_in(sheet):
        if formula.kind is FormulaKind.DATA_TABLE:
            found[position] = Unsupported(Problem.DATA_TABLE)
        elif reason := why(text):
            found[position] = reason
    return found


def _words(text: str) -> list[tuple[str, str]]:
    """Cada palabra con lo que la sigue: ( si es función, ! si es hoja."""
    clean = _RX_NOT_WORDS.sub(" ", _RX_TEXT.sub('""', text))
    return _RX_WORD.findall(clean)
