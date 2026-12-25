"""Lo que va encima de las celdas: imágenes, formas y cuadros de texto. Medidas en píxeles."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Corner:
    """Un punto de la hoja: su celda, contando desde 1, y cuánto se aleja de su esquina."""

    row: int
    column: int
    down: float = 0.0
    right: float = 0.0


@dataclass(frozen=True, slots=True)
class Frame:
    """Dónde queda una forma dentro de su ancla, de 0 a 1. Sola la ocupa entera."""

    left: float = 0.0
    top: float = 0.0
    width: float = 1.0
    height: float = 1.0

    def inner(self, child: Frame) -> Frame:
        """Un marco que está dicho dentro de este, dicho en el ancla."""
        return Frame(
            self.left + child.left * self.width,
            self.top + child.top * self.height,
            child.width * self.width,
            child.height * self.height,
        )


@dataclass(frozen=True, slots=True)
class Gradient:
    """degrees es la dirección; stops, posición de 0 a 1 y color."""

    degrees: float
    stops: tuple[tuple[float, str], ...]


@dataclass(frozen=True, slots=True)
class Outline:
    width: float
    color: str


@dataclass(frozen=True, slots=True)
class Picture:
    """part es la parte del libro con la imagen; crop, lo que se le quita a cada lado, de 0 a 1."""

    part: str
    # Izquierda, arriba, derecha y abajo.
    crop: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


@dataclass(frozen=True, slots=True)
class Run:
    """Un tramo de texto con un solo formato. El texto "\\n" es un salto de línea."""

    text: str
    family: str
    size: float
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    color: str = "#000000"


@dataclass(frozen=True, slots=True)
class Paragraph:
    """align es l, ctr, r o just. size es el alto de letra de un párrafo sin texto."""

    runs: tuple[Run, ...]
    align: str
    size: float


@dataclass(frozen=True, slots=True)
class TextBox:
    """El texto de una forma. anchor es t, ctr o b; margins va como en Picture.crop."""

    paragraphs: tuple[Paragraph, ...]
    anchor: str
    margins: tuple[float, float, float, float]
    wrap: bool = True
    # Si lo que no cabe se corta a lo ancho y a lo alto.
    clips: tuple[bool, bool] = (False, False)


@dataclass(frozen=True, slots=True)
class Shape:
    """
    Una imagen o una forma. kind es rect, roundRect, ellipse o line; las demás formas se ven
    como el rectángulo que ocupan. degrees gira en el sentido del reloj, después de voltear.
    """

    kind: str = "rect"
    frame: Frame = Frame()
    # Radio de las esquinas, como parte del lado menor.
    radius: float = 0.0
    degrees: float = 0.0
    flip_across: bool = False
    flip_down: bool = False
    fill: str | None = None
    gradient: Gradient | None = None
    outline: Outline | None = None
    picture: Picture | None = None
    text: TextBox | None = None


@dataclass(frozen=True, slots=True)
class Drawing:
    """
    Un objeto anclado. Con end va de una celda a otra y crece con ellas; sin end mide size, su
    ancho y su alto. Un grupo trae varias formas, de atrás hacia adelante. is_printed es la casilla
    "Imprimir objeto".
    """

    start: Corner
    end: Corner | None
    size: tuple[float, float] | None
    shapes: tuple[Shape, ...]
    is_printed: bool = True
