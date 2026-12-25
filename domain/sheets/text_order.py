"""
En qué orden pone Excel dos textos al ordenar. Medido en excel_sorting.json (texts y characters).

Se comparan por partes, y cada una solo decide si las anteriores empatan: las letras sin tildes,
las tildes, las mayúsculas (si se piden) y, al final, los guiones y apóstrofos.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

# Lo que solo cuenta si todo lo demás empata: primero el apóstrofo y después los guiones.
_IGNORED = "'-\u2010\u2011\u2027"
# Los demás signos, en su orden. Van antes que los números, y los números antes que las letras.
_SIGNS = (
    '\u2012\u2013\u2014\u2015 \xa0\t\n\r!\u203c"#$%&()*,./:;?@[\\]^_`{|}~\xa1\xa6\xa8\xaf\xb4\xb8'
    "\xbf\u2016\u2017\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u201f\u2032\u2033\u2036\u2034\u2037"
    "\u2035\u2038\u2039\u203a\u203d\u203e\u203f\xa2\xa3\xa4\xa5\u20ac+<=\u2260>\xb1\xab\xbb\xd7\xf7"
    "\u2202\u2206\u2211\u221a\u2248\u2264\u2265\u25a0\u25cf\u2191\u2192\u2193\u2190\u2194\u2195\xa7"
    "\xa9\xac\xae\xb0\xb5\xb6\xb7\u2025\u2026\u2713\u2020\u2021\u2022\u2023\u2030\u2031\u203b"
)
_FRACTIONS = {"\xbc": 0.25, "\xbd": 0.5, "\xbe": 0.75}
_INFINITY = "\u221e"
# Letras que se leen como otras: ae, oe, ss. La barra de la o o la l pesa como una tilde.
_SPELLED = {
    "\xe6": "ae", "\u0153": "oe", "\xdf": "ss", "\xfe": "th", "\u2116": "no",
    "\u2122": "tm", "\u0133": "ij", "\u0131": "i", "\xf8": "o\u0335", "\u0142": "l\u0335",
    "\u0138": "k", "\u0149": "n\u0335", "\u0111": "d\u0335", "\xf0": "d\u0336", "\u0127": "h\u0335", "\u0140": "l\u0307",
}  # fmt: skip
# Aguda, grave, punto, circunfleja, diéresis, carón, breve, macrón, virgulilla, anillo, ogonek,
# cedilla, coma debajo, doble aguda y barra.
_MARKS = "\u0301\u0300\u0307\u0302\u0308\u030c\u0306\u0304\u0303\u030a\u0328\u0327\u0326\u030b\u0335\u0336"
_TILDE = "\u0303"
# Empatan del todo con su par de letras.
_SAME = "\xe6\u0153\xdf"
# Letras propias que van entre dos del español.
_BETWEEN = {
    "\u0192": ord("f") + 0.5,
    "\u014b": ord("n") + 0.7,
    "\u0167": ord("t") + 0.5,
    "\u017f": ord("s") + 0.5,
}

Rank = tuple[int, float]
Order = tuple[tuple[Rank, ...], tuple[int, ...], tuple[int, ...], tuple[tuple[int, int], ...]]


@lru_cache(maxsize=65_536)
def text_order(text: str, *, exact: bool = False) -> Order:
    """
    Con qué se compara un texto: el que va antes da algo menor. Dos que empatan dan lo mismo;
    exact es distinguir mayúsculas, y pone antes las minúsculas.
    """
    ranks: list[Rank] = []
    marks: list[int] = []
    cases: list[int] = []
    ignored: list[tuple[int, int]] = []
    for character in text:
        if character in _IGNORED:
            # Uno más adelante en el texto pesa menos: a-b va antes que -ab.
            ignored.append((-len(ranks), _IGNORED.index(character)))
            continue
        for rank, mark in _read(character):
            ranks.append(rank)
            marks.append(mark)
            cases.append(int(exact and character != character.lower()))
    return tuple(ranks), tuple(marks), tuple(cases), tuple(ignored)


@lru_cache(maxsize=4096)
def _read(character: str) -> tuple[tuple[Rank, int], ...]:
    """El lugar de cada letra que se lee en un carácter, y el peso de su tilde."""
    if character == "\u2024":
        character = "."
    if character in _SIGNS:
        return (((0, _SIGNS.index(character)), 0),)
    if character in _FRACTIONS:
        return (((1, _FRACTIONS[character]), 0),)
    if character == _INFINITY:
        return (((1, 10), 0),)
    lower = character.lower()
    if lower in _BETWEEN:
        return (((2, _BETWEEN[lower]), 0),)
    found: list[tuple[Rank, int]] = []
    for piece in unicodedata.normalize("NFKD", _SPELLED.get(lower, lower)):
        if unicodedata.combining(piece) and found:
            rank, _ = found[-1]
            if piece == _TILDE and rank == (2, ord("n")):
                # La eñe es otra letra, después de la n.
                found[-1] = ((2, ord("n") + 0.5), 0)
            else:
                found[-1] = (rank, _MARKS.find(piece) + 2)
        else:
            # Una letra en otra forma, como el ordinal o el cuadrado, va justo después de ella.
            is_shaped = lower not in _SAME and piece != unicodedata.normalize("NFD", lower)[0]
            found.append((_rank(piece), int(is_shaped)))
    return tuple(found)


def _rank(character: str) -> Rank:
    if character.isdecimal():
        return 1, int(character)
    return (2, ord(character)) if character.isascii() else (3, ord(character))
