"""Libro para ordenar y filtrar: una lista con de todo, otra con cada tipo de valor y una combinada."""

from __future__ import annotations

from tests.fixtures.copying_book import DATE, HEADER, JOINED, MONEY, STYLES, WRAPPED
from tests.fixtures.structured_book import cell, rows_xml
from tests.fixtures.xlsx_package import HEAD, MAIN, SHEET_TYPE, Book

HEADERS = ("Nombre", "Cantidad", "Fecha", "Doble", "Vecina", "Fija", "Nota")
# Nombre, cantidad y fecha de cada fila, desde la 2. Hay cantidades repetidas y una vacía.
ROWS: tuple[tuple[str, float | None, int], ...] = (
    ("pera", 30, 46052),
    ("Manzana", 10, 46023),
    ("uva", 20, 46081),
    ("ñame", 10, 45658),
    ("árbol", None, 46054),
    ("Zapote", 30, 46022),
    ("mango", 5, 46388),
    ("banano", 20, 46053),
)
# Un valor de cada tipo, en la columna J desde la 2: así se ve en qué orden van los tipos.
MIXED: tuple[str, ...] = (
    '<c r="J2" t="inlineStr"><is><t>texto</t></is></c>',
    '<c r="J3" t="b"><v>1</v></c>',
    '<c r="J4"><v>7</v></c>',
    '<c r="J5" t="e"><v>#N/A</v></c>',
    '<c r="J6" s="3"/>',
    '<c r="J7" t="inlineStr"><is><t>12</t></is></c>',
    '<c r="J8" t="b"><v>0</v></c>',
    '<c r="J9"><v>-3</v></c>',
    '<c r="J10" t="e"><v>#DIV/0!</v></c>',
    '<c r="J11"><f>""</f></c>',
    '<c r="J12" t="inlineStr"><is><t xml:space="preserve"> a</t></is></c>',
)
RUNS = '<c r="G4" t="inlineStr"><is><r><t xml:space="preserve">uno </t></r><r><rPr><b/><sz val="11"/><rFont val="Calibri"/></rPr><t>dos</t></r></is></c>'  # fmt: skip


def main_sheet() -> str:
    rows = {1: [cell(f"{c}1", t, style=HEADER) for c, t in zip("ABCDEFG", HEADERS, strict=True)]}
    for row, (name, amount, date) in enumerate(ROWS, 2):
        rows[row] = [
            cell(f"A{row}", name, style=JOINED if row == 3 else 0),
            cell(f"B{row}", amount, style=MONEY),
            cell(f"C{row}", date, style=DATE),
            cell(f"D{row}", formula=f"B{row}*2"),
            cell(f"E{row}", formula=f"SUM(B$2:B{row})+B{row + 1}"),
            cell(f"F{row}", formula=f"$B$3+Hoja1!B{row}+Hoja2!B{row}"),
        ]
    rows[4].append(RUNS)
    rows[5].append(cell("G5", "enlace"))
    rows[7].append(cell("G7", "un texto que se parte en varias líneas", style=WRAPPED))
    for row, text in enumerate(MIXED, 2):
        rows.setdefault(row, []).append(text)
    rows[1].append(cell("J1", "Tipos", style=HEADER))
    # Quién lee la lista desde afuera, y una lista con combinadas y otra de lado.
    rows[2].append(cell("L2", formula="B4"))
    rows[3].append(cell("L3", formula="SUM(B2:B5)"))
    rows[20] = [cell("A20", "z"), cell("B20", 3), cell("C20", 9)]
    rows[21] = [cell("A21", "y"), cell("B21", 1), cell("C21", 8)]
    rows[22] = [cell("A22", "x"), cell("B22", 2), cell("C22", 7)]
    rows[30] = [cell("A30", "c"), cell("B30"), cell("D30", 1)]
    rows[31] = [cell("A31", "a"), cell("B31"), cell("D31", 2)]
    rows[32] = [cell("A32", "b"), cell("B32"), cell("D32", 3)]
    formats = {4: 'ht="30" customHeight="1"', 6: 'hidden="1"'}
    return rows_xml(rows, formats) + (
        '<mergeCells count="3"><mergeCell ref="A30:B30"/><mergeCell ref="A31:B31"/>'
        '<mergeCell ref="A32:B32"/></mergeCells>'
        '<conditionalFormatting sqref="B3:B4"><cfRule type="expression" dxfId="0" priority="1">'
        "<formula>B3&gt;5</formula></cfRule></conditionalFormatting>"
        '<dataValidations count="1"><dataValidation type="whole" allowBlank="1" sqref="B3">'
        "<formula1>1</formula1><formula2>100</formula2></dataValidation></dataValidations>"
        '<hyperlinks><hyperlink ref="G5" location="Hoja2!A1"/></hyperlinks>'
        '<legacyDrawing r:id="rId1"/>'
    )


def other_sheet() -> str:
    """Hoja2: lee la lista por celda, por rango y por nombre."""
    texts = ("Hoja1!B4", "SUM(Hoja1!B2:B5)", "Celda", 'VLOOKUP("uva",Hoja1!A2:B9,2,FALSE)')
    rows = {row: [cell(f"A{row}", formula=text)] for row, text in enumerate(texts, 1)}
    for row in range(2, 10):
        rows.setdefault(row, []).append(cell(f"B{row}", row * 100))
    return rows_xml(rows, {})


def _note() -> tuple[str, str]:
    """La nota de A3 y su caja."""
    comments = (
        f'{HEAD}<comments xmlns="{MAIN}"><authors><author>Prueba</author></authors><commentList>'
        '<comment ref="A3" authorId="0" shapeId="0"><text><r><t>Nota de Manzana</t></r></text>'
        "</comment></commentList></comments>"
    )
    box = (
        '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:'
        'office" xmlns:x="urn:schemas-microsoft-com:office:excel"><o:shapelayout v:ext="edit">'
        '<o:idmap v:ext="edit" data="1"/></o:shapelayout><v:shapetype id="_x0000_t202"'
        ' coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe"><v:stroke'
        ' joinstyle="miter"/><v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
        '<v:shape id="_x0000_s1025" type="#_x0000_t202" style=\'position:absolute;margin-left:'
        "60pt;margin-top:2pt;width:108pt;height:60pt;z-index:1;visibility:hidden'"
        ' fillcolor="#ffffe1" o:insetmode="auto"><v:textbox><div></div></v:textbox>'
        '<x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/><x:Anchor>'
        "1, 15, 1, 10, 3, 15, 5, 9</x:Anchor><x:AutoFill>False</x:AutoFill><x:Row>2</x:Row>"
        "<x:Column>0</x:Column></x:ClientData></v:shape></xml>"
    )
    return comments, box


def sorting() -> Book:
    comments, box = _note()
    return Book(
        [main_sheet(), other_sheet()],
        {
            "xl/styles.xml": STYLES,
            "xl/comments1.xml": comments,
            "xl/drawings/vmlDrawing1.vml": box,
        },
        [("vmlDrawing", "../drawings/vmlDrawing1.vml"), ("comments", "../comments1.xml")],
        {"xl/comments1.xml": f"{SHEET_TYPE}.comments+xml"},
        book_extra='<definedNames><definedName name="Celda">Hoja1!$B$4</definedName></definedNames>',
    )
