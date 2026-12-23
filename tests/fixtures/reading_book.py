"""El libro reading.xlsx: rangos que sumar, filas ocultas, nombres, zoom y textos con formatos."""

from __future__ import annotations

from tests.fixtures.theme import THEME_TYPE, theme_part
from tests.fixtures.xlsx_package import HEAD, MAIN, SHEET_TYPE, Book

_CALIBRI = '<sz val="11"/><color theme="1"/><name val="Calibri"/><family val="2"/>'
_XF = '<xf numFmtId="{}" fontId="{}" fillId="0" borderId="0" xfId="0" {}>{}</xf>'
# Los formatos de número propios, desde el 164.
FORMATS = [
    '"$"#,##0.00', '#,##0.00" EUR"', "0.000", '#,##0.00;[Red]-#,##0.00;"cero"', "dd hh:mm", "hh",
]  # fmt: skip
MORE_FORMATS = [18, 45, 46, 47, 22, 11, 12, 168, 169]
_STYLES = [
    _XF.format(0, 0, "", ""),
    _XF.format(9, 0, 'applyNumberFormat="1"', ""),
    _XF.format(164, 0, 'applyNumberFormat="1"', ""),
    _XF.format(165, 0, 'applyNumberFormat="1"', ""),
    _XF.format(14, 0, 'applyNumberFormat="1"', ""),
    _XF.format(49, 0, 'applyNumberFormat="1"', ""),
    _XF.format(166, 0, 'applyNumberFormat="1"', ""),
    _XF.format(167, 0, 'applyNumberFormat="1"', ""),
    # Para los textos con varios formatos: ajustado, letra propia, a la derecha y reducido.
    _XF.format(0, 0, 'applyAlignment="1"', '<alignment vertical="top" wrapText="1"/>'),
    _XF.format(0, 1, 'applyFont="1"', ""),
    _XF.format(0, 0, 'applyAlignment="1"', '<alignment horizontal="right"/>'),
    _XF.format(0, 0, 'applyAlignment="1"', '<alignment shrinkToFit="1"/>'),
    _XF.format(20, 0, 'applyNumberFormat="1"', ""),
    # Horas (18, 45 a 47), fecha con hora (22), exponente, fracción y uno propio con día y hora.
    *(_XF.format(number, 0, 'applyNumberFormat="1"', "") for number in MORE_FORMATS),
]
FIRST_MORE = 13
PERCENT, MONEY, EUROS, DATE, TEXT, THREE, COLORED, WRAPPED, OWN, RIGHT, SHRUNK, HOUR = range(1, 13)
STYLES = (
    f'{HEAD}<styleSheet xmlns="{MAIN}"><numFmts count="{len(FORMATS)}">'
    + "".join(
        f'<numFmt numFmtId="{number}" formatCode="{code.replace(chr(34), "&quot;")}"/>'
        for number, code in enumerate(FORMATS, 164)
    )
    + f'</numFmts><fonts count="2"><font>{_CALIBRI}<scheme val="minor"/></font><font><b/>'
    '<sz val="14"/><color rgb="FF0070C0"/><name val="Arial"/><family val="2"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    f'<cellXfs count="{len(_STYLES)}">{"".join(_STYLES)}</cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)


def _run(text: str, look: str | None = None) -> str:
    font = "" if look is None else f"<rPr>{look}</rPr>"
    return f'<r>{font}<t xml:space="preserve">{text}</t></r>'


def _font(before: str = "", size: float = 11, color: str = 'theme="1"', name: str = "Calibri"):
    return f'{before}<sz val="{size}"/><color {color}/><rFont val="{name}"/><family val="2"/>'


_RED = 'rgb="FFFF0000"'
# Textos compartidos: los tramos sin <rPr> van con la letra de la celda.
RICH = [
    _run("Nota: ") + _run("urgente", _font("<b/>", color=_RED)) + _run(" y normal", _font()),
    _run("Grande", _font(size=18)) + _run(" y ", _font()) + _run("chica", _font(size=8)),
    _run("Uno ", _font("<b/>")) + _run("dos ", _font("<i/>")) + _run("tres", _font("<u/>"))
    + _run(" cuatro", _font("<strike/>")) + _run(" cinco", _font(name="Arial")),
    _run("Primera linea\n", _font("<b/>")) + _run("segunda, que es mas larga y no cabe", _font())
    + _run("\ntercera", _font(color='theme="4"')),
    _run("m", _font()) + _run("3", _font('<vertAlign val="superscript"/>'))
    + _run(" y H", _font()) + _run("2", _font('<vertAlign val="subscript"/>')) + _run("O", _font()),
    "<t>sin formato</t>",
]  # fmt: skip


def _cell(spot: str, value: object, style: int = 0) -> str:
    """Un texto que empieza por = es una fórmula con su resultado después de la barra."""
    head = f'<c r="{spot}"' + (f' s="{style}"' if style else "")
    if value is None:
        return f"{head}/>"
    if isinstance(value, bool):
        return f'{head} t="b"><v>{int(value)}</v></c>'
    if isinstance(value, int | float):
        return f"{head}><v>{value!r}</v></c>"
    if not str(value).startswith("="):
        return f'{head} t="inlineStr"><is><t>{value}</t></is></c>'
    formula, result = str(value)[1:].split("|")
    kind = "e" if result.startswith("#") else "str" if result == "" else "n"
    return f'{head} t="{kind}"><f>{formula}</f><v>{result}</v></c>'


def _rows(rows: dict[int, list[str]], hidden: tuple[int, ...] = ()) -> str:
    return "<sheetData>" + "".join(
        f'<row r="{row}"{" hidden=" + chr(34) + "1" + chr(34) if row in hidden else ""}>'
        f"{''.join(cells)}</row>"
        for row, cells in rows.items()
    ) + "</sheetData>"  # fmt: skip


def _numbers() -> str:
    """Lo que se elige para mirar la barra de estado. Ocultas a mano: la fila 12 y la columna I."""
    rows = {
        1: [_cell("A1", 1), _cell("B1", 0.1, PERCENT), _cell("C1", 1234.5, MONEY),
            _cell("D1", 45000, DATE), _cell("E1", 1), _cell("F1", True), _cell("G1", 1),
            _cell("K1", 1, THREE), _cell("L1", 5, COLORED)],
        2: [_cell("A2", 2), _cell("B2", 0.25, PERCENT), _cell("C2", 10, MONEY),
            _cell("D2", 45010, DATE), _cell("E2", "=1/0|#DIV/0!"), _cell("F2", 5),
            _cell("G2", "=1/3|0.33333333333333331"), _cell("K2", 2), _cell("L2", -5, COLORED)],
        3: [_cell("A3", 4), _cell("B3", 0.333, PERCENT), _cell("C3", 20, EUROS),
            _cell("D3", 0.75, HOUR), _cell("E3", 3), _cell("F3", False),
            _cell("G3", 123456789012), _cell("K3", 1.23456, TEXT), _cell("L3", -20, COLORED)],
        4: [_cell("A4", "uno"), _cell("C4", -5000, MONEY), _cell("D4", 0.5, HOUR),
            _cell("E4", "=NA()|#N/A"), _cell("F4", '=""|'), _cell("G4", 0.000012345),
            _cell("K4", 3, THREE)],
        5: [_cell("A5", "dos"), _cell("D5", -3, DATE), _cell("F5", 7), _cell("G5", "12", TEXT)],
        6: [_cell("G6", 1e21), _cell("N6", 6), _cell("O6", 6),
            _cell("Q6", 3), _cell("R6", None)],
        7: [_cell("G7", 1234567.891), _cell("N7", None), _cell("O7", None)],
        11: [_cell("A11", 10), _cell("H11", 1), _cell("I11", 2), _cell("J11", 4)],
        12: [_cell("A12", 20), _cell("B12", "=1/0|#DIV/0!")],
        13: [_cell("A13", 30), _cell("B13", 8)],
        # Sumas de 0 con varios formatos.
        17: [_cell(f"{'ABCDEFGHI'[i]}17", 45000.25 if number in (22, 168) else 0.25, FIRST_MORE + i)
             for i, number in enumerate(MORE_FORMATS)],
        18: [_cell(f"{'ABCDEFGHI'[i]}18", 1.5, FIRST_MORE + i) for i in range(len(MORE_FORMATS))],
        15: [_cell("A15", 1, PERCENT), _cell("B15", 1, THREE), _cell("C15", 1, MONEY),
             _cell("D15", 1, DATE), _cell("E15", 1, COLORED), _cell("F15", 0, COLORED)],
        16: [_cell("A16", -1, PERCENT), _cell("B16", -1, THREE), _cell("C16", -1, MONEY),
             _cell("D16", -1, DATE), _cell("E16", -1, COLORED), _cell("F16", 0, COLORED)],
    }  # fmt: skip
    # Lo que en binario no da 0 justo.
    rows |= {20 + i: [_cell(f"A{20 + i}", value)] for i, value in enumerate((0.1, 0.2, -0.3))}
    rows |= {25 + i: [_cell(f"A{25 + i}", value)] for i, value in enumerate((1.1, 2.2, -3.3))}
    rows = dict(sorted(rows.items()))
    return (
        '<cols><col min="9" max="9" width="9.140625" hidden="1" customWidth="1"/></cols>'
        f'{_rows(rows, (12,))}<mergeCells count="2"><mergeCell ref="N6:O7"/><mergeCell ref="Q6:R6"/></mergeCells>'
    )


def _zoomed() -> str:
    """Zoom guardado de 85 y una fila fija."""
    rows = {row: [_cell(f"{column}{row}", row) for column in "ABC"] for row in range(1, 5)}
    return (
        '<sheetViews><sheetView zoomScale="85" zoomScaleNormal="85" workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
        f'</sheetViews><cols><col min="2" max="2" width="20.7109375" customWidth="1"/></cols>'
        f"{_rows(rows)}"
    )


def _filtered() -> str:
    """Un filtro que deja ver los 1. La vista es la de saltos de página, con su propio zoom."""
    rows = {1: [_cell("A1", "n")]}
    rows |= {row: [_cell(f"A{row}", 2 - row % 2), _cell(f"B{row}", row)] for row in range(2, 7)}
    rows |= {9: [_cell("A9", 10)], 10: [_cell("A10", 20)], 11: [_cell("A11", 30)]}
    return (
        '<sheetViews><sheetView view="pageBreakPreview" zoomScale="70" zoomScaleNormal="100"'
        ' zoomScaleSheetLayoutView="70" workbookViewId="0"/></sheetViews>'
        f"{_rows(rows, (2, 4, 6, 10))}"
        '<autoFilter ref="A1:A6"><filterColumn colId="0"><filters><filter val="1"/></filters>'
        "</filterColumn></autoFilter>"
    )


def _texts() -> str:
    """Los textos de RICH en varias alineaciones, y el primero también escrito en la celda."""

    def shared(spot: str, index: int, style: int = 0) -> str:
        return f'<c r="{spot}" s="{style}" t="s"><v>{index}</v></c>'

    rows = {
        2: [shared("B2", 0), shared("D2", 0, OWN)],
        3: [shared("B3", 1)],
        4: [shared("B4", 2), shared("D4", 2, RIGHT)],
        5: [shared("B5", 3, WRAPPED), shared("D5", 5)],
        6: [shared("B6", 4), shared("D6", 2, SHRUNK)],
        7: [f'<c r="B7" t="inlineStr"><is>{RICH[0]}</is></c>'],
    }
    return (
        '<cols><col min="2" max="4" width="20.7109375" customWidth="1"/></cols>'
        f"{_rows(rows).replace('<row r="5"', '<row r="5" ht="75" customHeight="1"')}"
    )


# Los nombres del libro; el último es de la segunda hoja.
NAMES = {
    "Total": "Hoja1!$C$4", "Bloque": "Hoja1!$B$2:$D$5", "EnOtra": "Hoja2!$B$3",
    "Suma": "SUM(Hoja1!$A$1:$A$3)", "Doble": "Hoja1!$A$1,Hoja1!$C$3", "Columna": "Hoja1!$C:$C",
    "Roto": "Hoja1!#REF!", "Constante": "0.19",
}  # fmt: skip


def reading() -> Book:
    names = "".join(
        f'<definedName name="{name}">{text}</definedName>' for name, text in NAMES.items()
    )
    names += '<definedName name="Local" localSheetId="1">Hoja2!$C$4</definedName>'
    names += '<definedName name="Oculto" hidden="1">Hoja1!$A$5</definedName>'
    items = "".join(f"<si>{text}</si>" for text in RICH)
    return Book(
        [_numbers(), _zoomed(), _filtered(), _texts()],
        {
            "xl/styles.xml": STYLES,
            "xl/theme/theme1.xml": theme_part(),
            "xl/sharedStrings.xml": f'{HEAD}<sst xmlns="{MAIN}">{items}</sst>',
        },
        types={
            "xl/theme/theme1.xml": THEME_TYPE,
            "xl/sharedStrings.xml": f"{SHEET_TYPE}.sharedStrings+xml",
        },
        book_rels=[("theme", "theme/theme1.xml")],
        book_extra=f"<definedNames>{names}</definedNames>",
    )
