"""Las tablas de una hoja cuando entran o salen filas o columnas."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from domain.formulas.translate import translate
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from services.ooxml.structure.sheet_cells import (
    Change,
    cell_at,
    clear_cell,
    write_formula,
    write_text,
)
from services.ooxml.structure.sheet_parts import is_left_empty, shift_sort
from services.ooxml.xml_tree import Node, Tree, new_node

_NEW_COLUMN = "Columna"
_FORMULAS = frozenset(("calculatedColumnFormula", "totalsRowFormula"))


@dataclass(slots=True)
class TablePart:
    """Una tabla del archivo. lost son las columnas que se le borran."""

    part: str
    tree: Tree
    is_gone: bool = False
    lost: list[str] = field(default_factory=list)

    @property
    def root(self) -> Node:
        return self.tree.root

    @property
    def name(self) -> str:
        return self.root.get("displayName") or self.root.get("name")

    @property
    def area(self) -> Area:
        return Area.parse(self.root.get("ref"))

    @property
    def header(self) -> int:
        return int(self.root.get("headerRowCount", "1"))

    @property
    def totals(self) -> int:
        return int(self.root.get("totalsRowCount", "0"))

    @property
    def body(self) -> Area:
        area = self.area
        return replace(area, top=area.top + self.header, bottom=area.bottom - self.totals)

    @property
    def columns(self) -> list[Node]:
        return self.root.find("tableColumns").children

    def formulas(self) -> list[Node]:
        """Las de sus columnas y sus totales."""
        return [node for node in self.root.walk() if node.local in _FORMULAS]


def check_tables(tables: Sequence[TablePart], shift: Shift) -> None:
    """EditError en lo que Excel tampoco deja."""
    cut = [table for table in tables if shift.cuts(table.area)]
    if len(cut) > 1:
        names = " y ".join(table.name for table in cut)
        raise EditError(f"El cambio parte dos tablas a la vez ({names}): hazlo en cada una.")
    if not shift.deletes or shift.by_columns:
        return
    for table in cut:
        if table.header and shift.first <= table.area.top <= shift.last:
            raise EditError(f"No se puede borrar solo el encabezado de la tabla {table.name}.")


def fitted_shift(tables: Sequence[TablePart], shift: Shift) -> tuple[Shift, TablePart | None]:
    """
    El cambio que de verdad se hace, y la tabla que pierde todos sus datos si la hay: Excel le
    deja su primera fila, vacía.
    """
    if shift.by_columns:
        return shift, None
    for table in tables:
        area, body = table.area, table.body
        if shift.deletes:
            covers = shift.first <= body.top and body.bottom <= shift.last
            if covers and shift.cuts(area):
                return replace(shift, first=body.top + 1, count=shift.last - body.top), table
        elif (table.header and shift.first == body.top) or (
            table.totals and shift.first == body.bottom + 1
        ):
            return replace(shift, body=body), None
    return shift, None


def clear_first_row(data: Node, table: TablePart) -> None:
    body = table.body
    for column in range(body.left, body.right + 1):
        clear_cell(cell_at(data, body.top, column))


def shift_table(table: TablePart, shift: Shift) -> None:
    """Corre la parte de la tabla. Deja en is_gone y lost lo que se le borra."""
    root, old, totals = table.root, table.area, table.totals
    new = shift.area(old)
    if new is None:
        table.is_gone = True
        return
    if not shift.by_columns and shift.deletes and totals and shift.line(old.bottom) is None:
        root.set("totalsRowCount", None)
        totals = 0
    elif shift.by_columns:
        _shift_columns(table, shift, old)
    root.set("ref", str(new))
    filtered = root.find("autoFilter")
    if filtered is not None:
        filtered.set("ref", str(replace(new, bottom=new.bottom - totals)))
        _shift_filtered(filtered, shift, old.left, new.left)
    order = root.find("sortState")
    if order is not None and shift_sort(order, shift, ""):
        root.remove(order)


def _shift_filtered(filtered: Node, shift: Shift, old_left: int, new_left: int) -> None:
    for node in filtered.children if shift.by_columns else []:
        column = shift.line(old_left + int(node.get("colId", "0")))
        if column is None:
            filtered.remove(node)
        else:
            node.set("colId", str(column - new_left))


def _shift_columns(table: TablePart, shift: Shift, area: Area) -> None:
    holder = table.root.find("tableColumns")
    if shift.deletes:
        for column, node in enumerate(holder.children, area.left):
            if shift.line(column) is None:
                table.lost.append(node.get("name"))
                holder.remove(node)
    elif shift.cuts(area):
        after = holder.children[shift.first - area.left]
        taken = {node.get("name").casefold() for node in holder.children}
        number = max(int(node.get("id")) for node in holder.children)
        news, suffix = [], 0
        while len(news) < shift.count:
            suffix += 1
            if (name := f"{_NEW_COLUMN}{suffix}").casefold() in taken:
                continue
            number += 1
            new = new_node(after.name, f"{after.prefix}tableColumn", id=str(number), name=name)
            news.append(new)
        holder.replace(after, [*news, after])
    is_left_empty(holder)


def keeps_first_row(table: TablePart, shift: Shift) -> bool:
    """
    Si su primera fila de datos no va con el cambio: es nueva o se borra. La fórmula de una
    columna está escrita para esa fila, y entonces sigue hablando de ella.
    """
    top = table.body.top
    if shift.by_columns:
        return False
    return shift.first == top if shift.deletes else shift.body is not None and shift.first == top


def change_table_formulas(table: TablePart, change: Change) -> None:
    for node in table.formulas():
        if (new := change(node.text)) != node.text:
            node.text = new


def fill_table(data: Node, table: TablePart, before: Area, shift: Shift) -> None:
    """
    Escribe en las celdas nuevas lo que Excel pone: el nombre de una columna nueva o, en una fila
    nueva, la fórmula de su columna. before es dónde estaba la tabla.
    """
    if shift.deletes:
        return
    lines = range(shift.first, shift.last + 1)
    if shift.by_columns:
        if shift.cuts(before) and table.header:
            for line in lines:
                name = table.columns[line - table.area.left].get("name")
                write_text(cell_at(data, table.area.top, line), name)
        return
    body = table.body
    if not body.top <= shift.first <= body.bottom or not (
        shift.cuts(before) or shift.body is not None
    ):
        return
    for column, node in enumerate(table.columns, body.left):
        formula = node.find("calculatedColumnFormula")
        if formula is None:
            continue
        for line in lines:
            text = translate(formula.text, line - body.top, 0)
            write_formula(cell_at(data, line, column), text)
