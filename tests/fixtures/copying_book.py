"""Libro de dos hojas para copiar, cortar, pegar y rellenar: fórmulas, formatos, combinadas y reglas."""

from __future__ import annotations

from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.xlsx_package import HEAD, MAIN, Book

# Estilos, por su número: encabezado, moneda, recuadro, combinada, ajustada y fecha.
HEADER, MONEY, BOXED, JOINED, WRAPPED, DATE = range(1, 7)
_BOX = "".join(
    f'<{side} style="thin"><color rgb="FFFF0000"/></{side}>'
    for side in ("left", "right", "top", "bottom")
)
_XF = '<xf numFmtId="{0}" fontId="{1}" fillId="{2}" borderId="{3}" xfId="0"{4}'
STYLES = (
    f'{HEAD}<styleSheet xmlns="{MAIN}">'
    '<numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;$&quot;#,##0.00"/></numFmts>'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
    '<fills count="4"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF1F4E79"/></patternFill></fill>'
    '<fill><patternFill patternType="solid"><fgColor rgb="FF92D050"/></patternFill></fill></fills>'
    '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
    f"<border>{_BOX}<diagonal/></border></borders>"
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="7">'
    + _XF.format(0, 0, 0, 0, "/>")
    + _XF.format(0, 1, 2, 0, ' applyFont="1" applyFill="1"/>')
    + _XF.format(164, 0, 0, 0, ' applyNumberFormat="1"/>')
    + _XF.format(0, 0, 0, 1, ' applyBorder="1"/>')
    + _XF.format(0, 0, 3, 1, ' applyFill="1" applyBorder="1"/>')
    + _XF.format(0, 0, 0, 0, ' applyAlignment="1"><alignment wrapText="1"/></xf>')
    + _XF.format(14, 0, 0, 0, ' applyNumberFormat="1"/>')
    + "</cellXfs>"
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '<dxfs count="1"><dxf><font><color rgb="FF9C0006"/></font></dxf></dxfs></styleSheet>'
)  # fmt: skip
NAMES = (
    '<definedName name="Tasa">Hoja1!$A$2</definedName>'
    '<definedName name="Zona">Hoja1!$A$2:$B$3</definedName>'
)
RUNS = '<c r="D10" t="inlineStr"><is><r><t>uno </t></r><r><rPr><b/><sz val="11"/><rFont val="Calibri"/></rPr><t>dos</t></r></is></c>'  # fmt: skip


def main_sheet() -> str:
    """Hoja1: lo que se copia, con referencias relativas, fijas, mixtas y a la otra hoja."""
    rows = {
        1: [cell(f"{c}1", t, style=HEADER) for c, t in zip("ABCDE", ("Dato", "Doble", "Fijas", "Otra", "Más"), strict=True)],
        2: [cell("A2", 10, style=MONEY), cell("B2", formula="A2*2", style=BOXED), cell("C2", formula="$A2+A$2+$A$2"),
            cell("D2", formula="Hoja2!B2+Hoja2!$B$2"), cell("E2", formula='INDIRECT("A2")'),
            cell("G2", 7, style=JOINED), cell("H2", style=JOINED)],
        3: [cell("A3", 20), cell("B3", formula="A3*2", style=BOXED), cell("C3", formula="SUM(A2:A5)"),
            cell("D3", formula="Hoja1!A3+'Hoja2'!C3"), cell("E3", formula='IF(A3&gt;20,"sí","no")'),
            cell("G3", style=JOINED), cell("H3", style=JOINED)],
        4: [cell("A4", 30), cell("B4", formula="A4*2", style=BOXED), cell("C4", formula="SUM(A2:B5)"),
            cell("D4", formula="Tasa*A4"), cell("E4", formula="SUM(B2:B3,B5)")],
        5: [cell("A5", 40), cell("B5", formula="A5*2", style=BOXED), cell("C5", formula="SUM($A:$A)+SUM(2:2)"),
            cell("D5", formula='"A2"&amp;A2'), cell("E5", formula='COUNTIF(A2:A5,"&gt;"&amp;A2)'),
            cell("G5", formula="G2")],
        6: [cell("G6", "un texto que se parte en varias líneas", style=WRAPPED)],
        10: [cell("A10", 1), cell("B10", 46052, style=DATE), RUNS],
        11: [cell("A11", 2), cell("D11", "enlace")],
        12: [cell("A12", 3)],
        13: [cell("A13", 4)],
    }  # fmt: skip
    return rows_xml(rows, {12: 'hidden="1"'}) + (
        '<mergeCells count="1"><mergeCell ref="G2:H3"/></mergeCells>'
        '<conditionalFormatting sqref="A2:A5"><cfRule type="expression" dxfId="0" priority="1">'
        "<formula>$B2&gt;50</formula></cfRule></conditionalFormatting>"
        '<dataValidations count="1"><dataValidation type="whole" allowBlank="1" sqref="B2:B3">'
        "<formula1>A2</formula1><formula2>100</formula2></dataValidation></dataValidations>"
        '<hyperlinks><hyperlink ref="D11" location="Hoja2!A1"/></hyperlinks>'
    )


def other_sheet() -> str:
    """Hoja2: quien lee Hoja1 desde fuera, para ver qué pasa al cortar."""
    texts = ("Hoja1!A2", "SUM(Hoja1!A2:A5)", "SUM(Hoja1!A2:B3)", "SUM(Zona)", "Hoja1!$B$4+Hoja1!B4",
             "SUM(Hoja1!A:A)", "SUM(Hoja1!2:3)", "Tasa")  # fmt: skip
    rows = {row: [cell(f"A{row}", formula=text)] for row, text in enumerate(texts, 1)}
    rows[2].append(cell("B2", 100))
    rows[3] += [cell("B3", 200), cell("C3", 300)]
    rows[5].append(cell("B5", formula="B2+C3"))
    return rows_xml(rows, {})


def copying() -> Book:
    return Book(
        [main_sheet(), other_sheet()],
        {"xl/styles.xml": STYLES},
        book_extra=f"<definedNames>{NAMES}</definedNames>",
    )
