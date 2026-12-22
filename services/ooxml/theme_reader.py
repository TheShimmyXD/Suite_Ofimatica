"""Lee el tema (xl/theme/theme1.xml): sus colores y lo que usan los dibujos."""

from __future__ import annotations

from dataclasses import dataclass
from xml.etree.ElementTree import Element

from domain.sheets.colors import OFFICE_THEME
from domain.sheets.fonts import DEFAULT_FAMILY
from services.ooxml.xml_names import EMU_PER_PIXEL

DRAW = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
# En el archivo van texto y fondo; las celdas los cuentan al revés: el 0 es el fondo 1.
_ORDER = (
    *("lt1", "dk1", "lt2", "dk2"),
    *(f"accent{number}" for number in range(1, 7)),
    *("hlink", "folHlink"),
)
_BLACK = "000000"


@dataclass(frozen=True, slots=True)
class Theme:
    """El tema visto desde un dibujo. lines son los gruesos de sus líneas, en píxeles."""

    colors: tuple[str, ...] = OFFICE_THEME
    major: str = DEFAULT_FAMILY
    minor: str = DEFAULT_FAMILY
    lines: tuple[float, ...] = ()

    def line_width(self, index: int) -> float:
        """El grueso de la línea que pide un estilo, contando desde 1; sin ella, un píxel."""
        return self.lines[index - 1] if 0 < index <= len(self.lines) else 1.0


def read_theme(root: Element) -> tuple[str, ...]:
    """Los 12 colores en RRGGBB, en el orden en que los nombra una celda. Vacío si faltan."""
    scheme = root.find(f"{DRAW}themeElements/{DRAW}clrScheme")
    if scheme is None:
        return ()
    return tuple(_color(scheme.find(f"{DRAW}{name}")) for name in _ORDER)


def read_drawing_theme(root: Element) -> Theme:
    """El tema completo que necesitan los dibujos."""
    elements = f"{DRAW}themeElements"
    fonts = {
        name: root.find(f"{elements}/{DRAW}fontScheme/{DRAW}{name}Font/{DRAW}latin")
        for name in ("major", "minor")
    }
    names = {
        name: (item.get("typeface") if item is not None else None) or DEFAULT_FAMILY
        for name, item in fonts.items()
    }
    lines = root.iterfind(f"{elements}/{DRAW}fmtScheme/{DRAW}lnStyleLst/{DRAW}ln")
    widths = tuple(int(item.get("w", EMU_PER_PIXEL)) / EMU_PER_PIXEL for item in lines)
    return Theme(read_theme(root) or OFFICE_THEME, names["major"], names["minor"], widths)


def _color(item: Element | None) -> str:
    if item is None or len(item) == 0:
        return _BLACK
    # sysClr es un color de Windows; lastClr, el que tenía al guardar.
    return item[0].get("lastClr") or item[0].get("val") or _BLACK
