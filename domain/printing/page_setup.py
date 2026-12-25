"""Lo que una hoja dice de cómo se imprime: papel, márgenes, escala, títulos y saltos."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import inf

from domain.sheets.editing import EditError
from domain.sheets.references import Area

# Los puntos de impresora con que Excel cuenta una página.
DOTS_PER_INCH = 600
MIN_SCALE, FULL_SCALE, MAX_SCALE = 10, 100, 400
# Lo más que admite el archivo en cada sentido (ECMA-376, parte 1, 18.3.1.63).
MAX_FIT = 32767
_MM_PER_INCH = 25.4
LETTER = 1
# Por número de papel del archivo (ECMA-376, parte 1, 18.3.1.63): ancho y alto en pulgadas.
_PAPERS_INCHES = {
    LETTER: (8.5, 11),
    2: (8.5, 11),
    3: (11, 17),
    4: (17, 11),
    5: (8.5, 14),
    6: (5.5, 8.5),
    7: (7.25, 10.5),
    14: (8.5, 13),
    16: (10, 14),
    17: (11, 17),
}
_PAPERS_MM = {
    8: (297, 420),
    9: (210, 297),
    10: (210, 297),
    11: (148, 210),
    12: (250, 354),
    13: (182, 257),
}


@dataclass(frozen=True, slots=True)
class Margins:
    """En pulgadas. header y footer son la distancia del borde del papel al encabezado y al pie."""

    left: float = 0.7
    right: float = 0.7
    top: float = 0.75
    bottom: float = 0.75
    header: float = 0.3
    footer: float = 0.3


@dataclass(frozen=True, slots=True)
class HeaderFooter:
    """Los textos con sus códigos (&P, &C...), como están en el archivo."""

    odd_header: str = ""
    odd_footer: str = ""
    even_header: str = ""
    even_footer: str = ""
    first_header: str = ""
    first_footer: str = ""
    differs_even: bool = False
    differs_first: bool = False
    scales: bool = True
    # Alineado con los márgenes de la hoja; si no, con los que trae Excel.
    aligns: bool = True


@dataclass(frozen=True, slots=True)
class PageSettings:
    """Lo que se cambia desde la ventana. scale y fit, como en PageSetup."""

    paper: int = LETTER
    is_landscape: bool = False
    scale: int = FULL_SCALE
    fit: tuple[int, int] | None = None
    margins: Margins = field(default_factory=Margins)


@dataclass(frozen=True, slots=True)
class PageSetup:
    """
    Cómo se imprime una hoja. fit son las páginas de ancho y de alto en que debe caber, con 0 si
    son las que hagan falta; None usa la escala. Un salto va después de su fila o su columna.
    """

    paper: int = LETTER
    is_landscape: bool = False
    scale: int = 100
    fit: tuple[int, int] | None = None
    margins: Margins = field(default_factory=Margins)
    centers_across: bool = False
    centers_down: bool = False
    shows_grid: bool = False
    shows_headings: bool = False
    goes_across_first: bool = False
    first_page: int | None = None
    is_black_and_white: bool = False
    # Calidad de borrador: sin imágenes ni formas.
    is_draft: bool = False
    header_footer: HeaderFooter = field(default_factory=HeaderFooter)
    row_breaks: frozenset[int] = frozenset()
    column_breaks: frozenset[int] = frozenset()
    # Las áreas de impresión, en su orden; ninguna es todo lo usado.
    areas: tuple[Area, ...] = ()
    # Primera y última que se repiten en cada página.
    title_rows: tuple[int, int] | None = None
    title_columns: tuple[int, int] | None = None

    @property
    def settings(self) -> PageSettings:
        return PageSettings(self.paper, self.is_landscape, self.scale, self.fit, self.margins)


def check_settings(now: PageSettings, wanted: PageSettings) -> None:
    """EditError si no se pueden poner. Un papel que la suite no conoce solo vale si ya estaba."""
    if wanted.paper != now.paper and wanted.paper not in _PAPERS_INCHES.keys() | _PAPERS_MM.keys():
        raise EditError("La suite no conoce ese tamaño de papel.")
    if not MIN_SCALE <= wanted.scale <= MAX_SCALE:
        raise EditError(f"La escala va de {MIN_SCALE} a {MAX_SCALE} %.")
    if wanted.fit is not None and not all(0 <= pages <= MAX_FIT for pages in wanted.fit):
        raise EditError(f"Las páginas de ancho y de alto van de 1 a {MAX_FIT}.")
    margins = wanted.margins
    sides = (margins.left, margins.right, margins.top, margins.bottom)
    if not all(0 <= side < inf for side in (*sides, margins.header, margins.footer)):
        raise EditError("Los márgenes no pueden ser negativos.")
    width, height = paper_dots(wanted)
    across, down = margins.left + margins.right, margins.top + margins.bottom
    if dots(across) >= width or dots(down) >= height:
        raise EditError("Con esos márgenes no queda sitio en la hoja para imprimir.")


def paper_dots(setup: PageSetup | PageSettings) -> tuple[int, int]:
    """Ancho y alto del papel, ya girado. Un papel desconocido se toma como carta."""
    if setup.paper in _PAPERS_MM:
        width, height = (side / _MM_PER_INCH for side in _PAPERS_MM[setup.paper])
    else:
        width, height = _PAPERS_INCHES.get(setup.paper, _PAPERS_INCHES[LETTER])
    if setup.is_landscape:
        width, height = height, width
    return dots(width), dots(height)


def dots(inches: float) -> int:
    return round(inches * DOTS_PER_INCH)
