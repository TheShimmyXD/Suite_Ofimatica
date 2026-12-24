"""El libro validated.xlsx: validación de datos de todos los tipos, con su aviso y su mensaje.

En Valores cada columna lleva una regla y cada fila un valor; excel_validation.json guarda cuáles
da por buenos Excel. Las otras hojas son para teclear: Teclas, y Listas con las desplegables.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from domain.sheets.references import column_letters
from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.xlsx_package import X14, Book

XM = "http://schemas.microsoft.com/office/excel/2006/main"
SHEETS = ["Valores", "Teclas", "Listas", "Datos"]
# Un valor de cada clase, uno por fila. Con '=', una fórmula; None, una celda vacía.
VALUES = (
    5, 10, 1, 0, -3, 7.5, "5", "7,5", "abc", "ABC", "abc ", " abc", "ábc", "", '=""', "=TRUE",
    "=FALSE", "=NA()", "=1/0", None, 45000, 45000.5, 0.5, "=2+3", '="abc"', 5.0000000000000009,
    "VERDADERO", "a,b", "b", 1e10,
)  # fmt: skip
# Lo que usan las reglas, en la hoja Datos. La columna D es una lista con huecos, y la F, larga.
OPERANDS = {
    "A1": 5, "A2": "abc", "A3": None, "A4": "=NA()", "A5": "=TRUE", "A6": "5", "A7": 10,
    "A8": "Limpia", "A9": "NoHay", "A10": "Datos!C1:C3", "A11": "=\"\"",
    "C1": "abc", "C2": 5, "C3": 7.5, "C4": "=TRUE", "C5": "ábc", "C6": "=2+3", "C7": "=NA()",
    "D1": "abc", "D2": None, "D3": 5,
    "E1": "abc", "F1": 5, "G1": 10,
    "I1": "Limpia", "I2": "Zona", "J1": 45000, "J2": 0.5, "J3": 1234.5,
    **{f"L{row}": f"opción {row}" for row in range(1, 31)},
}  # fmt: skip
NAMES = {
    "ConHuecos": "Datos!$D$1:$D$3", "Fila": "Datos!$E$1:$G$1", "Hueco": "Datos!$A$3",
    "Larga": "Datos!$L$1:$L$30",
    "Limpia": "Datos!$C$1:$C$3", "Vacia": "Datos!$N$1:$N$3", "Zona": "Datos!$C$1:$E$2",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Check:
    """Una regla. En las fórmulas, @ es la propia celda."""

    kind: str
    operator: str = ""
    first: str = ""
    second: str = ""
    blank: bool = True
    more: str = ""


_WHOLE = (
    ("between", "1", "7"), ("between", "7", "1"), ("notBetween", "1", "7"), ("equal", "5"),
    ("notEqual", "5"), ("greaterThan", "5"), ("lessThan", "5"), ("greaterThanOrEqual", "5"),
    ("lessThanOrEqual", "5"), ("greaterThan", "Datos!$A$1"), ("greaterThan", "Datos!$A$3"),
    ("greaterThan", "Datos!$A$2"), ("greaterThan", "Datos!$A$4"), ("equal", "Datos!$A$6"),
    ("between", "Datos!$A$1", "Datos!$A$7"), ("between", "1", "Datos!$A$3"),
)  # fmt: skip
CHECKS = (
    *(Check("whole", *item) for item in _WHOLE),
    Check("whole", "between", "1", "7", blank=False),
    Check("whole", "greaterThan", "Datos!$A$3", blank=False),
    Check("whole", "between", "1", "Datos!$A$3", blank=False),
    Check("whole", "greaterThan", "Datos!$A$2", blank=False),
    Check("decimal", "between", "0", "7.5"), Check("decimal", "equal", "0.5"),
    Check("decimal", "greaterThan", "SUM(Datos!$A$1,1)"),
    Check("decimal", "equal", "Datos!$A$5"), Check("decimal", "notEqual", "5", blank=False),
    Check("date", "greaterThan", "44999"), Check("date", "between", "1", "45000"),
    Check("date", "lessThan", "45000", blank=False),
    Check("time", "between", "0", "0.6"), Check("time", "greaterThan", "0.25"),
    Check("time", "lessThan", "0.6", blank=False),
    Check("textLength", "equal", "3"), Check("textLength", "between", "1", "4"),
    Check("textLength", "lessThanOrEqual", "3", blank=False),
    Check("textLength", "greaterThan", "Datos!$A$3"), Check("textLength", "equal", "0", blank=False),
    Check("custom", first="ISNUMBER(@)"), Check("custom", first="@>3"),
    Check("custom", first='"x"'), Check("custom", first="NA()"), Check("custom", first="2"),
    Check("custom", first="0"), Check("custom", first="Datos!$A$3"),
    Check("custom", first="Datos!$A$3", blank=False), Check("custom", first="LEN(@)=3", blank=False),
    Check("custom", first="Datos!$A$1>3"), Check("custom", first="Datos!$A$1>30"),
    Check("custom", first='SEARCH("b",@)'), Check("custom", first='ISNUMBER(SEARCH("b",@))'),
    Check("custom", first="COUNTIF(Datos!$C$1:$C$3,@)=1"), Check("none"),
    Check("list", first='"abc,5,7.5"'), Check("list", first='"abc, 5 ,ABC"'),
    Check("list", first='"TRUE,b"'), Check("list", first='"VERDADERO,b"'),
    Check("list", first='"abc,,b"'), Check("list", first='"abc,5"', blank=False),
    Check("list", first='"abc"'), Check("list", first='"a;b,7,5"'),
    Check("list", first="Datos!$C$1:$C$7"), Check("list", first="Datos!$C$1:$C$3", blank=False),
    Check("list", first="Datos!$D$1:$D$3"), Check("list", first="Datos!$D$1:$D$3", blank=False),
    Check("list", first="Datos!$E$1:$G$1"), Check("list", first="Datos!$C$1"),
    Check("list", first="Datos!$C$1:$E$2"), Check("list", first="Datos!$C:$C"),
    Check("list", first="Limpia"), Check("list", first="ConHuecos"),
    Check("list", first="ConHuecos", blank=False), Check("list", first="Fila"),
    Check("list", first="Vacia"), Check("list", first="Vacia", blank=False),
    Check("list", first="Zona"), Check("list", first="INDIRECT(Datos!$A$8)"),
    Check("list", first="INDIRECT(Datos!$A$9)"), Check("list", first="INDIRECT(Datos!$A$10)"),
    Check("list", first="INDIRECT(Datos!$A$3)"),
    Check("list", first="INDIRECT(Datos!$A$9)", blank=False),
    Check("list", first='INDIRECT("ConHuecos")'),
    Check("list", first="OFFSET(Datos!$C$1,0,0,2,1)"),
    Check("list", first="IF(Datos!$A$1>3,Limpia,Fila)"), Check("list", first="Datos!$J$1:$J$3"),
    Check("list", first="Datos!$A$3"), Check("list", first="Datos!$A$11"),
    Check("list", first="Datos!$A$4"), Check("list", first="Datos!$C$1:$C$3", more="x14"),
    # Con una celda vacía citada dentro de una fórmula.
    Check("custom", first="Datos!$A$3>3"), Check("custom", first="@>Datos!$A$3+100"),
    Check("custom", first="COUNTIF(Datos!$D$1:$D$3,@)=1"),
    Check("custom", first="SUM(Datos!$D$1:$D$3)>100"), Check("custom", first="SUM(Datos!$A$3)>100"),
    Check("custom", first="AND(Datos!$A$1>30,Datos!$A$3>3)"),
    Check("custom", first="AND(Datos!$A$1>30,Datos!$A$3>3)", blank=False),
    Check("custom", first="COUNTIF(ConHuecos,@)=1"), Check("custom", first="Datos!$D$1:$D$3=@"),
    Check("whole", "greaterThan", "Datos!$A$3+10"), Check("whole", "greaterThan", "Datos!$A$11"),
    Check("whole", "lessThan", "SUM(Datos!$D$1:$D$3)"),
    Check("list", first="OFFSET(Datos!$A$3,0,2,3,1)"),
    Check("list", first="IF(Datos!$A$3=1,Limpia,Fila)"),
    Check("list", first='INDIRECT(Datos!$A$3&"Limpia")'), Check("list", first="INDIRECT(Datos!$A$8,1)"),
    Check("list", first='INDIRECT("Datos!C"&Datos!$A$3,1)'),
    Check("list", first="IF(Datos!$A$1>3,ConHuecos,Fila)"), Check("list", first="Datos!$N$1:$N$3"),
    Check("textLength", "equal", "5"), Check("textLength", "equal", "1"),
    Check("list", first="OFFSET(ConHuecos,0,0)"), Check("list", first='"FALSO,Verdadero,0,5"'),
    # Cada una daría falso; si pasa todo, es por la celda vacía que cita.
    Check("custom", first="COUNTIF(Datos!$C$1:$C$3,Datos!$A$3)=1"),
    Check("custom", first="NOT(ISBLANK(Datos!$A$3))"), Check("custom", first="LEN(Datos!$A$3)>0"),
    Check("custom", first="AND(Datos!$A$1>3,Datos!$A$3)"), Check("custom", first="MAX(Datos!$A$3,1)>5"),
    Check("custom", first="MATCH(Datos!$A$3,Datos!$C$1:$C$3,0)=9"),
    Check("custom", first="SUMIF(Datos!$C$1:$C$3,Datos!$A$3)>100"),
    Check("custom", first="INDEX(Datos!$A$3,1)>5"), Check("custom", first="ROW(Datos!$A$3)>100"),
    Check("custom", first="COUNTA(Datos!$A$3)>0"), Check("custom", first="Hueco>3"),
    Check("custom", first="SUM(Hueco)>3"), Check("custom", first="IF(FALSE,Datos!$A$3,0)"),
    Check("custom", first="IF(Datos!$A$1>3,0,Datos!$A$3>3)"),
    Check("custom", first="CONCATENATE(Datos!$A$3)=\"z\""), Check("custom", first="ISERROR(Datos!$A$3)"),
    Check("custom", first="Datos!$A$3:$A$3>3"), Check("custom", first="ISNUMBER(Datos!$A$3)"),
    Check("custom", first="OR(Datos!$A$3>3,Datos!$A$1>30)"), Check("custom", first="ROUND(Datos!$A$3,0)>3"),
)  # fmt: skip


def rule_xml(check: Check, ref: str) -> str:
    """Una validación normal. more son sus otros atributos."""
    kind = "" if check.kind == "none" else f' type="{check.kind}"'
    operator = f' operator="{check.operator}"' if check.operator else ""
    own = ref.split(":")[0].split(" ")[0]
    formulas = "".join(
        f"<formula{number}>{escape(text.replace('@', own), quote=False)}</formula{number}>"
        for number, text in enumerate((check.first, check.second), 1)
        if text
    )
    blank = ' allowBlank="1"' if check.blank else ""
    more = f" {check.more}" if check.more else ""
    warns = "" if "showErrorMessage" in more else ' showErrorMessage="1"'
    return (
        f'<dataValidation{kind}{operator}{blank}{more} showInputMessage="1"{warns}'
        f' sqref="{ref}">{formulas}</dataValidation>'
    )


def extended_xml(checks: list[tuple[Check, str]]) -> str:
    """Las de la extensión x14, la que escribe Excel cuando la regla mira otra hoja."""
    items = "".join(
        f'<x14:dataValidation type="{check.kind}" allowBlank="1" showErrorMessage="1">'
        f"<x14:formula1><xm:f>{check.first}</xm:f></x14:formula1>"
        f"<xm:sqref>{ref}</xm:sqref></x14:dataValidation>"
        for check, ref in checks
    )
    return (
        '<extLst><ext uri="{CCE6A557-97BC-4b89-ADB6-D9C93CAAB3DF}">'
        f'<x14:dataValidations xmlns:x14="{X14}" xmlns:xm="{XM}" count="{len(checks)}">{items}'
        "</x14:dataValidations></ext></extLst>"
    )


def _content(ref: str, value: object) -> str:
    if isinstance(value, str) and value.startswith("="):
        return cell(ref, formula=escape(value[1:], quote=False))
    if isinstance(value, str):
        return cell(ref, value).replace("<t>", '<t xml:space="preserve">')
    return cell(ref, value)


def values_sheet() -> str:
    letters = [column_letters(number) for number in range(1, len(CHECKS) + 1)]
    rows = {
        row: [_content(f"{letter}{row}", value) for letter in letters]
        for row, value in enumerate(VALUES, 1)
    }
    refs = [f"{letter}1:{letter}{len(VALUES)}" for letter in letters]
    normal = [
        rule_xml(check, ref) for check, ref in zip(CHECKS, refs, strict=True) if check.more != "x14"
    ]
    extended = [(c, ref) for c, ref in zip(CHECKS, refs, strict=True) if c.more == "x14"]
    return (
        rows_xml(rows, {})
        + f'<dataValidations count="{len(normal)}">{"".join(normal)}</dataValidations>'
        + extended_xml(extended)
    )


_TITLES = 'errorTitle="Ojo" error="Va de 1 a 7."'
_PROMPT = 'promptTitle="Cantidad" prompt="Un entero&#10;de 1 a 7."'
# Celda de la hoja Teclas y su regla: qué avisa Excel al escribir algo que no cumple.
TYPED = {
    "B2": Check("whole", "between", "1", "7"),
    "B3": Check("whole", "between", "1", "7", more=_TITLES),
    "B4": Check("whole", "between", "1", "7", more=f'errorStyle="warning" {_TITLES}'),
    "B5": Check("whole", "between", "1", "7", more=f'errorStyle="information" {_TITLES}'),
    "B6": Check("whole", "between", "1", "7", more='errorStyle="warning"'),
    "B7": Check("whole", "between", "1", "7", more='errorStyle="information"'),
    "B8": Check("whole", "between", "1", "7", more='showErrorMessage="0"'),
    "B9": Check("whole", "between", "1", "7", more=_PROMPT),
    "B10": Check("whole", "between", "1", "7", blank=False),
    "B11": Check("list", first='"uno,dos,tres"'),
    "B12:B14": Check("custom", first="@>A12"),
    "B15": Check("none", more='prompt="Solo un mensaje, bastante largo para que ocupe varias líneas en la caja."'),
    "D2:E3": Check("whole", "between", "1", "7"),
    "B16": Check("date", "greaterThan", "44999"),
    "B17": Check("whole", "between", "1", "7", more='error="Solo el texto."'),
    "B18": Check("whole", "between", "1", "7", more='errorTitle="Solo el título"'),
    # Pasa todo por la celda vacía que citan.
    "B19": Check("custom", first="Datos!$A$3>3"), "B20": Check("list", first="ConHuecos"),
    "B21": Check("list", first='"abc, 5 ,ABC"'), "B22": Check("custom", first="COUNTIF($A$2:$A$9,@)=1"),
}  # fmt: skip


def typed_sheet() -> str:
    rows = {row: [cell(f"A{row}", 10 * row)] for row in range(2, 19)}
    rows[2].append(cell("B2", 3))
    rows[2].append(cell("D2", 1))
    # Ya no cumplía su regla antes de tocarla.
    rows[3].append(cell("B3", 9))
    rows[9].append(cell("B9", 4))
    items = "".join(rule_xml(check, ref) for ref, check in TYPED.items())
    return (
        rows_xml(rows, {})
        + '<mergeCells count="1"><mergeCell ref="D2:E3"/></mergeCells>'
        + f'<dataValidations count="{len(TYPED)}">{items}</dataValidations>'
    )


# Celda de la hoja Listas y su desplegable.
LISTED = {
    "B2": Check("list", first='"uno,dos,tres"'),
    "B3": Check("list", first="Limpia"),
    "B4": Check("list", first="ConHuecos"),
    "B5": Check("list", first="Fila"),
    "B6": Check("list", first="Larga"),
    "B7": Check("list", first="INDIRECT(A7)"),
    "B8": Check("list", first="INDIRECT(A8)"),
    "B9": Check("list", first="Datos!$C$1:$C$7"),
    "B10": Check("list", first="Datos!$J$1:$J$3"),
    "B11": Check("list", first='"abc, 5 ,7.5,TRUE,,01/02/2026"'),
    "B12": Check("list", first='"uno,dos"', more='showDropDown="1"'),
    "B13": Check("list", first="Vacia"),
    "B14:B15": Check("list", first="A14:A15"),
    "B16": Check("list", first='"uno,un texto largo que no cabe en el ancho de su columna"'),
    "D2:E3": Check("list", first='"uno,dos,tres"'),
    "B17": Check("list", first='"5,10%,=A1,\'7"'),
}  # fmt: skip


def listed_sheet() -> str:
    texts = {7: "Limpia", 8: "NoHay", 14: "a", 15: "b", 16: "c"}
    rows = {row: [cell(f"A{row}", texts.get(row, f"fila {row}"))] for row in range(2, 18)}
    rows[2].append(cell("B2", "dos"))
    items = "".join(rule_xml(check, ref) for ref, check in LISTED.items())
    extended = extended_xml([(Check("list", first="Datos!$C$1:$C$3"), "B18")])
    return (
        rows_xml(rows, {})
        + '<mergeCells count="1"><mergeCell ref="D2:E3"/></mergeCells>'
        + f'<dataValidations count="{len(LISTED)}">{items}</dataValidations>{extended}'
    )


def data_sheet() -> str:
    rows: dict[int, list[tuple[int, str]]] = {}
    for ref, value in OPERANDS.items():
        letter, row = ref[0], int(ref[1:])
        if value is not None:
            rows.setdefault(row, []).append((ord(letter), _content(ref, value)))
    # J1 es una fecha: en la lista se ve como en su celda.
    built = {row: [text for _, text in sorted(cells)] for row, cells in rows.items()}
    built[1] = [text.replace('r="J1"', 'r="J1" s="2"') for text in built[1]]
    return rows_xml(built, {})


def validated() -> Book:
    names = "".join(f'<definedName name="{n}">{ref}</definedName>' for n, ref in NAMES.items())
    return Book(
        [values_sheet(), typed_sheet(), listed_sheet(), data_sheet()],
        sheet_names=SHEETS,
        book_extra=f"<definedNames>{names}</definedNames>",
    )
