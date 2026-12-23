"""Las celdas de una hoja cuando se cortan: salen de un sitio, con todo lo suyo, y entran en otro."""

from __future__ import annotations

from collections.abc import Iterator

from domain.formulas.translate import translate
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters
from services.ooxml.structure.sheet_cells import Spot, cells_of, number_rows, rows_of, with_span
from services.ooxml.xml_names import MAIN, is_true
from services.ooxml.xml_tree import Node, new_node


def number_cells(data: Node) -> None:
    """Escribe el número de cada fila y el sitio de cada celda que no lo trae."""
    number_rows(data)
    for number, row in rows_of(data):
        for column, cell in cells_of(row):
            if not cell.get("r"):
                cell.set("r", f"{column_letters(column)}{number}")


def split_shared(data: Node, area: Area) -> None:
    """
    Le escribe su propia fórmula a cada celda de los grupos que la comparten y tocan el área: el
    texto lo trae solo la primera, que puede irse.
    """
    groups: dict[str, list[tuple[Node, Spot, str]]] = {}
    for row, line in rows_of(data):
        for column, cell in cells_of(line):
            formula = cell.find("f")
            if formula is not None and formula.get("t") == "shared":
                member = formula, (row, column), formula.text
                groups.setdefault(formula.get("si"), []).append(member)
    for members in groups.values():
        if not any(area.contains(Area(*spot, *spot)) for _, spot, _ in members):
            continue
        _, (top, left), first = members[0]
        for formula, (row, column), text in members:
            for name in ("t", "si", "ref"):
                formula.set(name, None)
            formula.text = text or translate(first, row - top, column - left)


def take_cells(data: Node, area: Area) -> dict[Spot, Node]:
    """Saca las celdas del área, por su posición."""
    found = {}
    for number, row in rows_of(data):
        if not area.top <= number <= area.bottom:
            continue
        taken = {c: cell for c, cell in cells_of(row) if area.left <= c <= area.right}
        if taken:
            gone = {id(cell) for cell in taken.values()}
            row.items = [item for item in row.items if id(item) not in gone]
            found |= {(number, column): cell for column, cell in taken.items()}
    return found


def put_cells(data: Node, cells: dict[Spot, Node]) -> None:
    """Pone cada celda en su sitio, que debe estar libre."""
    by_row: dict[int, dict[int, Node]] = {}
    for (row, column), cell in cells.items():
        cell.set("r", f"{column_letters(column)}{row}")
        by_row.setdefault(row, {})[column] = cell
    lines = dict(rows_of(data))
    new_rows = {}
    for number, news in by_row.items():
        row = lines.get(number)
        if row is None:
            row = new_rows[number] = new_node(f"{MAIN}row", f"{data.prefix}row", r=str(number))
        # Las columnas que ocupaba: Excel las vuelve a escribir.
        row.set("spans", None)
        every = dict(sorted({**dict(cells_of(row)), **news}.items()))
        others = [item for item in row.children if item.local != "c"]
        row.items = []
        for item in [*every.values(), *others]:
            row.append(item)
    if new_rows:
        _put_rows(data, new_rows)


def take_rows(data: Node, first: int, last: int) -> dict[int, Node]:
    """Saca esas filas, ya sin celdas: llevan el alto, el estilo y si están ocultas."""
    found = {number: row for number, row in rows_of(data) if first <= number <= last}
    for row in found.values():
        data.remove(row)
    return found


def put_rows(data: Node, rows: dict[int, Node]) -> None:
    for number, row in rows.items():
        row.set("r", str(number))
    _put_rows(data, rows)


def _put_rows(data: Node, rows: dict[int, Node]) -> None:
    every = dict(sorted({**dict(rows_of(data)), **rows}.items()))
    data.items = []
    for row in every.values():
        data.append(row)


def take_columns(columns: Node, first: int, last: int) -> list[Node]:
    """Saca el ancho y el estilo de esas columnas."""
    found = []
    for column in columns.children:
        start, end = int(column.get("min")), int(column.get("max"))
        if start > last or end < first:
            continue
        inside = max(start, first), min(end, last)
        pieces = [(start, first - 1), (last + 1, end)]
        columns.replace(column, [with_span(column, a, b) for a, b in pieces if a <= b])
        found.append(with_span(column, *inside))
    return found


def put_columns(columns: Node, news: list[Node], step: int) -> None:
    """Pone esas columnas step más allá, donde ya no debe haber otras."""
    moved = [with_span(c, int(c.get("min")) + step, int(c.get("max")) + step) for c in news]
    every = sorted([*columns.children, *moved], key=lambda column: int(column.get("min")))
    columns.items = []
    for column in every:
        columns.append(column)


class Bands:
    """El estilo que le dan su fila y su columna a una celda que no está escrita."""

    def __init__(self, root: Node) -> None:
        columns = root.find("cols")
        self._columns = {
            column: item.get("style")
            for item in (columns.children if columns else ())
            if item.get("style", "0") != "0"
            for column in range(int(item.get("min")), int(item.get("max")) + 1)
        }
        lines = dict(rows_of(root.find("sheetData")))
        self._rows = {
            number: row.get("s")
            for number, row in lines.items()
            if is_true(row.get("customFormat"))
        }
        self.last_row = max(lines, default=0)

    def style(self, row: int, column: int) -> str:
        return self._rows.get(row) or self._columns.get(column, "0")

    def spots(self, area: Area) -> Iterator[Spot]:
        """Las celdas del área a las que su fila o su columna les da un estilo."""
        columns = [c for c in self._columns if area.left <= c <= area.right]
        for row in range(area.top, area.bottom + 1) if columns else ():
            yield from ((row, column) for column in columns)
        for row in self._rows:
            if area.top <= row <= area.bottom:
                yield from ((row, column) for column in range(area.left, area.right + 1))


def blank_cell(prefix: str, spot: Spot, style: str) -> Node:
    cell = new_node(f"{MAIN}c", f"{prefix}c", r=f"{column_letters(spot[1])}{spot[0]}")
    if style != "0":
        cell.set("s", style)
    return cell


def has_whole_rows(area: Area) -> bool:
    return (area.left, area.right) == (1, MAX_COLUMN)


def has_whole_columns(area: Area) -> bool:
    return (area.top, area.bottom) == (1, MAX_ROW)
