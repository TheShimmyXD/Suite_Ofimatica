"""Lo que la ventana ofrece mientras se escribe una fórmula: funciones, nombres y tablas."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache

from app.workbooks import OpenWorkbook
from domain.formulas.function_help import FUNCTION_HELPS
from domain.sheets.references import Area
from services.formulas.engine import SupportCheck


@dataclass(frozen=True, slots=True)
class FunctionView:
    """
    forms son las maneras de escribirla, con los argumentos que se pueden dejar entre corchetes.
    older: hay otra más nueva y va al final. calculated es False si solo la calcula Excel.
    """

    name: str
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


@cache
def _functions() -> tuple[FunctionView, ...]:
    # Saber qué calcula el motor cuesta: se le pregunta una sola vez.
    check = SupportCheck()
    return tuple(
        FunctionView(item.name, item.forms, item.is_older, check(f"{item.english}()") is None)
        for item in FUNCTION_HELPS
    )


def helps_of(book: OpenWorkbook) -> HelpsView:
    names = [NameView(item.name, item.sheet) for item in book.names() if not item.hidden]
    tables = [
        TableView(table.name, index, table.columns, table.body) for index, table in book.tables()
    ]
    return HelpsView(_functions(), names, tables)
