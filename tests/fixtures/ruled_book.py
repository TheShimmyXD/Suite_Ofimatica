"""El libro rules.xlsx: formato condicional de los cuatro tipos que usan los libros del autor.

Cada hoja prueba una cosa y tests/fixtures/excel_rules.json guarda lo que mostró Excel.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape

from domain.sheets.references import column_letters
from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.theme import THEME_TYPE, theme_part
from tests.fixtures.xlsx_package import HEAD, MAIN, X14, Book

XM = "http://schemas.microsoft.com/office/excel/2006/main"
SHEETS = ["Comparar", "Formulas", "Repetidos", "Aspecto", "Barras", "Otra"]
# Un valor de cada clase, uno por fila. Con '=', una fórmula; None, una celda vacía.
VALUES = (
    5, 10, 0, -3, 7.5, "5", "abc", "ABC", "abd", "abc d", "", '=""', "=TRUE", "=FALSE", "=NA()",
    "=1/0", None, 45000, 0.30000000000000004, "ábc",
)  # fmt: skip
# Operador y operandos de cada columna de Comparar, desde B. $Z$1 vale 5, $Z$2 abc, $Z$3 nada,
# $Z$4 un error, $Z$5 VERDADERO y $Z$6 el texto 5.
COMPARED = (
    ("equal", "5"), ("equal", '"abc"'), ("equal", "0"), ("equal", '""'), ("equal", "TRUE"),
    ("equal", "$Z$1"), ("equal", "$Z$2"), ("equal", "$Z$3"), ("equal", "$Z$4"), ("equal", "$Z$5"),
    ("equal", "$Z$6"), ("equal", '"5"'), ("equal", "0.3"), ("notEqual", "5"), ("notEqual", '"abc"'),
    ("notEqual", "$Z$3"), ("notEqual", "0"), ("greaterThan", "5"), ("greaterThan", '"abc"'),
    ("greaterThan", "$Z$3"), ("greaterThan", "TRUE"),
    # Salta a la columna AA: la Z lleva los operandos.
    ("greaterThanOrEqual", "7.5"), ("lessThan", "5"), ("lessThan", '"abd"'),
    ("lessThanOrEqual", "0"), ("lessThan", "$Z$3"),
    ("between", "0", "7.5"), ("between", "7.5", "0"), ("between", '"a"', '"abd"'),
    ("between", "5", '"abc"'), ("notBetween", "0", "7.5"), ("notBetween", "7.5", "0"),
    ("notBetween", "5", '"abc"'), ("between", "$Z$3", "$Z$1"), ("equal", "$A1"), ("equal", "A2"),
    ("greaterThan", "MAX($A$1:$A$5)-3"), ("equal", "$A$1:$A$20"), ("between", "$Z$4", "5"),
    ("notBetween", "$Z$4", "5"),
)  # fmt: skip
OPERANDS = (5, "abc", None, "=NA()", "=TRUE", "5")

# Dónde se aplica cada regla de Formulas y su fórmula. La zona A1:C8 tiene números.
FORMULAS = (
    ("E1:E8", "LEN(TRIM(A1))>0"), ("F1:F8", "LEN(TRIM(A1))=0"), ("G1:G8", "$A1>3"),
    ("H1:H8", "A$1>3"), ("I1:I8", "ROW()=3"), ("J1:J8", "COLUMN()=10"), ("K1:K8", "A1"),
    ("L1:L8", '"x"'), ("M1:M8", '"TRUE"'), ("N1:N8", "$D1"), ("O1:O8", "NA()"), ("P1:P8", "2"),
    ("Q1:Q8", "0"), ("R1:R8", "OR($A$1:$A$8=ROW())"), ("S1:S8", "$A$1:$A$8=2"),
    ("T1:T8", "SUM(($A$1:$A$8>3)*1)>4"), ("U1:U8", "Otra!$A1>3"), ("V1:V8", "Limite<$A1"),
    ("W1:W8", 'INDIRECT("A"&ROW())=4'), ("X1:X8", "COUNTIF($B$1:$B$8,$B1)>1"),
    ("Y1:Y8", "AND($A1>2,$B1<>\"\")"), ("Z1:Z8", "MOD(ROW(),2)=0"),
    # Varias zonas: la fórmula está escrita para la esquina de arriba a la izquierda de todas.
    ("AC5:AC8 AB1:AB3", "A1=3"), ("AD3:AE6 AF1:AF2", "A1>3"),
    ("AG1:AG8", "ISERROR($D1)"), ("AH1:AH8", "$A:$A=3"), ("AI1:AI8", "INDEX($A$1:$A$8,ROW())=5"),
    ("AJ1:AJ8", "Relativo>3"), ("AK1:AK8", "SUMPRODUCT(($A$1:$A$8=$A1)*1)=1"),
    ("AL1:AL8", "TODAY()>40000"), ("AM1:AM8", "ISNUMBER(SEARCH(\"r\",$B1))"),
    ("AN1:AN8", "FORMULATEXT($D$5)<>\"\""), ("AO2:AO8", "A1=A2"),
    ("AP1:AP8", "SUM(($A$1:$A$8>=3)*1)=4"),
)  # fmt: skip
NUMBERS = (1, 2, 3, 4, 5, None, 4, 0)
WORDS = ("rojo", "verde", "Rojo", "azul", None, "rosa", "verde", "azul")
MIXED = (None, "x", 0, 1, "=NA()", "=TRUE", "TRUE", "=FALSE")

# Zonas y valores de Repetidos: cada una con su propia regla.
REPEATED = (
    ("A1:A8", (1, 2, 1, "1", "a", "A", "a b", None)),
    ("B1:B8", (None, None, "", "", '=""', '=""', 0, "=FALSE")),
    ("C1:C8", ("=TRUE", "=TRUE", "TRUE", 1, "=NA()", "=NA()", "=1/0", "x")),
    ("D1:D8", ("a*", "abc", "?", "b", "~a", "a", "ab*", "ab*")),
    ("E1:E8", (0.3, "=0.1+0.2", 0.1, "=0.1", 45000, 45000, "é", "e")),
    ("F1:F4 H1:H4", (1, 2, 3, 4, 4, 5, 6, 1)),
    ("J1:J8", (1, 2, 3, 4, 5, 6, 7, 8)),
    ("L1:L8", ("1", "1", "=1", "01", "1.0", 1.0, "É", "é")),
    ("N1:N8", (">1", 2, 3, "<>", "=2", "1e2", 100, "<5")),
)  # fmt: skip

# Cambios que se hacen en Excel y aquí, en tandas: hoja, celda y lo que se escribe.
EDITS = {
    "Comparar": [[["Comparar", "Z1", "10"], ["Comparar", "A1", "10"], ["Comparar", "C3", "abc"]]],
    "Formulas": [
        [["Formulas", "A1", "5"], ["Formulas", "B2", "rojo"], ["Formulas", "D3", ""]],
        [["Otra", "A2", "8"]],
    ],
    "Repetidos": [[["Repetidos", "J8", "1"], ["Repetidos", "F1", "9"]]],
}


@dataclass(frozen=True, slots=True)
class Look:
    """Lo que se ve en una zona de Aspecto: el estilo de la celda y sus reglas, por prioridad."""

    base: int
    # Contenido de cada dxf y si detiene las demás.
    rules: tuple[tuple[str, bool], ...]


def _fill(kind: str, **colors: str) -> str:
    pattern = f' patternType="{kind}"' if kind else ""
    inside = "".join(
        f"<{tag} {colors[tag].replace(':', '=', 1)}/>"
        for tag in ("fgColor", "bgColor")
        if tag in colors
    )
    return f"<fill><patternFill{pattern}>{inside}</patternFill></fill>"


def _border(**sides: str) -> str:
    lines = "".join(
        f'<{side} style="{sides[side]}"><color rgb="FF0070C0"/></{side}>' if sides.get(side) else ""
        for side in ("left", "right", "top", "bottom")
    )
    return f"<border>{lines}</border>"


RED, GREEN, BLUE = ('rgb:"FFFF0000"', 'rgb:"FF00B050"', 'rgb:"FF0070C0"')
_YELLOW = _fill("", bgColor='rgb:"FFFFFF00"')
_PINK = _fill("", bgColor='rgb:"FFFFC7CE"')
_BOLD, _ITALIC = '<font><b/><i val="0"/></font>', '<font><b val="0"/><i/></font>'
_RED_FONT = '<font><color rgb="FFFF0000"/></font>'
_ALL = _border(left="thin", right="thin", top="thin", bottom="thin")
# base: 0 sin nada; 1 negrita, relleno verde y bordes; 2 cursiva, tachado y subrayado; 3 tramado.
LOOKS = (
    Look(0, ((_YELLOW, False),)), Look(1, ((_YELLOW, False),)),
    Look(0, ((_fill("none", bgColor=RED), False),)), Look(1, ((_fill("none", bgColor=RED), False),)),
    Look(0, ((_fill("solid", fgColor=RED, bgColor=GREEN), False),)),
    Look(0, ((_fill("solid", fgColor=RED), False),)), Look(0, ((_fill("", fgColor=RED), False),)),
    Look(0, ((_fill("lightGray", fgColor=RED, bgColor=GREEN), False),)),
    Look(0, ((_fill("gray125", bgColor=GREEN), False),)), Look(3, ((_YELLOW, False),)),
    Look(3, ((_fill("", fgColor=RED), False),)), Look(1, ((_fill("none"), False),)),
    Look(0, ((_fill("", bgColor='theme:"4" tint="0.79998168889431442"'), False),)),
    Look(0, ((_fill("", bgColor='indexed:"10"'), False),)),
    Look(1, ((_fill("", bgColor='auto:"1"'), False),)),
    Look(0, ((_BOLD, False),)), Look(1, ((_ITALIC, False),)), Look(2, ((_BOLD, False),)),
    Look(2, (('<font><strike val="0"/><u val="none"/></font>', False),)),
    Look(0, (('<font><b/><strike/><u val="double"/><color theme="5"/></font>', False),)),
    Look(0, (('<font><u/><color auto="1"/></font>', False),)), Look(2, ((_RED_FONT, False),)),
    Look(0, ((_ALL, False),)), Look(1, ((_ALL, False),)), Look(1, ((_border(left="dashed"), False),)),
    Look(1, (('<border><left/><right/><top/><bottom/></border>', False),)),
    Look(1, (('<border><left style="none"/><bottom style="hair"/></border>', False),)),
    Look(0, (('<numFmt numFmtId="170" formatCode="0.00&quot; m&quot;"/>', False),)),
    Look(0, (('<numFmt numFmtId="170" formatCode="[Red]0.0"/>' + _YELLOW, False),)),
    # Dos reglas a la vez: qué toma Excel de cada una.
    Look(0, ((_YELLOW, False), (_PINK, False))), Look(0, ((_RED_FONT, False), (_YELLOW, False))),
    Look(0, ((_RED_FONT, True), (_YELLOW, False))), Look(0, ((_BOLD, False), (_ITALIC, False))),
    Look(0, (("<font><b/></font>", False), ("<font><i/></font>", False))),
    Look(0, (("<font><b/></font>", False), (_RED_FONT, False))),
    Look(0, (("<font><u/></font>", False), ("<font><strike/></font>", False))),
    Look(0, ((_border(left="thin"), False), (_border(top="thin", left="dashed"), False))),
    Look(1, ((_border(left="thin"), False), (_border(top="thin", left="dashed"), False))),
    Look(0, ((_fill("lightGray"), False), (_YELLOW, False))),
    Look(0, ((_fill("", fgColor=RED), False), (_YELLOW, False))),
    Look(0, ((_fill("none", bgColor=RED), False), (_YELLOW, False))),
    Look(0, (('<numFmt numFmtId="170" formatCode="0.0"/>', False),
             ('<numFmt numFmtId="171" formatCode="0.000"/>' + _PINK, False))),
    Look(1, ((_border(top="medium", bottom="thick"), False),)),
    # Una regla que solo trae la trama, o solo su color, sobre una celda ya rellena.
    Look(1, ((_fill("", fgColor=RED), False),)), Look(1, ((_fill("lightGray"), False),)),
    Look(1, ((_fill("lightGray", fgColor=RED), False),)),
)  # fmt: skip

SIGNED = (-5, -2, 0, 3, 10, 1, "x", None, "=TRUE", -10)
HIGH = (4, 5, 8, 12, 6, "x", None, 10, 7, 4.4)
UNEVEN = (-2, 10, 5, -1, 0, 1, 7.5, None, -0.5, 3)
FLAT = (4, 4, 4, 4, None, None, None, None, None, None)


@dataclass(frozen=True, slots=True)
class Bar:
    """Una columna de Barras. extra vacía: la regla de 2007, sin la extensión x14."""

    values: tuple[object, ...]
    main: str = '<cfvo type="min"/><cfvo type="max"/>'
    limits: str = '<x14:cfvo type="autoMin"/><x14:cfvo type="autoMax"/>'
    extra: str = 'minLength="0" maxLength="100" gradient="0"'
    colors: str = '<x14:negativeFillColor rgb="FFFF0000"/><x14:axisColor rgb="FF000000"/>'
    attributes: str = ""


def _limits(low: str, high: str) -> str:
    def one(text: str) -> str:
        kind, _, value = text.partition(":")
        return f'<x14:cfvo type="{kind}">{f"<xm:f>{value}</xm:f>" if value else ""}</x14:cfvo>'

    return one(low) + one(high)


_AXIS = '<x14:axisColor rgb="FF000000"/>'
_WITH_BORDER = (
    '<x14:borderColor rgb="FF0000FF"/><x14:negativeFillColor rgb="FFFF0000"/>'
    f'<x14:negativeBorderColor rgb="FF800000"/>{_AXIS}'
)


def _both(low: str, high: str) -> dict[str, str]:
    """Los mismos límites en la regla y en su extensión, como los escribe Excel."""
    main = "".join(
        f'<cfvo type="{kind}"' + (f' val="{value}"' if value else "") + "/>"
        for kind, _, value in (low.partition(":"), high.partition(":"))
    )
    return {"main": main, "limits": _limits(low, high)}


_SOLID = 'minLength="0" maxLength="100" gradient="0"'
_NEGATIVE = (-5, -2, -1, -10, -7.5, -3, "x", None, None, -4)
BARS = (
    # La de los libros del autor, con positivos, con negativos y con todos iguales.
    Bar(HIGH), Bar(SIGNED), Bar(FLAT), Bar(UNEVEN),
    # La regla de 2007, que va del 10 al 90 % y no tiene eje.
    Bar(HIGH, extra=""), Bar(UNEVEN, extra=""), Bar(FLAT, extra=""),
    Bar(HIGH, extra="", attributes=' minLength="0" maxLength="100"'),
    Bar(HIGH, **_both("min", "max")), Bar(UNEVEN, **_both("min", "max")),
    Bar(FLAT, **_both("min", "max")),
    Bar(HIGH, **_both("num:5", "num:10")), Bar(HIGH, **_both("percent:20", "percent:80")),
    Bar(HIGH, **_both("percentile:20", "percentile:80")),
    Bar(HIGH, **_both("formula:$A$1", "formula:$A$4*2")), Bar(HIGH, **_both("num:10", "num:5")),
    Bar(HIGH, **_both("num:-10", "num:20")), Bar(UNEVEN, **_both("num:0", "num:5")),
    # Con límites distintos en la regla y en la extensión.
    Bar(HIGH, limits=_limits("num:5", "num:10")),
    Bar(HIGH, extra='minLength="10" maxLength="60" gradient="0"',
        attributes=' minLength="10" maxLength="60"'),
    Bar(UNEVEN, extra='minLength="0" maxLength="100"'),
    Bar(SIGNED, extra=f'{_SOLID} border="1" negativeBarBorderColorSameAsPositive="0"',
        colors=_WITH_BORDER),
    Bar(UNEVEN, extra=f'{_SOLID} direction="rightToLeft"'),
    Bar(UNEVEN, extra=f'{_SOLID} axisPosition="middle"'),
    Bar(UNEVEN, extra=f'{_SOLID} axisPosition="none"'),
    Bar(SIGNED, extra=f'{_SOLID} negativeBarColorSameAsPositive="1"', colors=_AXIS),
    Bar(HIGH, extra=f'{_SOLID} showValue="0"', attributes=' showValue="0"'),
    Bar(_NEGATIVE), Bar(_NEGATIVE, **_both("min", "max")),
    Bar((0.1, 0, 30, 100, 55, 0.4, 0.6, 99.5, 1.5, 2)),
)  # fmt: skip


def _content(ref: str, value: object, style: int = 0) -> str:
    if isinstance(value, str) and value.startswith("="):
        return cell(ref, formula=escape(value[1:], quote=False), style=style)
    return cell(ref, escape(value) if isinstance(value, str) else value, style=style)


def _columns(columns: dict[str, tuple[object, ...]]) -> str:
    rows: dict[int, list[str]] = {}
    ordered = sorted(columns.items(), key=lambda item: (len(item[0]), item[0]))
    for letters, values in ordered:
        for row, value in enumerate(values, 1):
            if value is not None:
                rows.setdefault(row, []).append(_content(f"{letters}{row}", value))
    return rows_xml(rows, {})


def _rule(
    where: str, kind: str, priority: int, formulas: tuple[str, ...] = (), extra: str = ""
) -> str:
    texts = "".join(f"<formula>{escape(text, quote=False)}</formula>" for text in formulas)
    return (
        f'<conditionalFormatting sqref="{where}"><cfRule type="{kind}" priority="{priority}"'
        f"{extra}>{texts}</cfRule></conditionalFormatting>"
    )


def compared_columns() -> list[tuple[str, tuple[str, ...]]]:
    """La columna de cada regla de Comparar. La Z queda para los operandos."""
    free = [number for number in range(2, len(COMPARED) + 3) if number != 26]
    return [(column_letters(number), case) for number, case in zip(free, COMPARED, strict=False)]


def _compared() -> str:
    cases = compared_columns()
    columns = {"A": VALUES, "Z": OPERANDS} | {letters: VALUES for letters, _ in cases}
    return _columns(columns) + "".join(
        _rule(f"{letters}1:{letters}{len(VALUES)}", "cellIs", number, tuple(operands),
              f' dxfId="0" operator="{operator}"')
        for number, (letters, (operator, *operands)) in enumerate(cases, 1)
    )  # fmt: skip


def _repeated() -> str:
    columns: dict[str, tuple[object, ...]] = {}
    rules = []
    for number, (where, values) in enumerate(REPEATED, 1):
        zones, start = where.split(), 0
        size = len(values) // len(zones)
        for zone in zones:
            columns[zone[0]] = values[start : start + size]
            start += size
        rules.append(_rule(where, "duplicateValues", number, extra=' dxfId="0"'))
    return _columns(columns) + "".join(rules)


def look_cell(number: int) -> tuple[int, int]:
    """Fila y columna de un caso de Aspecto: separados, para que un borde no toque a otro."""
    return 2 + number // 8 * 2, 2 + number % 8 * 2


def _looks() -> str:
    rows: dict[int, list[str]] = {}
    rules, dxf, priority = [], 1, 1
    for number, look in enumerate(LOOKS):
        row, column = look_cell(number)
        ref = f"{column_letters(column)}{row}"
        rows.setdefault(row, []).append(cell(ref, 1.25, style=look.base))
        for _, stops in look.rules:
            extra = f' dxfId="{dxf}"' + (' stopIfTrue="1"' if stops else "")
            rules.append(_rule(ref, "expression", priority, ("TRUE",), extra))
            dxf, priority = dxf + 1, priority + 1
    return rows_xml(rows, {}) + "".join(rules)


def _bars() -> str:
    columns, rules, extended = {}, [], []
    for number, bar in enumerate(BARS, 1):
        letters = column_letters(number)
        where, key = (
            f"{letters}1:{letters}{len(bar.values)}",
            f"{{00000000-0000-4000-8000-{number:012}}}",
        )
        columns[letters] = bar.values
        link = (
            f'<extLst><ext uri="{{B025F937-C7B1-47D3-B67F-A62EFF666E3E}}"><x14:id>{key}</x14:id></ext></extLst>'
            if bar.extra else ""
        )  # fmt: skip
        rules.append(
            f'<conditionalFormatting sqref="{where}"><cfRule type="dataBar" priority="{number}">'
            f'<dataBar{bar.attributes}>{bar.main}<color rgb="FF638EC6"/></dataBar>{link}'
            "</cfRule></conditionalFormatting>"
        )
        if bar.extra:
            extended.append(
                f'<x14:conditionalFormatting><x14:cfRule type="dataBar" id="{key}"><x14:dataBar {bar.extra}>'
                f"{bar.limits}{bar.colors}</x14:dataBar></x14:cfRule><xm:sqref>{where}</xm:sqref>"
                "</x14:conditionalFormatting>"
            )
    return (
        f'<cols><col min="1" max="{len(BARS)}" width="13.7109375" customWidth="1"/></cols>'
        f"{_columns(columns)}{''.join(rules)}"
        f'<extLst><ext uri="{{78C0D931-6437-407d-A8EE-F0AAD7539E65}}" xmlns:x14="{X14}">'
        f'<x14:conditionalFormattings xmlns:xm="{XM}">{"".join(extended)}</x14:conditionalFormattings>'
        "</ext></extLst>"
    )


def _styles() -> str:
    dxfs = ['<font><color rgb="FF9C0006"/></font>' + _PINK]
    dxfs += [body for look in LOOKS for body, _ in look.rules]
    line = '<color rgb="FF7030A0"/>'
    sides = "".join(f'<{s} style="medium">{line}</{s}>' for s in ("left", "right", "top", "bottom"))
    base = '<sz val="11"/><color theme="1"/><name val="Calibri"/>'
    return (
        f'{HEAD}<styleSheet xmlns="{MAIN}"><fonts count="3"><font>{base}</font>'
        f"<font><b/>{base}</font><font><i/><strike/><u/>{base}</font></fonts>"
        '<fills count="4"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid">'
        '<fgColor rgb="FF92D050"/></patternFill></fill><fill><patternFill patternType="lightGray">'
        '<fgColor rgb="FF0000FF"/><bgColor rgb="FFFFFFFF"/></patternFill></fill></fills>'
        '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
        f"<border>{sides}<diagonal/></border></borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1"/>'
        '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        f'<dxfs count="{len(dxfs)}">{"".join(f"<dxf>{body}</dxf>" for body in dxfs)}</dxfs></styleSheet>'
    )


def ruled() -> Book:
    formulas = _columns({"A": NUMBERS, "B": WORDS, "C": NUMBERS[::-1], "D": MIXED}) + "".join(
        _rule(where, "expression", number, (text,), ' dxfId="0"')
        for number, (where, text) in enumerate(FORMULAS, 1)
    )
    other = _columns({"A": (9, 1, 4, 2, None, "x", 3, 5)})
    names = (
        '<definedNames><definedName name="Limite">3</definedName>'
        '<definedName name="Relativo">Formulas!$A1</definedName></definedNames>'
    )
    return Book(
        [_compared(), formulas, _repeated(), _looks(), _bars(), other],
        parts={"xl/styles.xml": _styles(), "xl/theme/theme1.xml": theme_part()},
        types={"xl/theme/theme1.xml": THEME_TYPE},
        book_rels=[("theme", "theme/theme1.xml")],
        book_extra=names,
        sheet_names=SHEETS,
    )
