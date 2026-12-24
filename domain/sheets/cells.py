"""La hoja: celdas, combinadas, anchos y altos, tal como los guarda el libro."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from enum import Enum

from domain.sheets.references import Area
from domain.sheets.styles import Font


@dataclass(frozen=True, slots=True)
class CellError:
    """Un error de Excel como valor de celda: #N/A, #DIV/0!..."""

    code: str


# None es una celda vacía. Las fechas son números; que lo parezcan depende del formato.
Value = float | str | bool | CellError | None


class FormulaKind(Enum):
    NORMAL = "normal"
    SHARED = "shared"
    ARRAY = "array"
    DATA_TABLE = "dataTable"


@dataclass(frozen=True, slots=True)
class Formula:
    """
    Fórmula tal como está en el archivo, sin el signo igual.

    En una compartida solo la primera celda del grupo trae texto y área; las demás solo el
    número del grupo.
    """

    text: str
    kind: FormulaKind = FormulaKind.NORMAL
    area: Area | None = None
    group: int | None = None


@dataclass(frozen=True, slots=True)
class TextRun:
    """
    Un tramo de un texto con varios formatos. Sin font va con la letra de la celda; script es
    superscript, subscript o None.
    """

    text: str
    font: Font | None = None
    script: str | None = None


@dataclass(frozen=True, slots=True)
class Cell:
    """
    Una celda. Con fórmula, value es el último resultado que guardó Excel. runs son los tramos
    de un texto con varios formatos: juntos dan value.
    """

    value: Value = None
    formula: Formula | None = None
    style: int = 0
    runs: tuple[TextRun, ...] = ()


@dataclass(frozen=True, slots=True)
class RowFormat:
    """
    height va en puntos; None es el alto por defecto de la hoja. is_fixed es que lo puso el
    autor: si no, Excel lo ajusta al texto.
    """

    height: float | None = None
    is_fixed: bool = False
    hidden: bool = False
    style: int | None = None


@dataclass(frozen=True, slots=True)
class ColumnFormat:
    """
    Formato de las columnas first a last. width va en caracteres, como en el archivo; fits es que
    lo puso el autoajuste.
    """

    first: int
    last: int
    width: float | None = None
    hidden: bool = False
    style: int | None = None
    fits: bool = False


@dataclass(frozen=True, slots=True)
class Table:
    """Una tabla de Excel: su área, con cuántas filas de encabezado y de totales."""

    area: Area
    header_rows: int = 1
    total_rows: int = 0
    # Como se nombra en las fórmulas, y los títulos de sus columnas.
    name: str = ""
    columns: tuple[str, ...] = ()

    @property
    def body(self) -> Area:
        """Las filas de datos."""
        area = self.area
        top, bottom = area.top + self.header_rows, area.bottom - self.total_rows
        return replace(area, top=top, bottom=bottom)

    def fixed_areas(self) -> list[Area]:
        """Encabezado y totales. Su texto se repite en la parte de la tabla y debe coincidir."""
        area, found = self.area, []
        if self.header_rows:
            found.append(replace(area, bottom=area.top + self.header_rows - 1))
        if self.total_rows:
            found.append(replace(area, top=area.bottom - self.total_rows + 1))
        return found


@dataclass(slots=True)
class Sheet:
    """Contenido de una hoja. Las celdas van por fila y dentro por columna."""

    rows: dict[int, dict[int, Cell]] = field(default_factory=dict)
    merged: list[Area] = field(default_factory=list)
    row_formats: dict[int, RowFormat] = field(default_factory=dict)
    column_formats: list[ColumnFormat] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    # None: el archivo no lo dice.
    default_row_height: float | None = None
    default_column_width: float | None = None
    base_column_width: int | None = None
    # El alto por defecto es el de una línea de la fuente normal.
    rows_fit_font: bool = False
    # Lo que pide por línea la letra más grande de las columnas con estilo, en píxeles.
    column_line: int = 0
    # Las filas que no aparecen en el archivo están ocultas.
    rows_hidden_by_default: bool = False
    # Última fila y columna de los paneles fijos; 0 si no hay.
    frozen_rows: int = 0
    frozen_columns: int = 0
    shows_grid: bool = True
    # El de la vista guardada, en porcentaje.
    zoom: int = 100

    def cell(self, row: int, column: int) -> Cell | None:
        """La celda, o None si el archivo no la guarda."""
        return self.rows.get(row, {}).get(column)

    def cells_in(self, area: Area) -> Iterator[tuple[int, int, Cell]]:
        """Celdas guardadas dentro del área, por fila y columna."""
        for row in _keys_between(self.rows, area.top, area.bottom):
            cells = self.rows[row]
            for column in _keys_between(cells, area.left, area.right):
                yield row, column, cells[column]

    def merged_in(self, area: Area) -> list[Area]:
        """Combinadas que tocan el área, aunque empiecen fuera."""
        return [merged for merged in self.merged if merged.overlaps(area)]

    def column_format(self, column: int) -> ColumnFormat | None:
        for item in self.column_formats:
            if item.first <= column <= item.last:
                return item
        return None

    def is_row_hidden(self, row: int) -> bool:
        found = self.row_formats.get(row)
        return self.rows_hidden_by_default if found is None else found.hidden

    def style_at(self, row: int, column: int) -> int:
        """Estilo con que se ve una posición: el de la celda, el de su fila o el de su columna."""
        cell = self.cell(row, column)
        return self.band_style(row, column) if cell is None else cell.style

    def band_style(self, row: int, column: int) -> int:
        """El estilo que su fila o su columna le da a una posición sin celda guardada."""
        row_format = self.row_formats.get(row)
        if row_format is not None and row_format.style is not None:
            return row_format.style
        column_format = self.column_format(column)
        return (column_format.style if column_format else None) or 0

    def column_styles(self) -> list[tuple[int, int, int]]:
        """Primera y última columna y su estilo, de las que tienen uno propio."""
        return [
            (item.first, item.last, item.style)
            for item in sorted(self.column_formats, key=lambda item: item.first)
            if item.style
        ]

    def used_area(self) -> Area | None:
        """Rectángulo que abarca las celdas guardadas; None si no hay ninguna."""
        filled = {row: cells for row, cells in self.rows.items() if cells}
        if not filled:
            return None
        left = min(min(cells) for cells in filled.values())
        right = max(max(cells) for cells in filled.values())
        return Area(min(filled), left, max(filled), right)


def _keys_between(items: dict[int, object], first: int, last: int) -> list[int]:
    """Claves entre first y last, en orden. Recorre lo más corto: el rango o el diccionario."""
    if last - first < len(items):
        return [key for key in range(first, last + 1) if key in items]
    return sorted(key for key in items if first <= key <= last)
