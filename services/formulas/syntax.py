"""Revisa una fórmula antes de guardarla: con una mal escrita, Excel no abre el libro."""

from __future__ import annotations

import re

import formualizer as fz

from domain.formulas.inspection import shown_name
from domain.formulas.signatures import GIVE_RANGE, SIGNATURES

# Límites de Excel, medidos el 2026-12-22.
MAX_TEXT_IN_FORMULA = 255
MAX_NESTED_FUNCTIONS = 65

_BAD = "La fórmula está mal escrita."
_RX_TEXT = re.compile(r'"(?:[^"]|"")*"')
_RX_SHEET = re.compile(r"(?:'(?:[^']|'')*'|[^'!\[]*(?:\[[^\]]*\][^'!]*)?)!")
_RX_CELL = re.compile(r"\$?[A-Za-z]{1,3}\$?[0-9]+")
_RX_COLUMN = re.compile(r"\$?[A-Za-z]{1,3}")
_RX_ROW = re.compile(r"\$?[0-9]+")
_RX_NAME = re.compile(r"(?:[^\W\d]|\\)[\w.\\?]*")
# R, C y R1C1 son direcciones en el otro estilo de Excel: no pueden ser un nombre.
_RX_OTHER_STYLE = re.compile(r"R[0-9]*(?:C[0-9]*)?|C[0-9]*(?:R[0-9]*)?", re.IGNORECASE)
_ERRORS_IN_FILE = {"#DIV/0!", "#N/A", "#NAME?", "#NULL!", "#NUM!", "#REF!", "#VALUE!"}
_RANGE_OPERATORS = {":", ",", " "}


class FormulaSyntaxError(ValueError):
    """Excel no admite la fórmula. El mensaje se muestra tal cual."""


def check_syntax(text: str) -> None:
    """FormulaSyntaxError si Excel no la admite. Una función o un nombre desconocidos sí valen."""
    # El árbol no distingue el error #REF! del texto "#REF!": sin el #, el texto ya no se le parece.
    marked = _RX_TEXT.sub(lambda match: match.group().replace("#", "x"), text)
    try:
        tree = fz.parse(f"={marked}").to_dict()
    except (fz.ParserError, fz.TokenizerError) as exc:
        raise FormulaSyntaxError(_BAD) from exc
    _check(tree, 0)


def _check(node: dict, depth: int) -> None:
    """Revisa un nodo y lo que tiene dentro. depth cuenta las funciones que lo encierran."""
    kind = node["node_type"]
    if kind == "Function":
        depth += 1
        if depth > MAX_NESTED_FUNCTIONS:
            raise FormulaSyntaxError(
                f"La fórmula tiene más de {MAX_NESTED_FUNCTIONS} funciones una dentro de otra."
            )
        _check_function(node)
    elif kind == "Call" and node["callee"]["node_type"] not in ("Function", "Call"):
        # Un espacio antes del paréntesis, o dos paréntesis seguidos.
        raise FormulaSyntaxError(_BAD)
    elif kind == "Reference":
        _check_reference(node["reference"])
    elif kind == "Literal":
        _check_literal(node["value"])
    elif kind == "Array":
        _check_array(node["rows"])
    elif kind == "UnaryOp" and node["operator"] == "#":
        raise FormulaSyntaxError("Todavía no se puede escribir una referencia con #.")
    elif kind == "BinaryOp" and node["operator"] in _RANGE_OPERATORS:
        _check_range_operator(node)
    for child in _children(node):
        _check(child, depth)


def _children(node: dict) -> list[dict]:
    parts = [node.get(key) for key in ("callee", "operand", "left", "right")]
    return [part for part in parts if part] + node.get("args", [])


def _check_function(node: dict) -> None:
    name = shown_name(node["name"].upper())
    if "!" in name and "[" not in name:
        raise FormulaSyntaxError(_BAD)
    signature = SIGNATURES.get(name)
    if signature is None:
        return
    args = node["args"]
    if len(args) not in signature.counts:
        few = len(args) < min(signature.counts)
        many = len(args) > max(signature.counts)
        how = "Faltan" if few else "Sobran" if many else "Faltan o sobran"
        raise FormulaSyntaxError(f"{how} argumentos en la función {name}.")
    for place, argument in enumerate(args, 1):
        if place in signature.ranges and not _can_be_range(argument):
            raise FormulaSyntaxError(f"El argumento {place} de {name} debe ser un rango.")


def _check_range_operator(node: dict) -> None:
    if not (_can_be_range(node["left"]) and _can_be_range(node["right"])):
        raise FormulaSyntaxError(_BAD)


def _can_be_range(node: dict) -> bool:
    kind = node["node_type"]
    if kind == "Function":
        name = shown_name(node["name"].upper())
        return name in GIVE_RANGE or name not in SIGNATURES
    if kind == "BinaryOp":
        return node["operator"] in _RANGE_OPERATORS
    if kind == "UnaryOp":
        return node["operator"] == "@"
    return kind in ("Reference", "Call") or node.get("value") == "#REF!"


def _check_literal(value: object) -> None:
    if not isinstance(value, str):
        return
    if len(value) > MAX_TEXT_IN_FORMULA:
        raise FormulaSyntaxError(
            f"Un texto dentro de la fórmula pasa de {MAX_TEXT_IN_FORMULA} caracteres."
        )
    if value.startswith("#") and value.upper() not in _ERRORS_IN_FILE:
        raise FormulaSyntaxError(_BAD)


def _check_array(rows: list[list[dict]]) -> None:
    """Entre llaves solo van valores escritos, con su signo."""
    items = [item for row in rows for item in row]
    if not items:
        raise FormulaSyntaxError(_BAD)
    for item in items:
        if item["node_type"] == "UnaryOp" and item["operator"] in "+-":
            item = item["operand"]
        if item["node_type"] != "Literal":
            raise FormulaSyntaxError("Entre llaves solo pueden ir números, textos y errores.")
        _check_literal(item["value"])


def _check_reference(text: str) -> None:
    sheet = _RX_SHEET.match(text)
    if sheet is not None:
        if sheet.group() == "!":
            raise FormulaSyntaxError(_BAD)
        text = text[sheet.end() :]
    if _RX_OTHER_STYLE.fullmatch(text.split("[")[0]) and not _RX_CELL.fullmatch(text):
        raise FormulaSyntaxError(_BAD)
    if "[" in text:
        # De tabla: el analizador ya revisó los corchetes.
        return
    parts = [part[_end_of_sheet(part) :] for part in text.split(":")]
    whole = len(parts) > 1 and any(
        all(rx.fullmatch(part) for part in parts) for rx in (_RX_COLUMN, _RX_ROW)
    )
    if not whole and not all(_RX_CELL.fullmatch(p) or _RX_NAME.fullmatch(p) for p in parts):
        raise FormulaSyntaxError(_BAD)


def _end_of_sheet(part: str) -> int:
    sheet = _RX_SHEET.match(part)
    return sheet.end() if sheet else 0
