"""El libro sin sus celdas: hojas en orden, estilos y sistema de fechas."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from domain.sheets.colors import Palette
from domain.sheets.styles import CellStyle, Font


class Visibility(Enum):
    VISIBLE = "visible"
    HIDDEN = "hidden"
    # Excel no la ofrece en "Mostrar hoja".
    VERY_HIDDEN = "veryHidden"


@dataclass(frozen=True, slots=True)
class SheetInfo:
    """Una pestaña. has_cells es False en las hojas de gráfico."""

    name: str
    part: str
    visibility: Visibility = Visibility.VISIBLE
    has_cells: bool = True


@dataclass(frozen=True, slots=True)
class WorkbookInfo:
    sheets: tuple[SheetInfo, ...]
    styles: tuple[CellStyle, ...]
    # True: los días se cuentan desde 1904 y no desde 1900.
    uses_1904_dates: bool = False
    # Cuándo se guardó por última vez: de ese día son los valores de TODAY que trae.
    saved_at: datetime | None = None
    # Cuántos libros enlaza: [1] en una fórmula es el primero.
    linked_books: int = 0
    palette: Palette = Palette()
    # Los formatos de número propios del libro, por su número.
    number_formats: dict[int, str] = field(default_factory=dict)

    @property
    def normal_font(self) -> Font:
        """La fuente en que se cuentan los anchos: la del primer formato, el normal."""
        return self.styles[0].font
