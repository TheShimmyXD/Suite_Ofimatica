"""Lo que la ventana ofrece al escribir una fórmula: funciones, nombres, tablas y la autosuma."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from app.workbooks import OpenWorkbook
from domain.formulas.areas import areas_in
from domain.formulas.auto_sum import AutoSum, Total, auto_sum
from domain.formulas.function_help import FUNCTION_HELPS
from domain.sheets.entry import formula_text
from domain.sheets.references import Area
from services.formulas.engine import SupportCheck
from services.ooxml.workbook_reader import FILTER_NAME


@dataclass(frozen=True, slots=True)
class FunctionView:
    """
    forms son las maneras de escribirla, con los argumentos que se pueden dejar entre corchetes.
    english es como la muestra la ventana en una fórmula ya escrita. older: hay otra más nueva y
    va al final. calculated es False si solo la calcula Excel.
    """

    name: str
    english: str
    forms: tuple[tuple[str, ...], ...]
    older: bool
    calculated: bool


@dataclass(frozen=True, slots=True)
class NameView:
    """sheet es la hoja que lo define; None si es de todo el libro."""

    name: str
    sheet: int | None


@dataclass(frozen=True, slots=True)
class TableView:
    """body son sus filas de datos: solo en ellas se puede usar la arroba."""

    name: str
    sheet: int
    columns: tuple[str, ...]
    body: Area


@dataclass(frozen=True, slots=True)
class HelpsView:
    functions: tuple[FunctionView, ...]
    names: list[NameView]
    tables: list[TableView]


@dataclass(frozen=True, slots=True)
class SumDraft:
    """
    La autosuma abierta en su celda, para corregirla. start y end son lo que va elegido del
    texto, y pointed el rango que se puede cambiar con las flechas, si es uno solo.
    """

    row: int
    column: int
    text: str
    start: int
    end: int
    pointed: Area | None


@cache
def _functions() -> tuple[FunctionView, ...]:
    # Saber qué calcula el motor cuesta: se le pregunta una sola vez.
    check = SupportCheck()
    return tuple(
        FunctionView(
            item.name,
            item.english,
            item.forms,
            item.is_older,
            check(f"{item.english}()") is None,
        )
        for item in FUNCTION_HELPS
    )


def helps_of(book: OpenWorkbook) -> HelpsView:
    names = [NameView(item.name, item.sheet) for item in book.names() if not item.hidden]
    tables = [
        TableView(table.name, index, table.columns, table.body) for index, table in book.tables()
    ]
    return HelpsView(_functions(), names, tables)


def auto_sum_of(book: OpenWorkbook, index: int, area: Area, active: tuple[int, int]) -> AutoSum:
    """Lo que hace Alt+= con esa área elegida."""
    return auto_sum(book.sheet(index), area, active, _filtered_areas(book, index))


def sum_draft(total: Total) -> SumDraft:
    text = formula_text(total.text)
    end = len(text) - 1
    start = end - len(";".join(map(str, total.areas)))
    pointed = total.areas[0] if len(total.areas) == 1 else None
    return SumDraft(total.row, total.column, text, start, end, pointed)


def _filtered_areas(book: OpenWorkbook, index: int) -> list[Area]:
    """Los rangos con filtro que esconden alguna fila: los de la hoja y los de sus tablas."""
    sheet = book.sheet(index)
    found = [table.body for table in sheet.tables]
    for name in book.names():
        if name.name == FILTER_NAME and name.sheet == index:
            found += [area for _, area in areas_in(name.text)]
    return [
        area
        for area in found
        if any(sheet.is_row_hidden(row) for row in range(area.top, area.bottom + 1))
    ]
