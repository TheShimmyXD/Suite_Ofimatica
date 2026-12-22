"""
Las reglas de Excel que el motor no cumple, medidas en tests/fixtures/excel_functions.json.

to_engine escribe la fórmula que ve el motor: donde Excel convierte un argumento, lo pasa por una
función propia de CALLBACKS. MAX("2,5",1) entra como MAX(SUITE_ARGUMENT("2,5"),1). La fórmula del
libro no cambia.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import ROUND_DOWN, Context, Decimal
from typing import NamedTuple

import formualizer as fz

from domain.formulas.spanish import (
    DIGITS,
    FALSE,
    TRUE,
    criterion_to_engine,
    number_to_text,
    text_to_logical,
    text_to_number,
)

# Lo que recibe y devuelve una función propia. Un rango o una matriz llega como lista de filas.
Item = float | str | bool | dict[str, str] | None
Argument = Item | list[list[Item]]

_EXCEL_DIGITS = Context(prec=DIGITS, rounding=ROUND_DOWN)
_VALUE_ERROR: Item = {"type": "Error", "kind": "Value"}


def _is_error(item: Argument) -> bool:
    return isinstance(item, dict)


def _to_number(item: Item) -> Item:
    if isinstance(item, bool):
        return float(item)
    if not isinstance(item, str):
        return item
    number = text_to_number(item)
    return _VALUE_ERROR if number is None else number


def _to_text(item: Item) -> Item:
    if item is None:
        return ""
    if isinstance(item, bool):
        return TRUE if item else FALSE
    return number_to_text(item) if isinstance(item, int | float) else item


def _to_logical(item: Item) -> Item:
    if not isinstance(item, str):
        return item
    logical = text_to_logical(item)
    return _VALUE_ERROR if logical is None else logical


def _to_criterion(item: Item) -> Item:
    return criterion_to_engine(item) if isinstance(item, str) else item


def _each(convert: Callable[[Item], Item]) -> Callable[[Argument], Argument]:
    """La misma conversión para un valor y para cada uno de una matriz."""

    def call(argument: Argument) -> Argument:
        if isinstance(argument, list):
            return [[convert(item) for item in row] for row in argument]
        return convert(argument)

    return call


def _argument(argument: Argument) -> Argument:
    """Un valor suelto de SUM, MAX o MIN. En una matriz el motor ya se salta los textos."""
    return argument if isinstance(argument, list) else _to_number(argument)


def _condition(argument: Argument) -> Argument:
    """Un valor de AND u OR: se saltan los textos, salvo VERDADERO y FALSO sueltos."""
    if isinstance(argument, list):
        return [[None if isinstance(item, str) else item for item in row] for row in argument]
    return text_to_logical(argument) if isinstance(argument, str) else argument


def _extreme(choose: Callable[[list[float]], float]) -> Callable[..., Argument]:
    """
    MINA o MAXA. marks dice de cada argumento si es referencia (r), matriz (a) o valor (v).

    En una referencia un texto cuenta como 0 y un lógico como 0 o 1; en una matriz se saltan.
    Una matriz de un solo elemento llega como un valor suelto: por eso tiene su marca.
    """

    def call(marks: str, *arguments: Argument) -> Argument:
        numbers: list[float] = []
        for mark, argument in zip(marks, arguments, strict=True):
            if isinstance(argument, list):
                items = [item for row in argument for item in row]
                mark = "a" if mark == "v" else mark
            else:
                items = [_to_number(argument) if mark == "v" else argument]
            for item in items:
                if _is_error(item):
                    return item
                if item is None or (mark == "a" and isinstance(item, str | bool)):
                    continue
                numbers.append(0.0 if isinstance(item, str) else float(item))
        return choose(numbers) if numbers else 0.0

    return call


def _first_error(value: Argument, table: Argument, result: Argument) -> Argument:
    """VLOOKUP mira los errores en este orden: lo buscado, la tabla y al final lo demás."""
    return next((item for item in (value, table) if _is_error(item)), result)


# Funciones que hay que registrar en cada libro del motor.
CALLBACKS: dict[str, Callable[..., Argument]] = {
    "SUITE_NUMBER": _each(_to_number),
    "SUITE_TEXT": _each(_to_text),
    "SUITE_LOGICAL": _each(_to_logical),
    "SUITE_CRITERION": _each(_to_criterion),
    "SUITE_ARGUMENT": _argument,
    "SUITE_CONDITION": _condition,
    "SUITE_MINA": _extreme(min),
    "SUITE_MAXA": _extreme(max),
    "SUITE_FIRST_ERROR": _first_error,
}

_NUMBER, _TEXT, _LOGICAL = "SUITE_NUMBER", "SUITE_TEXT", "SUITE_LOGICAL"
_CRITERION, _ARGUMENT, _CONDITION = "SUITE_CRITERION", "SUITE_ARGUMENT", "SUITE_CONDITION"


class _Rule(NamedTuple):
    """Por qué función pasa cada argumento; None, por ninguna. every: cada cuántos se repite."""

    converters: tuple[str | None, ...]
    every: int = 0

    def converter(self, position: int) -> str | None:
        if self.every:
            position %= self.every
        return self.converters[position] if position < len(self.converters) else None


_LOOKUP = _Rule((None, None, _NUMBER, _LOGICAL))
_RULES = {
    "IF": _Rule((_LOGICAL,)),
    "NOT": _Rule((_LOGICAL,)),
    "LEN": _Rule((_TEXT,)),
    "SEARCH": _Rule((_TEXT, _TEXT, _NUMBER)),
    "INT": _Rule((_NUMBER,)),
    "DATE": _Rule((_NUMBER,), every=1),
    "VLOOKUP": _LOOKUP,
    "HLOOKUP": _LOOKUP,
    "COUNTIF": _Rule((None, _CRITERION)),
    "SUMIF": _Rule((None, _CRITERION)),
    "COUNTIFS": _Rule((None, _CRITERION), every=2),
    "SUM": _Rule((_ARGUMENT,), every=1),
    "MAX": _Rule((_ARGUMENT,), every=1),
    "MIN": _Rule((_ARGUMENT,), every=1),
    "AND": _Rule((_CONDITION,), every=1),
    "OR": _Rule((_CONDITION,), every=1),
}
_EXTREMES = {"MINA": "SUITE_MINA", "MAXA": "SUITE_MAXA"}
_LOOKUPS = {"VLOOKUP", "HLOOKUP"}

_REFERENCE_OPERATORS = {":", ",", " ", "@", "#"}
_ARITHMETIC = {"+", "-", "*", "/", "^"}
_COMPARISONS = {"=", "<>", "<", ">", "<=", ">="}
_POSTFIX = {"%", "#"}
_RETURN_REFERENCE = {"INDEX", "OFFSET", "INDIRECT"}
# Devuelven la rama elegida sin convertirla: si es una referencia, sigue siéndolo.
_BRANCHES = {"IF", "CHOOSE"}
_RETURN_NUMBER = [
    "SUM",
    "MAX",
    "MIN",
    "MINA",
    "MAXA",
    "LEN",
    "SEARCH",
    "INT",
    "DATE",
    "COUNTIF",
    "COUNTIFS",
    "SUMIF",
    "COUNTA",
    "COUNT",
    "ROW",
    "ROUND",
]
_RETURN_LOGICAL = {"AND", "OR", "NOT", "ISNUMBER"}
# Con una matriz como argumento devuelven otra matriz.
_BY_ELEMENT = [
    "IF",
    "IFERROR",
    "LEN",
    "SEARCH",
    "INT",
    "ROW",
    "DATE",
    "ROUND",
    "NOT",
    "ISNUMBER",
    "TRIM",
]


def to_engine(text: str) -> str:
    """La fórmula para el motor, sin el signo igual. Si nada cambia, el mismo texto."""
    try:
        tree = fz.parse(f"={text}")
    except (fz.ParserError, fz.TokenizerError):
        return text
    writer = _Writer()
    written = writer.write(tree)
    return written if writer.changed else text


class _Writer:
    """Escribe el árbol de una fórmula y anota si cambió algo."""

    def __init__(self) -> None:
        self.changed = False

    def write(self, node: fz.ASTNode) -> str:
        kind = node.node_type()
        if kind == "Omitted":
            return ""
        if kind == "Reference":
            return _source(node)
        if kind == "Literal":
            return self._literal(node)
        if kind == "Function":
            return self._function(node)
        if kind in ("BinaryOp", "UnaryOp"):
            return self._operation(node)
        if kind == "Call":
            callee, *arguments = node.children()
            return f"{self.write(callee)}({','.join(map(self.write, arguments))})"
        return node.to_formula().removeprefix("=")

    def _literal(self, node: fz.ASTNode) -> str:
        """Excel lee 15 cifras de un número; las demás las vuelve cero."""
        source = _source(node)
        if not _is_number(node.get_literal_value()):
            return source
        number = _EXCEL_DIGITS.create_decimal(source)
        if number == Decimal(source):
            return source
        self.changed = True
        return str(number)

    def _operation(self, node: fz.ASTNode) -> str:
        operator, operands = node.get_operator(), node.children()
        if operator == "&":
            parts = [self._convert(operand, _TEXT) for operand in operands]
        elif operator in _ARITHMETIC | {"%"} and not (operator == "+" and len(operands) == 1):
            parts = [self._convert(operand, _NUMBER) for operand in operands]
        else:
            # Las comparaciones y el + de un solo lado no convierten nada.
            parts = [self.write(operand) for operand in operands]
        if len(parts) == 2:
            return f"({parts[0]}{operator}{parts[1]})"
        return f"({parts[0]}{operator})" if operator in _POSTFIX else f"({operator}{parts[0]})"

    def _function(self, node: fz.ASTNode) -> str:
        name, arguments = node.get_function_name().upper(), node.children()
        if name in _EXTREMES:
            return self._extreme(name, arguments)
        rule = _RULES.get(name, _Rule(()))
        written = [
            self._convert(argument, rule.converter(position))
            for position, argument in enumerate(arguments)
        ]
        call = f"{name}({','.join(written)})"
        if name in _LOOKUPS and len(arguments) > 1 and not _is_plain_reference(arguments[1]):
            self.changed = True
            return f"SUITE_FIRST_ERROR({written[0]},{written[1]},{call})"
        return call

    def _extreme(self, name: str, arguments: list[fz.ASTNode]) -> str:
        """El motor trata igual una matriz que un rango: si hay algún valor, se calcula aquí."""
        references = [_may_be_reference(argument) for argument in arguments]
        if all(references) and all(map(_is_plain_reference, arguments)):
            return f"{name}({','.join(map(self.write, arguments))})"
        self.changed = True
        marks = "".join(
            "r" if reference else "a" if argument.node_type() == "Array" else "v"
            for argument, reference in zip(arguments, references, strict=True)
        )
        written = [
            self._convert(argument, _ARGUMENT) if reference else self.write(argument) or "0"
            for argument, reference in zip(arguments, references, strict=True)
        ]
        return f'{_EXTREMES[name]}("{marks}",{",".join(written)})'

    def _convert(self, node: fz.ASTNode, converter: str | None) -> str:
        if converter is None or node.node_type() == "Omitted":
            return self.write(node)
        if converter in (_ARGUMENT, _CONDITION) and _may_be_reference(node):
            # Lo que hay en una celda no se convierte; lo escrito en la otra rama de un IF, sí.
            return self._branches(node, converter) if _is_branch(node) else self.write(node)
        if not _needs(node, converter):
            return self.write(node)
        self.changed = True
        return f"{converter}({self.write(node)})"

    def _branches(self, node: fz.ASTNode, converter: str) -> str:
        name, (first, *branches) = node.get_function_name().upper(), node.children()
        written = [self._convert(first, _RULES[name].converter(0) if name in _RULES else None)]
        written += [self._convert(branch, converter) for branch in branches]
        return f"{name}({','.join(written)})"


def _source(node: fz.ASTNode) -> str:
    return node.get_source_token().value


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _function_name(node: fz.ASTNode) -> str:
    return node.get_function_name().upper() if node.node_type() == "Function" else ""


def _operator(node: fz.ASTNode) -> str:
    return node.get_operator() if node.node_type() in ("BinaryOp", "UnaryOp") else ""


def _is_plain_reference(node: fz.ASTNode) -> bool:
    return node.node_type() == "Reference" or _operator(node) in _REFERENCE_OPERATORS


def _is_branch(node: fz.ASTNode) -> bool:
    return _function_name(node) in _BRANCHES and bool(node.children())


def _may_be_reference(node: fz.ASTNode) -> bool:
    """True si Excel puede recibir ahí una referencia y no un valor."""
    if _is_plain_reference(node) or _function_name(node) in _RETURN_REFERENCE:
        return True
    if not _is_branch(node):
        return False
    first, *branches = node.children()
    # Con una condición por celda, el IF arma una matriz.
    return not _is_array(first) and any(map(_may_be_reference, branches))


def _is_array(node: fz.ASTNode) -> bool:
    kind = node.node_type()
    if kind == "Reference":
        return any(mark in _source(node) for mark in ":[")
    if kind == "Function" and _function_name(node) not in _BY_ELEMENT:
        return False
    return kind == "Array" or _operator(node) == ":" or any(map(_is_array, node.children()))


def _needs(node: fz.ASTNode, converter: str) -> bool:
    """False si ya se sabe que la conversión dejaría lo mismo."""
    operator, name = _operator(node), _function_name(node)
    if node.node_type() == "Literal":
        value = node.get_literal_value()
        if isinstance(value, str):
            return _source(node).startswith('"') and CALLBACKS[converter](value) != value
        # TRUE como número de columna: el motor no lo cuenta como 1.
        return converter == _TEXT or (converter == _NUMBER and isinstance(value, bool))
    if converter == _TEXT:
        return operator != "&"
    if operator == "+" and len(node.children()) == 1:
        return True
    returns_number = operator in _ARITHMETIC | {"%"} or name in _RETURN_NUMBER
    return not (returns_number or operator in _COMPARISONS or name in _RETURN_LOGICAL)
