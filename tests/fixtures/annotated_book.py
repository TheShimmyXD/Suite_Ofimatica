"""El libro notes.xlsx: notas de todas las formas, enlaces de todas las clases y una hoja sin nada."""

from __future__ import annotations

from tests.fixtures.xlsx_package import HEAD, MAIN, SHEET_TYPE, Book

BOLD = '<rPr><b/><sz val="9"/><color indexed="81"/><rFont val="Tahoma"/><family val="2"/></rPr>'
PLAIN = '<rPr><sz val="9"/><color indexed="81"/><rFont val="Tahoma"/><family val="2"/></rPr>'
RED = '<rPr><i/><sz val="12"/><color rgb="FFFF0000"/><rFont val="Calibri"/><family val="2"/></rPr>'
OUTSIDE = '" TargetMode="External'
LONG = "Una nota larga que no cabe en su caja y sigue hasta que se corta por abajo. " * 4

# Por filas, como las escribe Excel. Celda, tramos (formato y texto), ancla, estilo y relleno de la caja, y si está siempre a la vista.
NOTES: tuple[tuple[str, tuple[tuple[str, str], ...], str, str, str, bool], ...] = (
    (
        "B2",
        ((BOLD, "Prueba:"), (PLAIN, "\nRevisar esta cifra")),
        "2, 15, 0, 10, 4, 15, 4, 9",
        "",
        "infoBackground [80]",
        False,
    ),
    (
        "G3",
        ((PLAIN, "Con "), (RED, "formato"), (PLAIN, " propio")),
        "8, 15, 1, 10, 12, 40, 12, 5",
        "",
        "#ddebf7",
        False,
    ),
    ("E5", ((PLAIN, LONG),), "5, 15, 3, 10, 7, 31, 7, 9", "", "#ffffe1", False),
    ("C12", (("", "Siempre a la vista"),), "3, 15, 10, 10, 5, 15, 14, 9", "", "#ffffe1", True),
)

LINKS = (
    '<hyperlink ref="A14" r:id="rId3" tooltip="La página de ejemplo" display="web"/>'
    '<hyperlink ref="A15" location="\'Hoja 3\'!B5" display="interno"/>'
    '<hyperlink ref="A16" r:id="rId4"/>'
    '<hyperlink ref="A17:B18" r:id="rId5"/>'
    '<hyperlink ref="A19" r:id="rId6"/>'
    '<hyperlink ref="A20" r:id="rId7" location="parte dos"/>'
    '<hyperlink ref="A21" location="Destino"/>'
    '<hyperlink ref="A22" location="NoExiste!A1"/>'
)
TARGETS = (
    "https://example.com/",
    "mailto:nadie@example.com?subject=Prueba%20dos",
    "https://example.com/ruta?a=1&amp;b=2",
    "otro%20libro.xlsx",
    "https://example.com/manual",
)


def notes_xml() -> str:
    items = "".join(
        f'<comment ref="{ref}" authorId="0" shapeId="0"><text>'
        + "".join(f'<r>{look}<t xml:space="preserve">{text}</t></r>' for look, text in runs)
        + "</text></comment>"
        for ref, runs, *_ in NOTES
    )
    return (
        f'{HEAD}<comments xmlns="{MAIN}"><authors><author>Prueba</author></authors>'
        f"<commentList>{items}</commentList></comments>"
    )


def boxes_vml() -> str:
    shapes = ""
    for i, (ref, _, anchor, _, fill, visible) in enumerate(NOTES):
        column, row = ord(ref[0]) - ord("A"), int(ref[1:]) - 1
        shapes += (
            f'<v:shape id="_x0000_s{1025 + i}" type="#_x0000_t202" style=\'position:absolute;'
            f"margin-left:60pt;margin-top:2pt;width:108pt;height:60pt;z-index:{i + 1};"
            f'visibility:{"visible" if visible else "hidden"}\' fillcolor="{fill}"'
            ' o:insetmode="auto"><v:fill color2="infoBackground [80]"/><v:shadow color="none"'
            ' obscured="t"/><v:path o:connecttype="none"/><v:textbox style=\'mso-direction-alt:'
            "auto'><div style='text-align:left'></div></v:textbox>"
            '<x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/>'
            f"<x:Anchor>{anchor}</x:Anchor><x:AutoFill>False</x:AutoFill><x:Row>{row}</x:Row>"
            f"<x:Column>{column}</x:Column>{'<x:Visible/>' if visible else ''}</x:ClientData>"
            "</v:shape>"
        )
    return (
        '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:'
        'office" xmlns:x="urn:schemas-microsoft-com:office:excel"><o:shapelayout v:ext="edit">'
        '<o:idmap v:ext="edit" data="1"/></o:shapelayout><v:shapetype id="_x0000_t202"'
        ' coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe"><v:stroke'
        ' joinstyle="miter"/><v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
        f"{shapes}</xml>"
    )


def annotated() -> Book:
    """Hoja1 con notas y enlaces, Hoja2 con celdas y ninguna nota, y Hoja 3, a donde va un enlace."""
    texts = {14: "web", 15: "interno", 16: "correo", 17: "rango", 19: "archivo", 20: "con parte"}
    texts |= {21: "nombre", 22: "roto"}
    rows = '<row r="2"><c r="B2"><v>5</v></c></row><row r="3"><c r="G3"><v>7</v></c></row>'
    rows += '<row r="7" ht="45" customHeight="1"/><row r="9" hidden="1"/>'
    rows += "".join(
        f'<row r="{row}"><c r="A{row}" t="inlineStr"><is><t>{text}</t></is></c></row>'
        for row, text in texts.items()
    )
    rows += (
        '<row r="23"><c r="A23" t="str"><f>HYPERLINK("https://example.com/f","fórmula")</f>'
        "<v>fórmula</v></c></row>"
    )
    first = (
        '<cols><col min="2" max="2" width="4" customWidth="1"/>'
        '<col min="5" max="5" width="30" customWidth="1"/>'
        '<col min="6" max="6" width="9" hidden="1" customWidth="1"/></cols>'
        f'<sheetData>{rows}</sheetData><mergeCells count="1"><mergeCell ref="G3:H4"/></mergeCells>'
        f'<hyperlinks>{LINKS}</hyperlinks><pageMargins left="0.7" right="0.7" top="0.75"'
        ' bottom="0.75" header="0.3" footer="0.3"/><legacyDrawing r:id="rId1"/>'
    )
    plain = '<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>'
    return Book(
        [first, plain, plain],
        {"xl/comments1.xml": notes_xml(), "xl/drawings/vmlDrawing1.vml": boxes_vml()},
        [
            ("vmlDrawing", "../drawings/vmlDrawing1.vml"),
            ("comments", "../comments1.xml"),
            *(("hyperlink", target + OUTSIDE) for target in TARGETS),
        ],
        {"xl/comments1.xml": f"{SHEET_TYPE}.comments+xml"},
        book_extra="<definedNames><definedName name=\"Destino\">'Hoja 3'!$C$3:$D$4</definedName>"
        "</definedNames>",
        sheet_names=["Hoja1", "Hoja2", "Hoja 3"],
    )
