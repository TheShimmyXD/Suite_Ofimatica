"""El sitio de las formas, imágenes, controles y cajas de notas cuando se corren las celdas."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum

from domain.sheets.cells import Sheet
from domain.sheets.display import (
    column_pixels,
    default_column_pixels,
    default_row_pixels,
    height_pixels,
)
from domain.sheets.fonts import FontMeasure
from domain.sheets.references import MAX_COLUMN, MAX_ROW
from domain.sheets.shifting import Shift
from services.ooxml.structure.sheet_cells import Change
from services.ooxml.xml_names import EMU_PER_PIXEL
from services.ooxml.xml_tree import Node

_ANCHORS = frozenset(("twoCellAnchor", "oneCellAnchor"))
# Lo que un control de formulario guarda en su dibujo antiguo como fórmula.
_VML_FORMULAS = frozenset(("FmlaLink", "FmlaRange", "FmlaTxbx", "FmlaPict", "FmlaGroup"))
_RX_SHAPE = re.compile(r"_x0000_s(\d+)")

# A qué fila y columna va una celda; None si no queda.
Place = Callable[[int, int], tuple[int, int] | None]


class Placement(Enum):
    """Qué hace un objeto cuando cambian las celdas que tiene debajo."""

    STRETCHES = "twoCell"
    MOVES = "oneCell"
    STAYS = "absolute"


@dataclass(frozen=True, slots=True)
class Corner:
    """Una esquina en el eje que cambia: su fila o columna, desde 1, y lo que se corre en EMU."""

    line: int
    offset: int


@dataclass(frozen=True, slots=True)
class Ruler:
    """Cuánto mide cada fila (o columna) antes y después del cambio, en EMU."""

    shift: Shift
    size: Callable[[int], int]
    # El de las que entran: el de la vecina, si lo tiene propio.
    new_size: int

    def after(self, line: int) -> int:
        shift = self.shift
        if line < shift.first:
            return self.size(line)
        if shift.deletes:
            return self.size(line + shift.count)
        return self.new_size if line <= shift.last else self.size(line - shift.count)

    def position(self, corner: Corner, size: Callable[[int], int] | None = None) -> int:
        """Dónde está, desde el borde de la hoja. Sin size, con las medidas de antes."""
        size = size or self.size
        before = sum(size(line) for line in range(1, corner.line))
        # Lo que pasa del ancho de la columna se corta en ella.
        return before + min(corner.offset, size(corner.line))

    def corner_at(self, position: int, usual: Corner) -> Corner:
        """La esquina que queda en esa posición: usual, si ya es la suya."""
        if self.position(usual, self.after) == position:
            return usual
        line = 1
        while line < self.shift.size and position >= (size := self.after(line)):
            position -= size
            line += 1
        return Corner(line, position)

    def moved(self, start: Corner, end: Corner, placement: Placement) -> tuple[Corner, Corner]:
        if placement is Placement.STAYS:
            return tuple(self.corner_at(self.position(corner), corner) for corner in (start, end))
        first, last = self.carried(start), self.carried(end)
        if placement is Placement.STRETCHES:
            return first, last
        length = self.position(end) - self.position(start)
        return first, self.corner_at(self.position(first, self.after) + length, last)

    def carried(self, corner: Corner) -> Corner:
        """
        La esquina que va con su celda; si se borra, queda al comienzo de la que sigue. La que se
        saldría de la hoja se queda en la última: Excel no abre el libro si nombra una que no hay.
        """
        line = self.shift.line(corner.line)
        if line is None and self.shift.deletes:
            return Corner(self.shift.first, 0)
        return Corner(line or self.shift.size, corner.offset)

    def loses(self, start: Corner, end: Corner) -> bool:
        """True si se borra todo lo que tiene debajo."""
        shift = self.shift
        return shift.deletes and shift.first <= start.line and end.line <= shift.last


def ruler_of(sheet: Sheet, shift: Shift, font: FontMeasure) -> Ruler:
    """sheet solo necesita los formatos de sus filas y columnas."""
    if shift.by_columns:
        near = sheet.column_format(shift.first - 1)
        own = near is not None and near.width is not None and not near.hidden
        size = lambda line: column_pixels(sheet, line, font) * EMU_PER_PIXEL  # noqa: E731
        plain = default_column_pixels(sheet, font) * EMU_PER_PIXEL
        return Ruler(shift, size, size(shift.first - 1) if own else plain)
    plain = default_row_pixels(sheet, font) * EMU_PER_PIXEL

    def height(row: int) -> int:
        if sheet.is_row_hidden(row):
            return 0
        found = sheet.row_formats.get(row)
        points = found.height if found else None
        return plain if points is None else height_pixels(points) * EMU_PER_PIXEL

    above = sheet.row_formats.get(shift.first - 1)
    is_own = above is not None and above.is_fixed and above.height is not None
    return Ruler(shift, height, height_pixels(above.height) * EMU_PER_PIXEL if is_own else plain)


def shift_drawing(parent: Node, ruler: Ruler) -> None:
    """Corre las anclas de un dibujo, también las que van dentro de AlternateContent."""
    for child in parent.children:
        if child.local not in _ANCHORS:
            shift_drawing(child, ruler)
            continue
        is_single = child.local == "oneCellAnchor"
        placement = Placement.MOVES if is_single else Placement(child.get("editAs", "twoCell"))
        if _shift_anchor(child, ruler, placement):
            parent.remove(child)


def shift_controls(root: Node, ruler: Ruler) -> dict[str, Placement]:
    """Corre las anclas de los controles que están en la hoja; por su número, cómo se mueven."""
    found = {}
    for control in root.walk():
        if control.local != "control":
            continue
        for anchor in [node for node in control.walk() if node.local == "anchor"]:
            moves, sizes = (
                anchor.get(name) in ("1", "true") for name in ("moveWithCells", "sizeWithCells")
            )
            placement = Placement.MOVES if moves else Placement.STAYS
            placement = Placement.STRETCHES if moves and sizes else placement
            found[control.get("shapeId")] = placement
            _shift_anchor(anchor, ruler, placement)
    return found


def _shift_anchor(anchor: Node, ruler: Ruler, placement: Placement) -> bool:
    """True si el objeto se borra con sus celdas."""
    start, end = anchor.find("from"), anchor.find("to")
    by_columns = ruler.shift.by_columns
    first = _read(start, by_columns)
    if end is None:
        _write(start, by_columns, ruler.carried(first))
        return False
    last = _read(end, by_columns)
    if placement is Placement.STRETCHES and ruler.loses(first, last):
        return True
    new_first, new_last = ruler.moved(first, last, placement)
    _write(start, by_columns, new_first)
    _write(end, by_columns, new_last)
    return False


def _read(node: Node, by_columns: bool) -> Corner:
    line, offset = ("col", "colOff") if by_columns else ("row", "rowOff")
    return Corner(int(node.find(line).text) + 1, int(node.find(offset).text))


def _write(node: Node, by_columns: bool, corner: Corner) -> None:
    line, offset = ("col", "colOff") if by_columns else ("row", "rowOff")
    for name, value in ((line, corner.line - 1), (offset, corner.offset)):
        if (inside := node.find(name)).text != str(value):
            inside.text = str(value)


def shift_boxes(root: Node, ruler: Ruler, controls: Mapping[str, Placement]) -> None:
    """Corre el dibujo antiguo (VML): cajas de notas y controles."""
    shift = ruler.shift
    for shape in root.children:
        data = next((node for node in shape.walk() if node.local == "ClientData"), None)
        if data is None:
            continue
        anchor, row, column = (data.find(name) for name in ("Anchor", "Row", "Column"))
        if data.get("ObjectType") == "Note" and row is not None and column is not None:
            if not _carry_note(data, shift.place):
                root.remove(shape)
        elif anchor is not None:
            number = _RX_SHAPE.fullmatch(shape.get("id"))
            placement = controls.get(number[1] if number else "") or _written_placement(data)
            _shift_box(anchor, ruler, placement)


def move_notes(root: Node, place: Place) -> None:
    """Lleva la caja de cada nota con su celda, y quita la de la que se queda sin sitio."""
    for shape in root.children:
        data = next((node for node in shape.walk() if node.local == "ClientData"), None)
        if data is None or data.get("ObjectType") != "Note":
            continue
        if None not in (data.find("Row"), data.find("Column")) and not _carry_note(data, place):
            root.remove(shape)


def _carry_note(data: Node, place: Place) -> bool:
    """La caja va con su celda y no cambia de tamaño. False si la celda no quedó."""
    anchor, row, column = (data.find(name) for name in ("Anchor", "Row", "Column"))
    old = (int(row.text) + 1, int(column.text) + 1)
    new = place(*old)
    if new is None:
        return False
    if new == old:
        return True
    row.text, column.text = str(new[0] - 1), str(new[1] - 1)
    moved = [now - before for now, before in zip(new, old, strict=True)]
    if anchor is not None:
        numbers = _numbers(anchor)
        for index, (step, size) in enumerate(((1, MAX_COLUMN), (0, MAX_ROW)) * 2):
            line = numbers[2 * index] + moved[step]
            numbers[2 * index] = min(max(0, line), size - 1)
        anchor.text = ", ".join(map(str, numbers))
    return True


def _written_placement(data: Node) -> Placement:
    """Al revés de lo que dicen sus nombres: esas marcas son para lo que no se mueve."""
    if data.find("MoveWithCells") is not None:
        return Placement.STAYS
    return Placement.STRETCHES if data.find("SizeWithCells") is None else Placement.MOVES


def _shift_box(anchor: Node, ruler: Ruler, placement: Placement) -> None:
    """Las ocho medidas de una caja: columna, píxeles, fila y píxeles de cada esquina."""
    numbers = _numbers(anchor)
    line = 0 if ruler.shift.by_columns else 2
    start, end = (Corner(numbers[i] + 1, numbers[i + 1] * EMU_PER_PIXEL) for i in (line, line + 4))
    for place, corner in zip((line, line + 4), ruler.moved(start, end, placement), strict=True):
        numbers[place : place + 2] = corner.line - 1, round(corner.offset / EMU_PER_PIXEL)
    anchor.text = ", ".join(map(str, numbers))


def _numbers(anchor: Node) -> list[int]:
    return [int(number) for number in anchor.text.split(",")]


def change_box_formulas(root: Node, change: Change) -> None:
    for node in root.walk():
        if node.local in _VML_FORMULAS and (new := change(node.text)) != node.text:
            node.text = new


def change_links(root: Node, change: Change) -> None:
    """La celda de la que una forma toma su texto."""
    for node in root.walk():
        if node.get("textlink"):
            node.set("textlink", change(node.get("textlink")))
