"""
Las reglas de Excel que el motor no cumple, medidas en tests/fixtures/excel_functions.json.

to_engine escribe la fórmula que ve el motor: donde Excel convierte un argumento, lo pasa por una
función propia de CALLBACKS. MAX("2,5",1) entra como MAX(SUITE_ARGUMENT("2,5"),1). La fórmula del
libro no cambia.

En una fórmula normal, un rango donde va un valor es la celda de su fila o de su columna: entra con
@ delante, LEN(@INDEX(A1:A9,0,0)). En una matricial, y dentro de SUMPRODUCT y otras pocas, es el rango entero.
"""

from __future__ import annotations

import re
from decimal import ROUND_DOWN, Context, Decimal
from typing import NamedTuple

import formualizer as fz

from domain.formulas.spanish import DIGITS
from services.formulas.callbacks import CALLBACKS

_EXCEL_DIGITS = Context(prec=DIGITS, rounding=ROUND_DOWN)

_NUMBER, _TEXT, _LOGICAL = "SUITE_NUMBER", "SUITE_TEXT", "SUITE_LOGICAL"
_CRITERION, _ARGUMENT, _CONDITION = "SUITE_CRITERION", "SUITE_ARGUMENT", "SUITE_CONDITION"
_COUNTED, _INDEX, _ADDRESS = "SUITE_COUNTED", "SUITE_INDEX", "SUITE_ADDRESS"
# Los que reciben un valor; los demás también admiten un rango.
_VALUE_CONVERTERS = {_NUMBER, _TEXT, _LOGICAL, _CRITERION, _INDEX, _ADDRESS}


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
    "ROUND": _Rule((_NUMBER, _NUMBER)),
    "YEAR": _Rule((_NUMBER,)),
    "CONCATENATE": _Rule((_TEXT,), every=1),
    "COUNT": _Rule((_COUNTED,), every=1),
    "INDEX": _Rule((None, _INDEX, _INDEX, _INDEX)),
}
# Las que se calculan aquí enteras, y qué recibe un argumento omitido: el primero y los demás.
_OWN = {
    "TRIM": ("SUITE_TRIM", '""', '""'),
    "CLEAN": ("SUITE_CLEAN", '""', '""'),
    "SUBSTITUTE": ("SUITE_SUBSTITUTE", '""', '""'),
    "TEXT": ("SUITE_FORMAT", "0", '""'),
    "DATEDIF": ("SUITE_DATEDIF", "0", "0"),
    "WORKDAY": ("SUITE_WORKDAY", "0", "0"),
}
_EXTREMES = {"MINA": "SUITE_MINA", "MAXA": "SUITE_MAXA"}
# Las búsquedas, y si lo buscado está en la primera columna de la tabla.
_LOOKUPS = {"VLOOKUP": "TRUE", "HLOOKUP": "FALSE"}

# Sin conversión propia, qué argumentos son un valor. Medido con COUNTA(ABS(rango)) y parecidas.
_VALUE_ARGUMENTS = {
    "VLOOKUP": (0,),
    "HLOOKUP": (0,),
    "LOOKUP": (0,),
    "MATCH": (0,),
    "ISNUMBER": (0,),
    "CHOOSE": (0,),
    "IFERROR": (0, 1),
}
_SCALARS = set(
    [
        "ABS",
        "SIGN",
        "SQRT",
        "EXP",
        "LN",
        "LOG10",
        "ROUNDUP",
        "ROUNDDOWN",
        "TRUNC",
        "MOD",
        "POWER",
        "EVEN",
        "ODD",
        "FACT",
        "SIN",
        "COS",
        "TAN",
        "RADIANS",
        "MONTH",
        "DAY",
        "HOUR",
        "MINUTE",
        "SECOND",
        "WEEKDAY",
        "CHAR",
        "REPT",
        "LEFT",
        "RIGHT",
        "MID",
        "UPPER",
        "LOWER",
        "PROPER",
        "VALUE",
        "CODE",
        "EXACT",
        "FIND",
        "REPLACE",
        "ISTEXT",
        "ISBLANK",
        "ISERROR",
        "ISERR",
        "ISNA",
        "ISLOGICAL",
        "ISNONTEXT",
        "T",
        "_XLFN.IFNA",
        "CEILING",
        "FLOOR",
        "TIME",
    ]
)
# Dentro de estas, un rango sigue siendo un valor: SUM(A1:A9*2) suma una sola celda.
_AGGREGATES = {"COUNTA", "AVERAGE", "AVERAGEA", "MEDIAN", "PRODUCT", "SUMSQ", "STDEV", "VAR"}
_AGGREGATES |= {"GEOMEAN", "LARGE", "SMALL", "TRANSPOSE", "MATCH", "INDIRECT"}
# Desde qué argumento hasta cuál reciben una matriz entera.
_WHOLE_ARGUMENTS = {
    "SUMPRODUCT": range(255),
    "MMULT": range(2),
    "MODE": range(255),
    "INDEX": range(1),
    "LOOKUP": range(1, 3),
}

_REFERENCE_OPERATORS = {":", ",", " ", "@", "#"}
_AREA_OPERATORS = {":", ",", " "}
_ARITHMETIC = {"+", "-", "*", "/", "^"}
_COMPARISONS = {"=", "<>", "<", ">", "<=", ">="}
_POSTFIX = {"%", "#"}
_RX_AREA = re.compile(r"\$?([A-Z]+)\$?(\d+):\$?([A-Z]+)\$?(\d+)$", re.IGNORECASE)
_RX_CELL = re.compile(r"(?:^|!)\$?[A-Z]{1,3}\$?\d+$", re.IGNORECASE)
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
    "YEAR",
    "MATCH",
    "DATEDIF",
    "WORKDAY",
]
_RETURN_TEXT = {"TRIM", "CLEAN", "SUBSTITUTE", "TEXT", "CONCATENATE"}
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
    "CLEAN",
    "SUBSTITUTE",
    "TEXT",
    "CONCATENATE",
    "YEAR",
    "DATEDIF",
]
# Una columna que no existe: con ella INDEX da #REF!.
_NO_COLUMN = 16385


def to_engine(text: str, *, is_array: bool = False, is_filtered: bool = False) -> str:
    """
    La fórmula para el motor, sin el signo igual. Si nada cambia, el mismo texto. is_filtered es
    que lee una hoja con un filtro que tiene alguna condición.
    """
    try:
        tree = fz.parse(f"={text}")
    except (fz.ParserError, fz.TokenizerError):
        return text
    writer = _Writer(takes_one=not is_array, is_filtered=is_filtered)
    written = writer.write_all(tree)
    return written if writer.changed else text


class _Writer:
    """Escribe el árbol de una fórmula y anota si cambió algo."""

    def __init__(self, *, takes_one: bool, is_filtered: bool = False) -> None:
        self.changed = False
        self._is_filtered = is_filtered
        self._is_normal = takes_one
        # Si aquí un rango donde va un valor es una sola de sus celdas.
        self._takes_one = takes_one

    def write_all(self, node: fz.ASTNode) -> str:
        """La fórmula entera: si da un rango, muestra una celda, y una vacía como 0."""
        if self._takes_one and _gives_range(node):
            self.changed = True
            return f"@{self.write(node)}"
        return self.write(node)

    def write_value(self, node: fz.ASTNode) -> str:
        """Lo mismo que write, donde va un solo valor."""
        if not self._takes_one or not _gives_range(node):
            return self.write(node)
        self.changed = True
        if node.node_type() == "Reference":
            # Sin el INDEX, una celda vacía daría 0 y no un vacío.
            return f"@INDEX({_source(node)},0,0)"
        return f"@{self.write(node)}"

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

    def _may_be_reference(self, node: fz.ASTNode) -> bool:
        return _may_be_reference(node, is_normal=self._is_normal)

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
            write = self.write if operator in _REFERENCE_OPERATORS else self.write_value
            parts = [write(operand) for operand in operands]
        if len(parts) == 2:
            return f"({parts[0]}{operator}{parts[1]})"
        return f"({parts[0]}{operator})" if operator in _POSTFIX else f"({operator}{parts[0]})"

    def _function(self, node: fz.ASTNode) -> str:
        """Escribe la función y vuelve a dejar como estaba lo que vale para sus argumentos."""
        name, before = node.get_function_name().upper(), self._takes_one
        if not _is_measured(name):
            self._takes_one = False
        written = self._call(name, node.children())
        self._takes_one = before
        return written

    def _argument(self, name: str, position: int, node: fz.ASTNode) -> str:
        """Un argumento con la conversión que le toca."""
        before = self._takes_one
        if position in _WHOLE_ARGUMENTS.get(name, ()):
            self._takes_one = False
        elif name in _BRANCHES and position == 0:
            # La condición de un IF es un valor hasta dentro de SUMPRODUCT.
            self._takes_one = self._is_normal
        converter = _RULES.get(name, _Rule(())).converter(position)
        if name in _SCALARS or position in _VALUE_ARGUMENTS.get(name, ()):
            written = self.write_value(node)
        else:
            written = self._convert(node, converter)
        self._takes_one = before
        return written

    def _call(self, name: str, arguments: list[fz.ASTNode]) -> str:
        if name in _EXTREMES:
            return self._extreme(name, arguments)
        if name in _OWN:
            self.changed = True
            callback, first, others = _OWN[name]
            # WORKDAY no admite un rango donde va un valor: da #VALUE!.
            write = self.write if name == "WORKDAY" else self.write_value
            written = [write(a) or (others if i else first) for i, a in enumerate(arguments)]
            return f"{callback}({','.join(written)})"
        if name == "MATCH" and len(arguments) in (2, 3) and not _is_exact(arguments[2:]):
            return self._approximate_match(arguments)
        if name == "INDIRECT" and len(arguments) in (1, 2):
            return self._indirect(arguments)
        written = [
            self._argument(name, position, argument) for position, argument in enumerate(arguments)
        ]
        if name in _LOOKUPS and len(arguments) in (3, 4) and not _is_exact(arguments[3:]):
            return self._approximate_lookup(name, arguments, written)
        if name == "SUBTOTAL" and self._is_filtered and written:
            # Con un filtro, de 1 a 11 da lo mismo que de 101 a 111.
            self.changed = True
            written[0] = f"({written[0]}+100*(({written[0]}+0)<12))"
        call = f"{name}({','.join(written)})"
        if name in _LOOKUPS and len(arguments) > 1 and not _is_plain_reference(arguments[1]):
            self.changed = True
            return f"SUITE_FIRST_ERROR({written[0]},{written[1]},{call})"
        if name == "INDEX" and len(arguments) == 2 and _is_table(arguments[0]):
            self.changed = True
            return f"INDEX({written[0]},{written[1]},{_NO_COLUMN})"
        return call

    def _approximate_match(self, arguments: list[fz.ASTNode]) -> str:
        """El motor busca bien el valor exacto; lo aproximado, con textos de por medio, no."""
        self.changed = True
        value, table = self.write_value(arguments[0]), self.write(arguments[1])
        table += ",TRUE" if self._may_be_reference(arguments[1]) else ",FALSE"
        if len(arguments) == 2:
            return f"SUITE_MATCH({value},{table},1)"
        kind = f"SUITE_MATCH_TYPE({self.write_value(arguments[2])})"
        exact = f"MATCH({value},{self.write(arguments[1])},0)"
        found = f"IF({kind}=0,{exact},SUITE_MATCH({value},{table},{kind}))"
        return f"SUITE_FIRST_ERROR({value},0,{found})"

    def _approximate_lookup(
        self, name: str, arguments: list[fz.ASTNode], written: list[str]
    ) -> str:
        """VLOOKUP y HLOOKUP sin el último argumento, o con uno que no se sabe si es FALSO."""
        self.changed = True
        value, table, index, *kind = written
        is_reference = "TRUE" if self._may_be_reference(arguments[1]) else "FALSE"
        found = f"SUITE_LOOKUP({value or 0},{table},{index or 0},{_LOOKUPS[name]},{is_reference})"
        if not kind or _is_true(arguments[3]):
            return found
        exact = f"{name}({value},{table},{index},FALSE)"
        return f"SUITE_FIRST_ERROR({value or 0},{table},IF({kind[0]},{found},{exact}))"

    def _indirect(self, arguments: list[fz.ASTNode]) -> str:
        """La dirección se escribe distinto según el segundo argumento, que puede ser una celda."""
        address, *style = arguments
        if not style or _is_true(style[0]):
            written = [self._convert(address, _ADDRESS), *map(self.write, style)]
            return f"INDIRECT({','.join(written)})"
        self.changed = True
        a1_style = self._convert(style[0], _LOGICAL) or "FALSE"
        written = f"{_ADDRESS}({self.write(address)},{a1_style})"
        # Con el IF, una celda vacía vale FALSO: el motor daría #VALUE!.
        return f"INDIRECT({written},IF({a1_style},TRUE,FALSE))"

    def _extreme(self, name: str, arguments: list[fz.ASTNode]) -> str:
        """El motor trata igual una matriz que un rango: si hay algún valor, se calcula aquí."""
        references = [self._may_be_reference(argument) for argument in arguments]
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
        if converter in (_ARGUMENT, _CONDITION, _COUNTED) and self._may_be_reference(node):
            # Lo que hay en una celda no se convierte; lo escrito en la otra rama de un IF, sí.
            return self._branches(node, converter) if _is_branch(node) else self.write(node)
        write = self.write_value if converter in _VALUE_CONVERTERS else self.write
        if not _needs(node, converter):
            return write(node)
        self.changed = True
        return f"{converter}({write(node)})"

    def _branches(self, node: fz.ASTNode, converter: str) -> str:
        name, (first, *branches) = node.get_function_name().upper(), node.children()
        written = [self._argument(name, 0, first)]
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


def _is_measured(name: str) -> bool:
    """Si se sabe qué hace con un rango donde va un valor."""
    known = (_RULES, _OWN, _EXTREMES, _VALUE_ARGUMENTS, _SCALARS, _AGGREGATES, _WHOLE_ARGUMENTS)
    return any(name in names for names in known)


def _gives_range(node: fz.ASTNode) -> bool:
    """True si puede dar más de una celda; un nombre también."""
    if node.node_type() == "Reference":
        source = _source(node)
        area = _RX_AREA.search(source)
        return not (
            _RX_CELL.search(source)
            or area is not None
            and (area[1], area[2]) == (area[3], area[4])
            or "#REF!" in source
            or "[#This Row]" in source
        )
    if _is_branch(node):
        return any(map(_gives_range, node.children()[1:]))
    if _function_name(node) == "INDEX" and node.children()[1:]:
        return not all(map(_is_position, node.children()[1:]))
    return _operator(node) in _AREA_OPERATORS or _function_name(node) in _RETURN_REFERENCE


def _is_position(node: fz.ASTNode) -> bool:
    """True si nunca es 0, que en INDEX pide la fila o la columna entera."""
    return _is_true(node) or _function_name(node) in ("MATCH", "ROW", "COLUMN")


def _is_exact(last: list[fz.ASTNode]) -> bool:
    """MATCH(...,0), VLOOKUP(...,FALSE) o MATCH(...,): last es el último argumento, si lo hay."""
    if not last:
        return False
    kind = last[0]
    return (
        kind.node_type() == "Omitted"
        or kind.node_type() == "Literal"
        and _source(kind).upper() in ("0", "FALSE")
    )


def _is_true(node: fz.ASTNode) -> bool:
    """TRUE o un número distinto de cero, escritos en la fórmula."""
    return (
        node.node_type() == "Literal"
        and node.get_literal_value() not in (0, False, "")
        and not isinstance(node.get_literal_value(), str)
    )


def _is_table(node: fz.ASTNode) -> bool:
    """True para una referencia de varias filas y varias columnas."""
    match = _RX_AREA.search(_source(node)) if node.node_type() == "Reference" else None
    return match is not None and match[1].upper() != match[3].upper() and match[2] != match[4]


def _is_branch(node: fz.ASTNode) -> bool:
    return _function_name(node) in _BRANCHES and bool(node.children())


def _may_be_reference(node: fz.ASTNode, *, is_normal: bool) -> bool:
    """True si Excel puede recibir ahí una referencia y no un valor."""
    if _is_plain_reference(node) or _function_name(node) in _RETURN_REFERENCE:
        return True
    if not _is_branch(node):
        return False
    first, *branches = node.children()
    # Con una condición por celda, el IF arma una matriz; en una fórmula normal hay una sola.
    return (is_normal or not _is_array(first)) and any(
        _may_be_reference(branch, is_normal=is_normal) for branch in branches
    )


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
        return converter in (_TEXT, _ADDRESS) or (
            converter in (_NUMBER, _INDEX) and isinstance(value, bool)
        )
    if converter == _TEXT:
        return operator != "&" and name not in _RETURN_TEXT
    if operator == "+" and len(node.children()) == 1:
        return True
    if converter == _COUNTED or (converter == _INDEX and operator in _ARITHMETIC):
        # Una cuenta puede dar un error, que COUNT se salta, o una posición negativa.
        return True
    returns_number = operator in _ARITHMETIC | {"%"} or name in _RETURN_NUMBER
    return not (returns_number or operator in _COMPARISONS or name in _RETURN_LOGICAL)
