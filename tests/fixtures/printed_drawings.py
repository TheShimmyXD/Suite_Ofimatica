"""El libro printed_drawings.xlsx: una hoja por regla de cómo se imprimen los dibujos."""

from __future__ import annotations

import io
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass

from tests.fixtures.drawn_book import DRAW_TYPE, PIXEL, Corner, one_cell, two_cells
from tests.fixtures.xlsx_package import DOC_REL, DRAW, HEAD, Book, rels

# Un color por dibujo, para reconocerlo en el PDF.
COLORS = ("FF0000", "00B050", "0070C0")
_HEADINGS = '<printOptions headings="1"/>'


@dataclass(frozen=True, slots=True)
class DrawnSheet:
    """
    drawings son (comienzo, final) con esquinas, o (comienzo, ancho, alto) en píxeles. outline es el
    grosor en puntos y turn, los grados. Con shows_headings, los números impresos dicen hasta dónde
    llega lo usado.
    """

    drawings: Sequence[tuple]
    outline: float = 0
    turn: float = 0
    shows_headings: bool = False
    options: str = ""
    setup: str = ""
    # Filas con texto en la columna A.
    rows: int = 1
    titles: str = ""
    client: str = "<xdr:clientData/>"


_BOX: tuple[Corner, Corner] = ((1, 0, 1, 0), (4, 0, 9, 0))
SHEETS: dict[str, DrawnSheet] = {
    # Las esquinas: columna, píxeles, fila, píxeles, desde 0. _BOX es B2:D9 exacto.
    "used_exact": DrawnSheet([_BOX], shows_headings=True),
    "used_past": DrawnSheet([((1, 0, 1, 0), (4, 1, 9, 1))], shows_headings=True),
    "used_outline": DrawnSheet([_BOX], outline=6, shows_headings=True),
    "used_turned": DrawnSheet([_BOX], turn=30, shows_headings=True),
    "used_one_cell": DrawnSheet([((1, 0, 1, 0), 192, 160)], shows_headings=True),
    "used_one_past": DrawnSheet([((1, 0, 1, 0), 193, 161)], shows_headings=True),
    "used_alone": DrawnSheet([((3, 0, 4, 0), (6, 10, 9, 10))], shows_headings=True, rows=0),
    "place": DrawnSheet([((1, 10, 1, 5), (4, 20, 9, 10)), ((6, 0, 1, 0), 120, 80)], outline=1),
    "place_half": DrawnSheet(
        [((1, 10, 1, 5), (4, 20, 9, 10)), ((6, 0, 1, 0), 120, 80)], outline=1, setup=' scale="50"'
    ),
    "place_double": DrawnSheet(
        [((1, 10, 1, 5), (3, 20, 9, 10)), ((1, 0, 12, 0), 120, 80)], outline=1, setup=' scale="200"'
    ),
    "place_centered": DrawnSheet(
        [((1, 10, 1, 5), (4, 20, 9, 10))],
        outline=1,
        options='<printOptions horizontalCentered="1" verticalCentered="1"/>',
    ),
    "place_headings": DrawnSheet([((0, 0, 0, 0), (4, 20, 9, 10))], outline=1, shows_headings=True),
    "corner": DrawnSheet([((0, 0, 0, 0), (4, 0, 9, 0))], outline=6),
    "titles": DrawnSheet([((1, 0, 0, 0), (3, 0, 1, 10))], rows=100, titles="$1:$2"),
    "cut": DrawnSheet([((1, 0, 39, 0), (3, 0, 59, 0))], outline=6, rows=80),
    "not_printed": DrawnSheet(
        [_BOX], rows=3, client='<xdr:clientData fPrintsWithSheet="0"/>', shows_headings=True
    ),
    "black": DrawnSheet([_BOX], outline=1, setup=' blackAndWhite="1"'),
    "draft": DrawnSheet([_BOX], outline=1, setup=' draft="1"'),
}


def printed_drawings() -> Book:
    sheets, parts, types = [], {}, {}
    for number, sheet in enumerate(SHEETS.values(), 1):
        sheets.append(_body(sheet))
        parts[f"xl/drawings/drawing{number}.xml"] = _drawing(sheet)
        types[f"xl/drawings/drawing{number}.xml"] = DRAW_TYPE
        parts[f"xl/worksheets/_rels/sheet{number}.xml.rels"] = rels(
            [("drawing", f"../drawings/drawing{number}.xml")]
        )
    names = "".join(
        f'<definedName name="_xlnm.Print_Titles" localSheetId="{index}">{name}!{sheet.titles}'
        "</definedName>"
        for index, (name, sheet) in enumerate(SHEETS.items())
        if sheet.titles
    )
    return Book(
        sheets,
        parts,
        types=types,
        book_extra=f"<definedNames>{names}</definedNames>",
        sheet_names=list(SHEETS),
    )


def at_scale(raw: bytes, scale: int) -> bytes:
    """El mismo libro con la primera hoja a esa escala, en papel carta y con los márgenes de Excel."""
    target = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(target, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "xl/worksheets/sheet1.xml":
                data = data.replace(b"</worksheet>", _setup(f' scale="{scale}"').encode())
                data += b"</worksheet>"
            new.writestr(name, data)
    return target.getvalue()


def _setup(attributes: str) -> str:
    return (
        '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
        f'<pageSetup paperSize="1"{attributes} orientation="portrait"/>'
    )


def _body(sheet: DrawnSheet) -> str:
    rows = "".join(
        f'<row r="{row}"><c r="A{row}" t="inlineStr"><is><t>A{row}</t></is></c></row>'
        for row in range(1, sheet.rows + 1)
    )
    return (
        '<sheetFormatPr baseColWidth="10" defaultColWidth="9.140625" defaultRowHeight="15"/>'
        f"<sheetData>{rows}</sheetData>{_HEADINGS if sheet.shows_headings else sheet.options}"
        f'{_setup(sheet.setup)}<drawing r:id="rId1"/>'
    )


def _drawing(sheet: DrawnSheet) -> str:
    anchors = []
    for number, place in enumerate(sheet.drawings, 1):
        content = _shape(sheet, number)
        if len(place) == 2:
            anchors.append(two_cells(*place, content))
        else:
            anchors.append(one_cell(*place, content))
    inside = "".join(anchors).replace("<xdr:clientData/>", sheet.client)
    return (
        f'{HEAD}<xdr:wsDr xmlns:xdr="{DRAW}/spreadsheetDrawing" xmlns:a="{DRAW}/main"'
        f' xmlns:r="{DOC_REL}">{inside}</xdr:wsDr>'
    )


def _shape(sheet: DrawnSheet, number: int) -> str:
    turn = f' rot="{round(sheet.turn * 60000)}"' if sheet.turn else ""
    line = (
        f'<a:ln w="{round(sheet.outline * 12700)}"><a:solidFill><a:srgbClr val="7030A0"/>'
        "</a:solidFill></a:ln>"
        if sheet.outline
        else "<a:ln><a:noFill/></a:ln>"
    )
    return (
        '<xdr:sp macro="" textlink=""><xdr:nvSpPr>'
        f'<xdr:cNvPr id="{number + 1}" name="Forma {number}"/><xdr:cNvSpPr/></xdr:nvSpPr>'
        f'<xdr:spPr><a:xfrm{turn}><a:off x="0" y="0"/><a:ext cx="{PIXEL}" cy="{PIXEL}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:solidFill><a:srgbClr val="{COLORS[number - 1]}"/></a:solidFill>{line}</xdr:spPr>'
        "</xdr:sp>"
    )
