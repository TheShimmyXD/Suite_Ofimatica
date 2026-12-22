"""Lee los colores del tema (xl/theme/theme1.xml)."""

from __future__ import annotations

from xml.etree.ElementTree import Element

_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
# En el archivo van texto y fondo; las celdas los cuentan al revés: el 0 es el fondo 1.
_ORDER = (
    *("lt1", "dk1", "lt2", "dk2"),
    *(f"accent{number}" for number in range(1, 7)),
    *("hlink", "folHlink"),
)
_BLACK = "000000"


def read_theme(root: Element) -> tuple[str, ...]:
    """Los 12 colores en RRGGBB, en el orden en que los nombra una celda. Vacío si faltan."""
    scheme = root.find(f"{_NS}themeElements/{_NS}clrScheme")
    if scheme is None:
        return ()
    return tuple(_color(scheme.find(f"{_NS}{name}")) for name in _ORDER)


def _color(item: Element | None) -> str:
    if item is None or len(item) == 0:
        return _BLACK
    # sysClr es un color de Windows; lastClr, el que tenía al guardar.
    return item[0].get("lastClr") or item[0].get("val") or _BLACK
