"""
Una fórmula como se escribe en la pantalla y como va en el archivo.

En el archivo todo va en inglés: SUM(A1,2.5). En la pantalla los separadores son los del Excel en
español, SUM(A1;2,5), y al escribir se entiende el nombre de la función en los dos idiomas.
Medido en tests/fixtures/excel_typing.json.
"""

from __future__ import annotations

import re

from domain.formulas.function_names import english_name, file_name, is_function, screen_name
from domain.formulas.inspection import shown_name
from domain.formulas.spanish import ERROR_CODES, ERROR_TEXTS

_WORD = r"(?:[^\W\d]|\$)[\w.?$]*"
# En orden: lo que no se toca (textos, hojas entre comillas) va antes que las palabras, y ellas
# antes que los números, para que el 1 de A1 no sea uno.
_KEEP = r"""(?P<keep>"(?:[^"]|"")*"|'(?:[^']|'')*')"""
_BRACKET = r"(?P<bracket>\[(?:'.|[^\[\]']|\[(?:'.|[^\[\]'])*\])*\])"
_ERROR = "|".join(re.escape(text) for text in sorted({*ERROR_CODES, *ERROR_TEXTS}, reverse=True))
_REST = rf"(?P<error>{_ERROR})|(?P<word>{_WORD})(?P<open>\s*\()?"
# Un nombre puede llevar \, pero en la pantalla ese signo separa las columnas de una matriz.
_RX_TYPED = re.compile(
    rf"{_KEEP}|{_BRACKET}|{_REST}|(?P<number>(?:\d[\d.]*,?\d*|,\d+)(?:E[+-]?\d+)?)|(?P<mark>[;,\\{{}}()@])",
    re.IGNORECASE,
)
_RX_FILE = re.compile(
    rf"{_KEEP}|{_BRACKET}|{_REST}|(?P<number>(?:\d+\.?\d*|\.\d+)(?:E[+-]?\d+)?)|(?P<mark>[,{{}}])",
    re.IGNORECASE,
)
_RX_REFERENCE = re.compile(r"\$?[A-Z]{1,3}(?:\$?\d+)?|\$\d+", re.IGNORECASE)
_RX_VALUE_END = re.compile(r"""[\w.)\]}"'%!]\s*$""")
_LOGICALS = {"VERDADERO": "TRUE", "FALSO": "FALSE", "TRUE": "TRUE", "FALSE": "FALSE"}
# Sus parámetros llevan otro prefijo en el archivo, que falta medir.
_NOT_YET = {"LET", "LAMBDA"}

_TABLE_PARTS = {
    "#TODO": "#All",
    "#DATOS": "#Data",
    "#ENCABEZADOS": "#Headers",
    "#TOTALES": "#Totals",
    "#ESTA FILA": "#This Row",
}
_THIS_ROW = "[#This Row]"
_RX_TABLE_PART = re.compile(r"#[^\[\]]+")
_RX_PLAIN_COLUMN = re.compile(r"[^\W\d]\w*")
_SEPARATORS = "Separa los argumentos con ; y escribe los decimales con coma."


class LocalFormulaError(ValueError):
    """Lo escrito no es una fórmula que se pueda leer. El mensaje se muestra tal cual."""


def to_file(text: str) -> str:
    """Lo escrito tras el signo igual, como va en el archivo. Cierra los paréntesis que falten."""
    depth, braces, last = 0, False, 0
    pieces: list[str] = []
    for match in _RX_TYPED.finditer(text):
        pieces.append(text[last : match.start()])
        last = match.end()
        found = match.group()
        if match["bracket"]:
            found = _bracket_to_file(found)
        elif match["error"]:
            found = ERROR_CODES.get(found.upper(), found.upper())
        elif match["word"]:
            found = _word_to_file(match["word"], match["open"] or "")
            depth += bool(match["open"])
        elif match["number"]:
            if found[0] == "," and _RX_VALUE_END.search(text[: match.start()]):
                # SUM(A1,2): esa coma separa, no es la de un decimal.
                raise LocalFormulaError(_SEPARATORS)
            found = _number_to_file(found)
        elif mark := match["mark"]:
            if mark == "@":
                raise LocalFormulaError("Todavía no se puede escribir una referencia con @.")
            if mark == "," or (mark == "\\" and not braces):
                raise LocalFormulaError(_SEPARATORS)
            depth += (mark == "(") - (mark == ")")
            braces = mark == "{" or (braces and mark != "}")
            found = "," if mark == "\\" or (mark == ";" and not braces) else mark
        pieces.append(found)
    return "".join([*pieces, text[last:]]).rstrip() + ")" * depth


def to_screen(text: str) -> str:
    """La fórmula del archivo como se muestra para editarla, sin el signo igual."""
    braces = False

    def change(match: re.Match[str]) -> str:
        nonlocal braces
        found = match.group()
        if match["bracket"]:
            return _bracket_to_screen(found)
        if match["error"]:
            return ERROR_TEXTS.get(found.upper(), found)
        if match["word"] and match["open"]:
            return screen_name(shown_name(match["word"].upper())) + match["open"]
        if match["number"]:
            return found.replace(".", ",")
        if mark := match["mark"]:
            braces = mark == "{" or (braces and mark != "}")
            return ("\\" if braces else ";") if mark == "," else mark
        return found

    return _RX_FILE.sub(change, text)


def _word_to_file(word: str, opening: str) -> str:
    if not opening:
        if _RX_REFERENCE.fullmatch(word):
            return word.upper()
        return _LOGICALS.get(word.upper(), word)
    name = english_name(shown_name(word.upper()))
    if name in _NOT_YET:
        raise LocalFormulaError(f"Todavía no se puede escribir la función {name}.")
    # SUM (A1) lleva a Excel a leer SUM como un nombre: el espacio sobra.
    return file_name(name) + ("(" if is_function(name) else opening)


def _number_to_file(number: str) -> str:
    if "." in number:
        # 1.500 son mil quinientos o uno y medio: Excel tampoco lo acepta.
        raise LocalFormulaError("Escribe los números sin puntos: los decimales van con coma.")
    before, comma, after = number.partition(",")
    if not comma:
        return number
    return f"{before or '0'}.{after}" if after[:1].isdigit() else before + after


def _bracket_to_file(text: str) -> str:
    """[@Costo] es [[#This Row],[Costo]]. El nombre de una columna no se toca."""
    text = _RX_TABLE_PART.sub(lambda m: _TABLE_PARTS.get(m.group().upper(), m.group()), text)
    if not text.startswith("[@"):
        return re.sub(r"\]\s*;\s*\[", "],[", text)
    column = text[2:-1]
    if not column:
        return _THIS_ROW
    return f"[{_THIS_ROW},{column if column.startswith('[') else f'[{column}]'}]"


def _bracket_to_screen(text: str) -> str:
    start = f"[{_THIS_ROW},"
    if text == _THIS_ROW:
        return "[@]"
    if not text.startswith(start):
        return text.replace("],[", "];[")
    column = text[len(start) : -1]
    plain = _RX_PLAIN_COLUMN.fullmatch(column[1:-1])
    return f"[@{column[1:-1] if plain else column}]"
