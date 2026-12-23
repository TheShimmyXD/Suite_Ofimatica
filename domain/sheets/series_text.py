"""
Textos que Excel sabe continuar: días, meses, trimestres, ordinales y los que llevan un número.

Medido con Excel 2024 en español (tests/fixtures/excel_copying.json): también conoce los días y
los meses en inglés, y a un texto que no reconoce lo copia.
"""

from __future__ import annotations

import re
from collections.abc import Hashable
from dataclasses import dataclass

from domain.formats.names import REGIONS

# A partir de aquí el número da la vuelta a 0.
_TOP = 2**32
_QUARTERS = 4
_NO_ACCENTS = str.maketrans("áéíóú", "aeiou")
_SPANISH, _ENGLISH = REGIONS["240A"], REGIONS["409"]
# En el orden en que las mira Excel: "mar" es marzo, también después de "lun". Los meses cortos van
# sin punto.
_LISTS = (
    tuple(name.rstrip(".") for name in _SPANISH.short_months),
    _SPANISH.months,
    _SPANISH.short_days,
    _SPANISH.days,
    _ENGLISH.short_months,
    _ENGLISH.months,
    _ENGLISH.short_days,
    _ENGLISH.days,
)
# Por la última cifra. 1 y 3 tienen además la forma "er"; el 11 y el 12 van aparte.
_ORDINALS = ("mo", "ro", "do", "ro", "to", "to", "to", "mo", "vo", "no")
_ELEVENTH = {11: "mo", 12: "mo"}
_RX_QUARTER = re.compile(
    r"(?P<word>t|trim\.?|trimestre)(?P<gap>\s*)(?P<number>[1-4])", re.IGNORECASE
)
_RX_QUARTER_OF = re.compile(
    r"(?P<number>[1-4])(?P<ordinal>er|[rdt][oa])?(?P<word>\s*(?:t|trim\.?|trimestre))"
    r"(?:(?P<gap>[\s-]*)(?P<year>\d{4}|\d{2}))?",
    re.IGNORECASE,
)
_RX_LEADING = re.compile(
    r"(?P<number>\d+)(?P<ordinal>er|[mrdtvn][oa]|[oa\u00ba\u00aa])?(?P<rest>\s.*)?",
    re.DOTALL | re.IGNORECASE,
)
_RX_TRAILING = re.compile(r"(?P<text>.*?)(?P<number>\d+)", re.DOTALL)


@dataclass(frozen=True, slots=True)
class Writer:
    """Escribe el texto de otro puesto con la forma del primero."""

    kind: str
    before: str = ""
    after: str = ""
    # Cifras con ceros delante, o la terminación de un ordinal.
    width: int = 0
    ending: str = ""
    names: tuple[str, ...] = ()

    def text(self, number: int) -> str:
        if self.kind == "name":
            return _cased(self.names[number % len(self.names)], self.before)
        if self.kind == "quarter":
            place = number % _QUARTERS + 1
            return f"{self.before}{_ordinal(place, self.ending)}{self.after}"
        if self.kind == "year":
            year, place = divmod(number, _QUARTERS)
            shown = f"{year % 10**self.width:0{self.width}d}"
            return f"{_ordinal(place + 1, self.ending)}{self.after}{shown}"
        # Al bajar de 0 vuelve a subir: Item 1, Item 0, Item 1.
        number = abs(number) % _TOP
        if self.kind == "leading":
            return f"{_ordinal(number, self.ending)}{self.after}"
        return f"{self.before}{number:0{self.width}d}"


@dataclass(frozen=True, slots=True)
class Counted:
    """
    Un texto con su puesto en una serie. Dos textos con la misma key son de la misma serie.

    cycle es cuántos puestos hay antes de volver a empezar.
    """

    key: Hashable
    number: int
    writer: Writer
    cycle: int | None = None


def counted(text: str) -> Counted | None:
    """El puesto de un texto en su serie, o None si solo se copia."""
    text = text.rstrip(" ")
    return _name(text) or _quarter(text) or _leading(text) or _trailing(text)


def with_width(items: list[Counted]) -> Writer:
    """La forma del primero, con los ceros delante que lleve cualquiera."""
    first = items[0].writer
    widest = max(item.writer.width for item in items)
    if first.kind != "trailing" or widest == first.width:
        return first
    return Writer(first.kind, first.before, first.after, widest)


def _name(text: str) -> Counted | None:
    word = _plain(text)
    for names in _LISTS:
        plain = [_plain(name) for name in names]
        if word in plain:
            return Counted(names, plain.index(word), Writer("name", text, names=names), len(names))
    return None


def _quarter(text: str) -> Counted | None:
    if match := _RX_QUARTER.fullmatch(text):
        before = match["word"] + match["gap"]
        writer = Writer("quarter", before)
        key = "quarter", match["word"].casefold()
        return Counted(key, int(match["number"]) - 1, writer, _QUARTERS)
    match = _RX_QUARTER_OF.fullmatch(text)
    if match is None or not _is_ordinal(int(match["number"]), match["ordinal"] or ""):
        return None
    number, ending = int(match["number"]) - 1, _style(match["ordinal"])
    key = "quarter of", match["word"].strip().casefold()
    if match["year"] is None:
        # "4T" sin año no es un trimestre.
        if match["word"].strip().casefold() == "t":
            return None
        return Counted(key, number, Writer("quarter", "", match["word"], 0, ending), _QUARTERS)
    writer = Writer("year", "", match["word"] + match["gap"], len(match["year"]), ending)
    return Counted((*key, "year"), int(match["year"]) * _QUARTERS + number, writer)


def _leading(text: str) -> Counted | None:
    match = _RX_LEADING.fullmatch(text)
    if match is None or not (match["ordinal"] or match["rest"]) or int(match["number"]) >= _TOP:
        return None
    ordinal, rest = match["ordinal"] or "", match["rest"] or ""
    if not _is_ordinal(int(match["number"]), ordinal):
        return None
    key = "leading", bool(ordinal), rest.strip().casefold()
    return Counted(key, int(match["number"]), Writer("leading", "", rest, 0, _style(ordinal)))


def _trailing(text: str) -> Counted | None:
    match = _RX_TRAILING.fullmatch(text)
    if match is None or int(match["number"]) >= _TOP:
        return None
    digits = match["number"]
    writer = Writer("trailing", match["text"], "", len(digits) if digits[0] == "0" else 0)
    return Counted(("trailing", match["text"].strip().casefold()), int(digits), writer)


def _is_ordinal(number: int, ordinal: str) -> bool:
    """Si esa terminación es la de ese número: "11vo" y "100to" no lo son."""
    ordinal = ordinal.casefold()
    return len(ordinal) < 2 or _ordinal(number, _style(ordinal)) == f"{number}{ordinal}"


def _style(ordinal: str | None) -> str:
    """ "er" para los que dicen 1er, y si no la letra final: 1ro o 1ra. Una letra sola se repite."""
    ordinal = (ordinal or "").casefold()
    return ordinal if len(ordinal) < 2 or ordinal == "er" else f"-{ordinal[-1]}"


def _ordinal(number: int, style: str) -> str:
    if len(style) < 2:
        return f"{number}{style}"
    ending = _ELEVENTH.get(number, _ORDINALS[number % 10])
    if style == "er":
        return f"{number}{'er' if ending == 'ro' else ending}"
    return f"{number}{ending[0]}{style[1]}"


def _plain(text: str) -> str:
    """Sin acentos ni mayúsculas, y sin un punto al final."""
    return text.casefold().translate(_NO_ACCENTS).removesuffix(".")


def _cased(name: str, like: str) -> str:
    if like.isupper():
        return name.upper()
    # "lUnes" se continúa en minúsculas.
    return name[0].upper() + name[1:] if like[:1].isupper() and like[1:].islower() else name.lower()
