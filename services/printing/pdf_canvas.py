"""
Un PDF en el que se dibuja con puntos de impresora, desde la esquina de arriba a la izquierda.

ReportLab trabaja en puntos de 72 por pulgada desde abajo: el cambio se hace una vez por página.
"""

from __future__ import annotations

import io
import logging
import math
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from reportlab import rl_config
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFError, TTFont
from reportlab.pdfgen.canvas import Canvas

from domain.printing.box import Box
from domain.printing.letters import Letter
from domain.printing.page_setup import DOTS_PER_INCH
from services.printing.font_files import FALLBACK_FAMILIES, font_file, line_parts, own_font

logger = logging.getLogger(__name__)
# Las páginas van en binario: en texto (ASCII85) pesan una quinta parte más.
rl_config.useA85 = 0

POINTS_PER_DOT = 72 / DOTS_PER_INCH
_THOUSAND = 1000


class FontBook:
    """Las letras del PDF. Es la regla (Ruler) con que se colocan los textos."""

    def width(self, text: str, letter: Letter) -> float:
        return _width(text, letter)

    def ascent(self, letter: Letter) -> int:
        return _line_part(letter, 0)

    def descent(self, letter: Letter) -> int:
        return _line_part(letter, 1)

    def pieces(self, text: str, letter: Letter) -> tuple[tuple[str, str], ...]:
        """El texto en trozos, cada uno con el nombre de una letra que tiene todos sus signos."""
        return _pieces(text, letter.family, letter.bold, letter.italic)


class PdfCanvas:
    """Las páginas de un PDF. Los colores van en #rrggbb, o #rrggbbaa si son transparentes."""

    def __init__(self, title: str) -> None:
        self._raw = io.BytesIO()
        # Sin fecha ni autor: el mismo libro da el mismo archivo y no cuenta quién lo hizo.
        self._pen = Canvas(self._raw, invariant=1, pageCompression=1)
        self._pen.setTitle(title)
        self._pen.setAuthor("")
        self._pen.setCreator("Suite de ofimática")
        self.fonts = FontBook()

    @contextmanager
    def page(self, width: int, height: int) -> Iterator[None]:
        """Una página de ese tamaño; lo que se dibuje dentro va en ella."""
        self._pen.setPageSize((width * POINTS_PER_DOT, height * POINTS_PER_DOT))
        self._pen.transform(POINTS_PER_DOT, 0, 0, -POINTS_PER_DOT, 0, height * POINTS_PER_DOT)
        yield
        self._pen.showPage()

    def finish(self) -> bytes:
        self._pen.save()
        return self._raw.getvalue()

    @contextmanager
    def clipped(self, box: Box, kind: str = "rect", radius: float = 0) -> Iterator[None]:
        """Lo que se dibuje dentro no se sale del rectángulo, o de esa forma: ver shape."""
        self._pen.saveState()
        path = self._pen.beginPath()
        width, height = max(box.width, 0), max(box.height, 0)
        if kind == "ellipse":
            path.ellipse(box.left, box.top, width, height)
        elif kind == "roundRect":
            path.roundRect(box.left, box.top, width, height, radius)
        else:
            path.rect(box.left, box.top, width, height)
        self._pen.clipPath(path, stroke=0, fill=0)
        try:
            yield
        finally:
            self._pen.restoreState()

    @contextmanager
    def turned(self, box: Box, degrees: float, *, across: bool, down: bool) -> Iterator[None]:
        """Gira alrededor del centro del rectángulo, en el sentido del reloj, después de voltear."""
        x, y = box.left + box.width / 2, box.top + box.height / 2
        self._pen.saveState()
        self._pen.translate(x, y)
        # El eje vertical ya va hacia abajo: girar en positivo es el sentido del reloj.
        self._pen.rotate(degrees)
        self._pen.scale(-1 if across else 1, -1 if down else 1)
        self._pen.translate(-x, -y)
        try:
            yield
        finally:
            self._pen.restoreState()

    def fill(self, box: Box, color: str) -> None:
        self._pen.setFillColor(_color(color))
        self._pen.rect(box.left, box.top, box.width, box.height, stroke=0, fill=1)

    def shade(
        self,
        box: Box,
        degrees: float,
        stops: Sequence[tuple[float, str]],
        kind: str = "rect",
        radius: float = 0,
    ) -> None:
        """Un degradado en esa dirección, de lado a lado del rectángulo y recortado a la forma."""
        angle = math.radians(degrees)
        across, down = math.cos(angle), math.sin(angle)
        reach = (abs(across) * box.width + abs(down) * box.height) / 2
        x, y = box.left + box.width / 2, box.top + box.height / 2
        colors = [_color(color) for _, color in stops]
        alphas = {color.alpha for color in colors}
        if len(alphas) > 1:
            # Un degradado del PDF tiene una sola transparencia: las distintas van sobre el papel.
            colors, alphas = [_over_paper(color) for color in colors], {1.0}
        with self.clipped(box, kind, radius):
            self._pen.setFillAlpha(alphas.pop())
            self._pen.linearGradient(
                x - across * reach, y - down * reach, x + across * reach, y + down * reach,
                colors, [at for at, _ in stops],
            )  # fmt: skip

    def line(
        self,
        start: tuple[float, float],
        end: tuple[float, float],
        width: float,
        color: str,
        dash: Sequence[float] = (),
    ) -> None:
        self._pen.setStrokeColor(_color(color))
        self._pen.setLineWidth(width)
        self._pen.setDash(list(dash))
        self._pen.line(*start, *end)
        self._pen.setDash([])

    def shape(
        self,
        kind: str,
        box: Box,
        *,
        fill: str | None = None,
        line: tuple[float, str] | None = None,
        radius: float = 0,
    ) -> None:
        """kind es line, ellipse, roundRect o rect. line es el grosor y el color del contorno."""
        if fill is not None:
            self._pen.setFillColor(_color(fill))
        if line is not None:
            self._pen.setLineWidth(line[0])
            self._pen.setStrokeColor(_color(line[1]))
        look = {"stroke": int(line is not None), "fill": int(fill is not None)}
        if kind == "line":
            if line is not None:
                self._pen.line(box.left, box.top, box.right, box.bottom)
        elif kind == "ellipse":
            self._pen.ellipse(box.left, box.top, box.right, box.bottom, **look)
        elif kind == "roundRect":
            self._pen.roundRect(box.left, box.top, box.width, box.height, radius, **look)
        else:
            self._pen.rect(box.left, box.top, box.width, box.height, **look)

    def text(
        self, text: str, left: float, base: float, letter: Letter, color: str, most: float = 0
    ) -> None:
        """base es la línea en que se apoya. Con most, se estrecha si es más ancho que eso."""
        width = self.fonts.width(text, letter)
        if width <= 0:
            return
        squeeze = min(most / width, 1) if most else 1
        self._pen.saveState()
        self._pen.setFillColor(_color(color))
        self._pen.translate(left, base)
        # Las letras se dibujan hacia arriba.
        self._pen.scale(squeeze, -1)
        at = 0.0
        for font, piece in self.fonts.pieces(text, letter):
            ideal = pdfmetrics.stringWidth(piece, font, letter.size)
            real = sum(_dots(font, one, letter.size) for one in piece)
            pen = self._pen.beginText(at, 0)
            pen.setFont(font, letter.size)
            # La diferencia con lo que ocupa en la impresora se reparte entre las letras.
            pen.setCharSpace((real - ideal) / len(piece))
            pen.textOut(piece)
            self._pen.drawText(pen)
            at += real
        self._pen.restoreState()

    def picture(
        self, data: bytes, box: Box, crop: tuple[float, float, float, float] = (0, 0, 0, 0)
    ) -> bool:
        """crop es lo que se quita a cada lado, de 0 a 1. False si la imagen no se entiende."""
        image = _image(data)
        if image is None:
            return False
        left, top, right, bottom = crop
        across, down = 1 - left - right, 1 - top - bottom
        if across <= 0 or down <= 0 or box.width <= 0 or box.height <= 0:
            return True
        width, height = box.width / across, box.height / down
        with self.clipped(box):
            self._pen.translate(box.left - left * width, box.top - top * height + height)
            self._pen.scale(1, -1)
            # La transparencia del último relleno valdría también para la imagen.
            self._pen.setFillAlpha(1)
            self._pen.drawImage(image, 0, 0, width, height, mask="auto")
        return True


# Un mismo texto se mide varias veces: al colocarlo, al recortarlo y al escribirlo.
@lru_cache(maxsize=16_384)
def _width(text: str, letter: Letter) -> float:
    return sum(
        _dots(font, character, letter.size)
        for font, piece in _pieces(text, letter.family, letter.bold, letter.italic)
        for character in piece
    )


@lru_cache(maxsize=16_384)
def _pieces(text: str, family: str, bold: bool, italic: bool) -> tuple[tuple[str, str], ...]:
    found: list[tuple[str, str]] = []
    for character in text:
        name = _font_with(character, family, bold, italic)
        if found and found[-1][0] == name:
            found[-1] = name, found[-1][1] + character
        else:
            found.append((name, character))
    return tuple(found)


@lru_cache(maxsize=1024)
def _line_part(letter: Letter, index: int) -> int:
    face = pdfmetrics.getFont(_registered(letter.family, letter.bold, letter.italic)).face
    return math.floor(line_parts(Path(face.filename))[index] * letter.size + 0.5)


def _dots(font: str, character: str, size: int) -> int:
    """Excel coloca cada carácter en un punto entero de la impresora."""
    return math.floor(_advance(font, character) * size / _THOUSAND + 0.5)


@lru_cache(maxsize=256)
def _registered(family: str, bold: bool, italic: bool) -> str:
    """El nombre con que ReportLab conoce una letra. Sin su archivo, se usa Carlito."""
    path = font_file(family, bold, italic)
    if path is not None:
        name = _register(path)
        if name is not None:
            return name
    found = _register(own_font(bold, italic))
    assert found is not None
    return found


@lru_cache(maxsize=256)
def _register(path: Path) -> str | None:
    name = f"suite-{path.stem}"
    try:
        pdfmetrics.registerFont(TTFont(name, str(path)))
    except (TTFError, OSError) as exc:
        logger.warning("No se pudo usar la letra %s: %s.", path.name, type(exc).__name__)
        return None
    return name


@lru_cache(maxsize=4096)
def _font_with(character: str, family: str, bold: bool, italic: bool) -> str:
    own = _registered(family, bold, italic)
    others = (_registered(name, bold, italic) for name in FALLBACK_FAMILIES)
    for name in (own, *others):
        if ord(character) in pdfmetrics.getFont(name).face.charToGlyph:
            return name
    return own


@lru_cache(maxsize=8192)
def _advance(font: str, character: str) -> float:
    """En milésimas del tamaño."""
    return pdfmetrics.stringWidth(character, font, _THOUSAND)


@lru_cache(maxsize=64)
def _image(data: bytes) -> ImageReader | None:
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            kind = "RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB"
            return ImageReader(image.convert(kind))
    except (UnidentifiedImageError, OSError, ValueError):
        return None


@lru_cache(maxsize=1024)
def _color(text: str) -> Color:
    return HexColor(text, hasAlpha=len(text) == len("#rrggbbaa"))


def _over_paper(color: Color) -> Color:
    """Como se ve un color transparente sobre el blanco."""
    return Color(*(part * color.alpha + 1 - color.alpha for part in color.rgb()))
