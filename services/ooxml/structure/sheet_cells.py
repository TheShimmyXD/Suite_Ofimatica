"""Las filas, celdas y columnas de una hoja (sheetData y cols) cuando entran o salen líneas."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from domain.formulas.translate import translate
from domain.sheets.editing import EditError
from domain.sheets.references import MAX_COLUMN, Area, column_letters, column_number
from domain.sheets.shifting import Shift
from services.ooxml.xml_names import MAIN, is_true
from services.ooxml.xml_tree import Node, new_node

_DIGITS = "0123456789"
_CONTENT = ("f", "v", "is")

Change = Callable[[str], str]
Spot = tuple[int, int]


def rows_of(data: Node) -> Iterator[tuple[int, Node]]:
    """Las filas con su número, que puede faltar: entonces es el que sigue."""
    number = 0
    for row in data.children:
        number = int(row.get("r") or number + 1)
        yield number, row


def cells_of(row: Node) -> Iterator[tuple[int, Node]]:
    """Las celdas de una fila con su columna, que también puede faltar."""
    column = 0
    for cell in row.children:
        if cell.local == "c":
            reference = cell.get("r")
            column = column_number(reference.rstrip(_DIGITS)) if reference else column + 1
            yield column, cell


def blocks_in(data: Node) -> Iterator[Area]:
    """Las matrices de la hoja, que Excel no deja partir."""
    for _, row in rows_of(data):
        for _, cell in cells_of(row):
            formula = cell.find("f")
            if formula is None or not formula.get("ref") or formula.get("t") == "shared":
                continue
            if formula.get("t") == "dataTable":
                raise EditError(
                    "La hoja tiene una tabla de datos de análisis de hipótesis, que todavía no se "
                    "puede correr."
                )
            yield Area.parse(formula.get("ref"))


@dataclass(slots=True)
class _Group:
    """Celdas que comparten una fórmula. base es la que trae el texto."""

    base: tuple[Spot, str]
    members: list[tuple[Node, Spot, str]] = field(default_factory=list)


def change_formulas(data: Node, change: Change, shift: Shift | None = None) -> None:
    """
    Pasa cada fórmula de la hoja por change. shift es para la hoja que cambia, antes de correr
    sus celdas.

    Las que comparten una fórmula la siguen compartiendo si todavía es la misma; si no, cada una
    queda con la suya.
    """
    groups: dict[str, _Group] = {}
    for row, line in rows_of(data):
        for column, cell in cells_of(line):
            formula = cell.find("f")
            if formula is None:
                continue
            text = formula.text
            if formula.get("t") == "shared":
                spot = (row, column)
                group = groups.setdefault(formula.get("si"), _Group((spot, text)))
                (top, left), first = group.base
                own = text or translate(first, row - top, column - left)
                place = spot if shift is None else shift.place(*spot)
                if place is not None:
                    group.members.append((formula, place, change(own)))
                continue
            _set_text(formula, change(text))
            if shift is not None and (reference := formula.get("ref")):
                formula.set("ref", str(shift.area(Area.parse(reference))))
    for group in groups.values():
        _write_group(group, shift)


def _write_group(group: _Group, shift: Shift | None) -> None:
    if not group.members:
        return
    first, (top, left), text = group.members[0]
    if first.get("ref") and _are_copies(group):
        _set_text(first, text)
        if shift is not None:
            first.set("ref", str(shift.area(Area.parse(first.get("ref")))))
        return
    for formula, _, own in group.members:
        for name in ("t", "si", "ref"):
            formula.set(name, None)
        formula.text = own


def _are_copies(group: _Group) -> bool:
    _, (top, left), text = group.members[0]
    try:
        return all(
            translate(text, row - top, column - left) == own
            for _, (row, column), own in group.members
        )
    except ValueError:
        return False


def _set_text(node: Node, text: str) -> None:
    if node.text != text:
        node.text = text


def shift_cells(data: Node, shift: Shift, styled_columns: bool) -> None:
    """Corre las filas y celdas. Lo nuevo toma el formato de arriba o de la izquierda."""
    if shift.by_columns:
        for _, row in rows_of(data):
            _shift_columns(row, shift, styled_columns)
        return
    items: list[Node | bytes] = []
    above = None
    is_placed = shift.deletes
    number = 0
    for item in data.items:
        if isinstance(item, Node):
            number = int(item.get("r") or number + 1)
            if number == shift.first - 1:
                above = item
            if not is_placed and number >= shift.first:
                items += _new_rows(above, shift, styled_columns)
                is_placed = True
            moved = shift.line(number)
            if moved is None:
                _check_pushed(shift, [item])
                continue
            if moved != number:
                _number_row(item, moved)
        items.append(item)
    if not is_placed:
        items += _new_rows(above, shift, styled_columns)
    data.items = items


def _number_row(row: Node, number: int) -> None:
    for column, cell in cells_of(row):
        cell.set("r", f"{column_letters(column)}{number}")
    row.set("r", str(number))


def _new_rows(above: Node | None, shift: Shift, styled_columns: bool) -> list[Node]:
    if above is None:
        return []
    look = {}
    if has_style := is_true(above.get("customFormat")):
        look = {"s": above.get("s", "0"), "customFormat": "1"}
    if is_true(above.get("customHeight")) and above.get("ht"):
        look |= {"ht": above.get("ht"), "customHeight": "1"}
    if above.get("outlineLevel"):
        look["outlineLevel"] = above.get("outlineLevel")
    styles = [
        (column, cell.get("s"))
        for column, cell in cells_of(above)
        if cell.get("s", "0") != "0" or has_style or styled_columns
    ]
    if not look and not styles:
        return []
    found = []
    for number in range(shift.first, shift.last + 1):
        row = new_node(above.name, f"{above.prefix}row", r=str(number), **look)
        for column, style in styles:
            row.append(_blank(row.prefix, number, column, style))
        found.append(row)
    return found


def _blank(prefix: str, row: int, column: int, style: str) -> Node:
    look = {"s": style} if style else {}
    return new_node(f"{MAIN}c", f"{prefix}c", r=f"{column_letters(column)}{row}", **look)


def _shift_columns(row: Node, shift: Shift, styled_columns: bool) -> None:
    if not row.children:
        return
    number = int(row.get("r"))
    keeps_plain = styled_columns or is_true(row.get("customFormat"))
    items: list[Node | bytes] = []
    column = 0
    for item in row.items:
        if isinstance(item, Node) and item.local == "c":
            reference = item.get("r")
            column = column_number(reference.rstrip(_DIGITS)) if reference else column + 1
            moved = shift.line(column)
            if moved is None:
                _check_pushed(shift, [item])
                continue
            if moved != column or not reference:
                item.set("r", f"{column_letters(moved)}{number}")
            items.append(item)
            style = item.get("s")
            has_look = style not in ("", "0") or keeps_plain
            if not shift.deletes and column == shift.first - 1 and has_look:
                items += [
                    _blank(row.prefix, number, new, style)
                    for new in range(shift.first, shift.last + 1)
                ]
            continue
        items.append(item)
    row.items = items
    # Es una ayuda para leer más rápido, y ya no valdría.
    row.set("spans", None)


def _check_pushed(shift: Shift, nodes: list[Node]) -> None:
    """Excel no inserta si algo con contenido se saldría de la hoja."""
    if shift.deletes:
        return
    if any(node.find(name) for top in nodes for node in top.walk() for name in _CONTENT):
        what = "columnas" if shift.by_columns else "filas"
        raise EditError(f"No caben más {what}: hay celdas con contenido al final de la hoja.")


def number_rows(data: Node) -> None:
    """Le escribe su número a la fila que no lo trae."""
    for number, row in rows_of(data):
        row.set("r", str(number))


def cell_at(data: Node, row: int, column: int) -> Node:
    """La celda en esa posición; si no está, la pone en su sitio."""
    line = _line_at(data, row)
    after = None
    for found, cell in cells_of(line):
        if found == column:
            return cell
        if found > column:
            after = cell
            break
    style = line.get("s") if is_true(line.get("customFormat")) else ""
    new = _blank(line.prefix, row, column, style)
    if after is None:
        line.append(new)
    else:
        line.replace(after, [new, after])
    return new


def _line_at(data: Node, number: int) -> Node:
    after = None
    for found, row in rows_of(data):
        if found == number:
            return row
        if found > number:
            after = row
            break
    new = new_node(f"{MAIN}row", f"{data.prefix}row", r=str(number))
    if after is None:
        data.append(new)
    else:
        data.replace(after, [new, after])
    return new


def clear_cell(cell: Node) -> None:
    """Le quita el contenido y le deja el formato."""
    cell.items, cell.close = [], b""
    if not cell.tag.endswith(b"/>"):
        cell.tag = cell.tag[:-1].rstrip() + b"/>"
    cell.set("t", None)


def write_formula(cell: Node, text: str) -> None:
    clear_cell(cell)
    formula = new_node(f"{MAIN}f", f"{cell.prefix}f")
    formula.text = text
    cell.append(formula)


def write_text(cell: Node, text: str) -> None:
    clear_cell(cell)
    cell.set("t", "inlineStr")
    inside = new_node(f"{MAIN}is", f"{cell.prefix}is")
    written = new_node(f"{MAIN}t", f"{cell.prefix}t")
    written.text = text
    inside.append(written)
    cell.append(inside)


def has_styled_columns(columns: Node | None) -> bool:
    return columns is not None and any(c.get("style", "0") != "0" for c in columns.children)


def shift_columns_look(columns: Node, shift: Shift) -> bool:
    """Corre los anchos y formatos de columna. True si no queda ninguno."""
    for column in columns.children:
        first, last = int(column.get("min")), int(column.get("max"))
        if shift.deletes or first >= shift.first or last < shift.first - 1:
            moved = shift.span(first, last)
            columns.replace(column, [] if moved is None else [_with_span(column, *moved)])
            continue
        end = min(last + shift.count, MAX_COLUMN)
        if not is_true(column.get("hidden")):
            columns.replace(column, [_with_span(column, first, end)])
            continue
        # La nueva no sale oculta.
        shown = _with_span(column, shift.first, min(shift.last, MAX_COLUMN))
        shown.set("hidden", None)
        pieces = [_with_span(column, first, shift.first - 1), shown]
        if last >= shift.first and shift.last < end:
            pieces.append(_with_span(column, shift.last + 1, end))
        columns.replace(column, pieces)
    return not columns.children


def _with_span(column: Node, first: int, last: int) -> Node:
    found = column.copy()
    found.set("min", str(first))
    found.set("max", str(last))
    return found
