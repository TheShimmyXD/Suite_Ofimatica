"""
Lee un formato de Excel escrito como en el Excel del autor: coma decimal, punto de miles, y en
fechas d, m, y, h, s. Ahí aaaa no es el año, es el día de la semana.

Lo que se acepta salió de Excel. Lo que Excel rechaza, o no se midió, es FormatError.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum, auto
from functools import lru_cache

from domain.formats.names import OWN_NAMES, REGIONS, DateNames

_MOST_SECTIONS = 4
_MOST_SECOND_DECIMALS = 3
_COLORS = {"NEGRO", "AZUL", "CIAN", "VERDE", "MAGENTA", "ROJO", "BLANCO", "AMARILLO"}
_MOST_COLORS = 56
# Fecha larga y hora de Windows en español de Colombia.
_SYSTEM_FORMATS = {"F800": 'dddd, d "de" mmmm "de" yyyy', "F400": "h:mm:ss\u202fAM/PM"}

_RX_COLOR = re.compile(r"COLOR ?(\d+)")
_RX_CONDITION = re.compile(r"(<>|<=|>=|=|<|>)(-?\d+(?:,\d+)?)")
_RX_REGION = re.compile(r"\$([^-]*)(?:-([0-9A-F]+))?", re.IGNORECASE)
_RX_ELAPSED = re.compile(r"h+|m+|s+", re.IGNORECASE)
_RX_DATE = re.compile(r"d+|m+|y+|h+|s+|e+|b+|g+|a{3,}", re.IGNORECASE)
# Va en el texto delante del carácter que rellena la celda, el que sigue a un asterisco.
FILL = "\0"
# Letras que Excel no deja escribir sin comillas.
_FORBIDDEN = set("BENnÉé")


class FormatError(ValueError):
    """Excel da #VALUE! con ese formato."""


class Kind(Enum):
    LITERAL = auto()
    DIGIT = auto()  # 0, # o ?
    FIXED = auto()  # del 1 al 9: vale en una fracción, 0 3/4
    DECIMAL = auto()
    GROUP = auto()
    PERCENT = auto()
    EXPONENT = auto()
    SLASH = auto()
    GENERAL = auto()
    TEXT = auto()
    DATE = auto()
    MINUTES = auto()
    ELAPSED = auto()
    HALF_DAY = auto()


@dataclass(frozen=True)
class Token:
    kind: Kind
    text: str


@dataclass(frozen=True)
class Condition:
    operator: str
    limit: float

    def accepts(self, number: float) -> bool:
        return _COMPARE[self.operator](number, self.limit)

    @property
    def only_negatives(self) -> bool:
        return self.limit <= 0 and self.operator == "<" or self.limit < 0 and self.operator == "<="

    @property
    def leaves_no_minus(self) -> bool:
        """Lo que no la cumple se escribe sin signo, como en la segunda sección corriente."""
        return self.limit < 0 or self.limit == 0 and self.operator in (">", ">=")


_COMPARE: dict[str, Callable[[float, float], bool]] = {
    "=": lambda number, limit: number == limit,
    "<>": lambda number, limit: number != limit,
    "<": lambda number, limit: number < limit,
    ">": lambda number, limit: number > limit,
    "<=": lambda number, limit: number <= limit,
    ">=": lambda number, limit: number >= limit,
}


@dataclass(frozen=True)
class Section:
    tokens: tuple[Token, ...]
    condition: Condition | None = None
    names: DateNames = OWN_NAMES
    # Como lo escribe el formato: ROJO o COLOR 10.
    color: str | None = None

    def has(self, *kinds: Kind) -> bool:
        return any(token.kind in kinds for token in self.tokens)

    @property
    def is_date(self) -> bool:
        return self.has(Kind.DATE, Kind.MINUTES, Kind.ELAPSED, Kind.HALF_DAY)

    @property
    def is_general(self) -> bool:
        return [token.kind for token in self.tokens] == [Kind.GENERAL]


@dataclass(frozen=True)
class FormatCode:
    """text es None si el formato no dice cómo escribir un texto: queda igual."""

    numbers: tuple[Section, ...]
    text: Section | None


@lru_cache(maxsize=1024)
def parse_format(code: str) -> FormatCode:
    sections = [_Scanner(part).section() for part in _split(code)]
    if len(sections) > _MOST_SECTIONS:
        raise FormatError("más de cuatro secciones")
    if len(sections) == _MOST_SECTIONS or sections[-1].has(Kind.TEXT):
        *numbers, text = sections
    else:
        numbers, text = sections, None
    if any(section.has(Kind.TEXT) for section in numbers):
        raise FormatError("una @ antes de la última sección")
    return FormatCode(tuple(numbers), text)


def _split(code: str) -> list[str]:
    """Corta en cada punto y coma que no esté entre comillas, entre corchetes ni escapado."""
    parts, start, position = [], 0, 0
    while position < len(code):
        character = code[position]
        if character in '"[':
            position = _closing(code, position)
        elif character in "\\_*":
            position += 1
        elif character == ";":
            parts.append(code[start:position])
            start = position + 1
        position += 1
    return [*parts, code[start:]]


def _closing(code: str, start: int) -> int:
    end = code.find('"' if code[start] == '"' else "]", start + 1)
    if end < 0:
        raise FormatError("unas comillas o un corchete sin cerrar")
    return end


class _Scanner:
    """Parte una sección en piezas."""

    def __init__(self, code: str) -> None:
        self._code = code
        self._position = 0
        self._tokens: list[Token] = []
        self._condition: Condition | None = None
        self._names = OWN_NAMES
        self._color: str | None = None

    def section(self) -> Section:
        while self._position < len(self._code):
            self._next()
        section = Section(tuple(self._tokens), self._condition, self._names, self._color)
        if section.is_date:
            return replace(section, tokens=tuple(_date_tokens(self._tokens)))
        _check_number(section)
        return section

    def _add(self, kind: Kind, text: str) -> None:
        self._tokens.append(Token(kind, text))

    def _next(self) -> None:
        code, start = self._code, self._position
        character, rest = code[start], code[start:]
        if character == '"':
            end = _closing(code, start)
            self._add(Kind.LITERAL, code[start + 1 : end])
            self._position = end + 1
        elif character == "[":
            end = _closing(code, start)
            self._position = end + 1
            self._bracket(code[start + 1 : end])
        elif character in "\\_*":
            self._escape(character, code[start + 1 : start + 2])
            self._position += 2
        elif rest[:7].upper() == "GENERAL":
            self._add(Kind.GENERAL, "")
            self._position += 7
        elif rest[:5].upper() == "AM/PM":
            self._add(Kind.HALF_DAY, "")
            self._position += 5
        elif rest[:2] in ("E+", "E-") and self._tokens:
            self._add(Kind.EXPONENT, rest[:2])
            self._position += 2
        elif character not in _FORBIDDEN - {"e"} and (match := _RX_DATE.match(rest)):
            self._add(Kind.DATE, match.group().lower())
            self._position += match.end()
        elif character in _FORBIDDEN:
            raise FormatError(f"la letra {character} va entre comillas")
        else:
            self._add(_SYMBOLS.get(character, Kind.LITERAL), character)
            self._position += 1

    def _escape(self, mark: str, character: str) -> None:
        if not character:
            raise FormatError("falta el carácter que sigue")
        # _x deja el ancho de una x; *x rellena la celda con x.
        text = {"\\": character, "_": " ", "*": FILL + character}[mark]
        self._add(Kind.LITERAL, text)

    def _bracket(self, content: str) -> None:
        name = content.upper()
        color = _RX_COLOR.fullmatch(name)
        if name in _COLORS or color and 1 <= int(color[1]) <= _MOST_COLORS:
            self._color = name
            return
        if condition := _RX_CONDITION.fullmatch(content):
            limit = float(condition[2].replace(",", "."))
            self._condition = Condition(condition[1], limit)
        elif region := _RX_REGION.fullmatch(content):
            self._region(region[1], (region[2] or "").upper())
        elif _RX_ELAPSED.fullmatch(content):
            self._add(Kind.ELAPSED, content.lower())
        else:
            raise FormatError(f"[{content}] no se conoce")

    def _region(self, currency: str, code: str) -> None:
        if currency:
            self._add(Kind.LITERAL, currency)
        if code in _SYSTEM_FORMATS:
            # Lo que sigue se ignora: manda el formato de Windows.
            self._code, self._position = _SYSTEM_FORMATS[code], 0
            self._tokens.clear()
        elif code in REGIONS:
            self._names = REGIONS[code]
        elif code and not currency:
            raise FormatError(f"la región {code} no está medida")


_SYMBOLS = {
    **dict.fromkeys("0#?", Kind.DIGIT),
    **dict.fromkeys("123456789", Kind.FIXED),
    ",": Kind.DECIMAL,
    ".": Kind.GROUP,
    "%": Kind.PERCENT,
    "/": Kind.SLASH,
    "@": Kind.TEXT,
}


def _date_tokens(tokens: list[Token]) -> list[Token]:
    """En una fecha, la coma con ceros son decimales de segundo; la m junto a h o s, minutos."""
    result: list[Token] = []
    position = 0
    while position < len(tokens):
        token = tokens[position]
        position += 1
        if token.kind is Kind.DECIMAL:
            zeros = 0
            while position < len(tokens) and tokens[position] == Token(Kind.DIGIT, "0"):
                zeros, position = zeros + 1, position + 1
            if zeros > _MOST_SECOND_DECIMALS:
                raise FormatError("un segundo lleva hasta tres decimales")
            token = Token(Kind.DECIMAL if zeros else Kind.LITERAL, "0" * zeros or ",")
        elif token.kind in (Kind.GROUP, Kind.SLASH):
            token = Token(Kind.LITERAL, token.text)
        elif token.kind not in _IN_DATES:
            raise FormatError("una fecha no se mezcla con un número")
        result.append(token)
    if any(t.kind is Kind.ELAPSED for t in result) and any(t.kind is Kind.HALF_DAY for t in result):
        raise FormatError("horas acumuladas con a. m. y p. m.")
    return _with_minutes(result)


_IN_DATES = {Kind.LITERAL, Kind.DATE, Kind.ELAPSED, Kind.HALF_DAY}


def _with_minutes(tokens: list[Token]) -> list[Token]:
    parts = [i for i, token in enumerate(tokens) if token.kind in (Kind.DATE, Kind.ELAPSED)]
    result = list(tokens)
    for order, index in enumerate(parts):
        if tokens[index].text not in ("m", "mm") or tokens[index].kind is Kind.ELAPSED:
            continue
        before = tokens[parts[order - 1]].text[0] if order else ""
        after = tokens[parts[order + 1]].text[0] if order + 1 < len(parts) else ""
        if before in ("h", "s") or after == "s":
            result[index] = Token(Kind.MINUTES, tokens[index].text)
    return result


def _check_number(section: Section) -> None:
    kinds = [token.kind for token in section.tokens]
    others = set(kinds) - {Kind.LITERAL}
    if others & {Kind.TEXT, Kind.GENERAL} and len(others) > 1:
        raise FormatError("una @ o General no se mezclan con cifras")
    digits = (Kind.DIGIT, Kind.FIXED)
    for index, kind in enumerate(kinds):
        before = kinds[index - 1] if index else None
        after = kinds[index + 1] if index + 1 < len(kinds) else None
        if kind is Kind.EXPONENT and after is not Kind.DIGIT:
            raise FormatError("un exponente sin cifras")
        if kind is Kind.SLASH and (before not in digits or after not in digits):
            raise FormatError("una fracción sin cifras")
    if kinds.count(Kind.SLASH) > 1 or kinds.count(Kind.EXPONENT) > 1:
        raise FormatError("dos fracciones o dos exponentes")
    if Kind.SLASH in kinds and (Kind.DECIMAL in kinds or Kind.EXPONENT in kinds):
        raise FormatError("una fracción con decimales")
