"""Cómo se ve una celda: letra, relleno, bordes, alineación y formato de número."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ColorKind(Enum):
    RGB = "rgb"
    THEME = "theme"
    INDEXED = "indexed"
    AUTO = "auto"


@dataclass(frozen=True, slots=True)
class Color:
    """Color como lo nombra el libro. value: 'AARRGGBB' en RGB; si no, el número de la tabla."""

    kind: ColorKind
    value: str | int = 0
    # De -1 (negro) a 1 (blanco): cuánto se oscurece o aclara.
    tint: float = 0.0


@dataclass(frozen=True, slots=True)
class Font:
    name: str | None = None
    size: float | None = None
    bold: bool = False
    italic: bool = False
    strike: bool = False
    underline: str | None = None
    color: Color | None = None


@dataclass(frozen=True, slots=True)
class Gradient:
    """Relleno degradado. degrees es su dirección; stops, posición (0 a 1) y color."""

    kind: str = "linear"
    degrees: float = 0.0
    stops: tuple[tuple[float, Color | None], ...] = ()


@dataclass(frozen=True, slots=True)
class Fill:
    """Un relleno de patrón o un degradado, nunca los dos."""

    pattern: str | None = None
    foreground: Color | None = None
    background: Color | None = None
    gradient: Gradient | None = None


@dataclass(frozen=True, slots=True)
class Side:
    style: str | None = None
    color: Color | None = None


@dataclass(frozen=True, slots=True)
class Border:
    left: Side = Side()
    right: Side = Side()
    top: Side = Side()
    bottom: Side = Side()


@dataclass(frozen=True, slots=True)
class Alignment:
    horizontal: str | None = None
    vertical: str | None = None
    wrap: bool = False
    shrink: bool = False
    indent: int = 0
    rotation: int = 0


@dataclass(frozen=True, slots=True)
class CellStyle:
    font: Font = Font()
    fill: Fill = Fill()
    border: Border = Border()
    alignment: Alignment = Alignment()
    # El número importa además del texto: el 14 es la fecha corta del idioma del equipo.
    number_format_id: int = 0
    number_format: str = "General"
    # El archivo solo trae el número del formato, no su código.
    number_format_is_builtin: bool = True
    # Solo cuentan con la hoja protegida: no se edita, y su fórmula no se ve en la barra.
    is_locked: bool = True
    is_hidden: bool = False
