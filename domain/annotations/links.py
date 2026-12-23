"""Los enlaces de una hoja: a dónde van y cuáles se pueden abrir."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from urllib.parse import urlsplit

from domain.sheets.references import Area

# Lo único que se le pasa al sistema: un archivo o un programa no se abren con un clic.
OPEN_SCHEMES = frozenset(("http", "https", "mailto"))


class LinkKind(Enum):
    WEB = "web"
    PLACE = "place"
    # Un archivo, o una dirección de un tipo que la suite no abre.
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class Link:
    """
    Un enlace y las celdas que lo tienen. target es la dirección de afuera; place, el sitio: del
    libro si no hay target y, si lo hay, dentro de lo que se abre. tip es lo que dice al señalarlo.
    """

    area: Area
    target: str = ""
    place: str = ""
    tip: str = ""

    @property
    def address(self) -> str:
        """A dónde va, como se le muestra a quien lo va a abrir."""
        return f"{self.target}#{self.place}" if self.target and self.place else self._either

    @property
    def _either(self) -> str:
        return self.target or self.place

    @property
    def kind(self) -> LinkKind:
        if not self.target:
            return LinkKind.PLACE
        # Un carácter de control en la dirección puede esconder a dónde va de verdad.
        if not self.target.isprintable():
            return LinkKind.OTHER
        try:
            scheme = urlsplit(self.target).scheme
        except ValueError:
            return LinkKind.OTHER
        return LinkKind.WEB if scheme.lower() in OPEN_SCHEMES else LinkKind.OTHER


def link_at(links: tuple[Link, ...], row: int, column: int) -> Link | None:
    """El enlace de una celda. Si dos la cubren, manda el último, como al leerlos."""
    spot = Area(row, column, row, column)
    return next((link for link in reversed(links) if link.area.contains(spot)), None)
