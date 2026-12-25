"""El encabezado y el pie de una página: qué dice cada una de sus tres partes y con qué letra."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import datetime

from domain.printing.page_setup import HeaderFooter

SECTIONS = "LCR"
# &"letra,estilo", &K y su color, &14, &P con lo que se suma, y los de un solo signo. Excel suma una
# cifra y nada más: &P+10 es la página más 1, seguida de un 0.
_RX_CODE = re.compile(
    r'&(?:"(?P<font>[^"]*)"|K(?P<color>[0-9A-Fa-f]{6}|\d\d[+-]\d{3})|(?P<size>\d+)'
    r"|(?P<page>P)(?P<more>[+-]\d)?|(?P<code>.))",
    re.DOTALL,
)
_STYLES_BOLD = ("bold", "negrita")
_STYLES_ITALIC = ("italic", "cursiva", "oblique")


@dataclass(frozen=True, slots=True)
class HeaderFont:
    """name y size vacíos son los de la letra normal del libro. color va en RRGGBB."""

    name: str | None = None
    size: float | None = None
    bold: bool = False
    italic: bool = False
    underline: str | None = None
    strike: bool = False
    script: str | None = None
    color: str | None = None


@dataclass(frozen=True, slots=True)
class HeaderRun:
    text: str
    font: HeaderFont


@dataclass(frozen=True, slots=True)
class PageFacts:
    """Lo que un encabezado puede decir. number es el número impreso, no la posición."""

    number: int
    count: int
    now: datetime
    sheet: str
    file: str
    folder: str


@dataclass(frozen=True, slots=True)
class HeaderParts:
    """Las líneas de la izquierda, del centro y de la derecha; cada línea, sus tramos."""

    left: tuple[tuple[HeaderRun, ...], ...] = ()
    center: tuple[tuple[HeaderRun, ...], ...] = ()
    right: tuple[tuple[HeaderRun, ...], ...] = ()


def texts_of(setup: HeaderFooter, position: int, number: int) -> tuple[str, str]:
    """El encabezado y el pie que tocan a una página: position cuenta desde 0; number, el impreso."""
    if setup.differs_first and position == 0:
        return setup.first_header, setup.first_footer
    if setup.differs_even and number % 2 == 0:
        return setup.even_header, setup.even_footer
    return setup.odd_header, setup.odd_footer


def header_parts(text: str, facts: PageFacts) -> HeaderParts:
    """Lo que va antes del primer &L, &C o &R es del centro."""
    runs: dict[str, list[HeaderRun]] = {section: [] for section in SECTIONS}
    section, font, at = "C", HeaderFont(), 0

    def add(piece: str) -> None:
        found = runs[section]
        if piece and found and found[-1].font == font:
            found[-1] = HeaderRun(found[-1].text + piece, font)
        elif piece:
            found.append(HeaderRun(piece, font))

    for match in _RX_CODE.finditer(text):
        add(text[at : match.start()])
        at = match.end()
        code = match["code"]
        if code in tuple(SECTIONS):
            section, font = code, HeaderFont()
        elif match["font"] is not None:
            font = _with_name(font, match["font"])
        elif match["size"]:
            font = replace(font, size=float(match["size"]))
        elif match["color"]:
            # Un color del tema con su matiz se deja en negro.
            font = replace(font, color=match["color"] if len(match["color"]) == 6 else None)
        elif match["page"]:
            add(str(facts.number + int(match["more"] or 0)))
        elif code in _TOGGLES:
            font = _TOGGLES[code](font)
        else:
            add(_value(code, facts))
    add(text[at:])
    return HeaderParts(*(_lines(runs[one]) for one in SECTIONS))


def _script(font: HeaderFont, script: str) -> HeaderFont:
    return replace(font, script=None if font.script == script else script)


def _underline(font: HeaderFont, kind: str) -> HeaderFont:
    return replace(font, underline=None if font.underline == kind else kind)


# Cada uno se enciende la primera vez y se apaga la segunda.
_TOGGLES = {
    "B": lambda font: replace(font, bold=not font.bold),
    "I": lambda font: replace(font, italic=not font.italic),
    "S": lambda font: replace(font, strike=not font.strike),
    "U": lambda font: _underline(font, "single"),
    "E": lambda font: _underline(font, "double"),
    "X": lambda font: _script(font, "superscript"),
    "Y": lambda font: _script(font, "subscript"),
}


def _with_name(font: HeaderFont, text: str) -> HeaderFont:
    """'Arial,Bold Italic'; un guion es la letra normal."""
    name, _, style = text.partition(",")
    words = style.casefold()
    return replace(
        font,
        name=None if name in ("", "-") else name,
        bold=any(word in words for word in _STYLES_BOLD),
        italic=any(word in words for word in _STYLES_ITALIC),
    )


def _value(code: str, facts: PageFacts) -> str:
    now = facts.now
    found = {
        "&": "&",
        "N": str(facts.count),
        "D": f"{now.day:02}/{now.month:02}/{now.year}",
        "T": f"{now.hour:02}:{now.minute:02}",
        "A": facts.sheet,
        "F": facts.file,
        "Z": facts.folder,
    }
    # Lo que no se conoce, como la imagen (&G), no deja texto.
    return found.get(code, "")


def _lines(runs: list[HeaderRun]) -> tuple[tuple[HeaderRun, ...], ...]:
    if not runs:
        return ()
    lines: list[list[HeaderRun]] = [[]]
    for run in runs:
        for i, piece in enumerate(run.text.replace("\r\n", "\n").split("\n")):
            if i:
                lines.append([])
            if piece:
                lines[-1].append(replace(run, text=piece))
    return tuple(tuple(line) for line in lines)
