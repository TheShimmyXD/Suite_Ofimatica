"""El libro drawings.xlsx: imágenes, formas y cuadros de texto como los guarda Excel."""

from __future__ import annotations

import struct
import zlib

from tests.fixtures.theme import THEME_TYPE, theme_part
from tests.fixtures.xlsx_package import DOC_REL, DRAW, HEAD, Book, rels

DRAW_TYPE = "application/vnd.openxmlformats-officedocument.drawing+xml"
PIXEL = 9525
# Los gruesos de línea del tema de Office 2013, en EMU: 0,5, 1 y 1,5 puntos.
_LINE_WIDTHS = (6350, 12700, 19050)
_HIDDEN_COLUMN = 7

Corner = tuple[int, int, int, int]


def png(width: int, height: int, rows: list[bytes]) -> bytes:
    """Imagen RGB, sin comprimir para que no dependa de la versión de zlib."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    pixels = b"".join(b"\x00" + row for row in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(pixels, 0))
        + chunk(b"IEND", b"")
    )


def quarters() -> bytes:
    """120 x 80 píxeles con cada cuarto de un color: se nota si se gira, se voltea o se recorta."""
    red, green, blue, gold = b"\xc0\x39\x2b", b"\x27\xae\x60", b"\x2e\x75\xb6", b"\xf1\xc4\x0f"
    top, bottom = red * 60 + green * 60, blue * 60 + gold * 60
    return png(120, 80, [top] * 40 + [bottom] * 40)


def _corner(name: str, corner: Corner) -> str:
    """Columna, su desplazamiento, fila y el suyo. Desde 0 y en píxeles."""
    column, right, row, down = corner
    return (
        f"<xdr:{name}><xdr:col>{column}</xdr:col><xdr:colOff>{right * PIXEL}</xdr:colOff>"
        f"<xdr:row>{row}</xdr:row><xdr:rowOff>{down * PIXEL}</xdr:rowOff></xdr:{name}>"
    )


def two_cells(start: Corner, end: Corner, content: str) -> str:
    return (
        f"<xdr:twoCellAnchor>{_corner('from', start)}{_corner('to', end)}{content}"
        "<xdr:clientData/></xdr:twoCellAnchor>"
    )


def one_cell(start: Corner, width: int, height: int, content: str) -> str:
    return (
        f"<xdr:oneCellAnchor>{_corner('from', start)}"
        f'<xdr:ext cx="{width * PIXEL}" cy="{height * PIXEL}"/>{content}'
        "<xdr:clientData/></xdr:oneCellAnchor>"
    )


class _Shapes:
    """Escribe las formas y les va dando su número."""

    def __init__(self) -> None:
        self._last = 1

    def _name(self, extra: str = "") -> str:
        self._last += 1
        return f'<xdr:cNvPr id="{self._last}" name="Objeto {self._last}"{extra}/>'

    def picture(self, box: tuple[int, ...] = (), crop: str = "", turn: str = "") -> str:
        """box es izquierda, arriba, ancho y alto, en píxeles; solo cuenta dentro de un grupo."""
        return (
            f"<xdr:pic><xdr:nvPicPr>{self._name()}<xdr:cNvPicPr/></xdr:nvPicPr><xdr:blipFill>"
            f'<a:blip r:embed="rId1"/>{crop}<a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
            f"<xdr:spPr>{_place(box or (0, 0, 1, 1), turn)}{_geometry('rect')}</xdr:spPr></xdr:pic>"
        )

    def group(self, inside: tuple[int, ...], content: str) -> str:
        """inside es el rectángulo del grupo en las medidas de sus hijos."""
        left, top, width, height = (side * PIXEL for side in inside)
        return (
            f"<xdr:grpSp><xdr:nvGrpSpPr>{self._name()}<xdr:cNvGrpSpPr/></xdr:nvGrpSpPr>"
            f'<xdr:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{width}" cy="{height}"/>'
            f'<a:chOff x="{left}" y="{top}"/><a:chExt cx="{width}" cy="{height}"/></a:xfrm>'
            f"</xdr:grpSpPr>{content}</xdr:grpSp>"
        )

    def shape(
        self,
        kind: str,
        look: str = "",
        text: str = "",
        style: str = "",
        turn: str = "",
        hidden: bool = False,
    ) -> str:
        name = self._name(' hidden="1"' if hidden else "")
        return (
            f'<xdr:sp macro="" textlink=""><xdr:nvSpPr>{name}<xdr:cNvSpPr/></xdr:nvSpPr>'
            f"<xdr:spPr>{_place((0, 0, 1, 1), turn)}{_geometry(kind)}{look}</xdr:spPr>"
            f"{style}{text}</xdr:sp>"
        )


def _place(box: tuple[int, ...], turn: str = "") -> str:
    left, top, width, height = (side * PIXEL for side in box)
    return (
        f'<a:xfrm{turn}><a:off x="{left}" y="{top}"/><a:ext cx="{width}" cy="{height}"/></a:xfrm>'
    )


def _geometry(kind: str) -> str:
    return f'<a:prstGeom prst="{kind}"><a:avLst/></a:prstGeom>'


def _scheme(name: str, *steps: tuple[str, int]) -> str:
    inside = "".join(f'<a:{step} val="{value}"/>' for step, value in steps)
    return f'<a:schemeClr val="{name}">{inside}</a:schemeClr>'


def _solid(color: str) -> str:
    return f"<a:solidFill>{color}</a:solidFill>"


def _style(line: int, line_color: str, fill: int, fill_color: str, font_color: str) -> str:
    return (
        f'<xdr:style><a:lnRef idx="{line}">{line_color}</a:lnRef><a:fillRef idx="{fill}">'
        f'{fill_color}</a:fillRef><a:effectRef idx="0">{fill_color}</a:effectRef>'
        f'<a:fontRef idx="minor">{_scheme(font_color)}</a:fontRef></xdr:style>'
    )


def _run(text: str, attributes: str = "", inside: str = "") -> str:
    return f'<a:r><a:rPr lang="es-CO"{attributes}>{inside}</a:rPr><a:t>{text}</a:t></a:r>'


def _text(paragraphs: list[tuple[str, str]], body: str = "", fit: str = "") -> str:
    """Párrafos como (alineación, tramos). body son los atributos del cuadro."""
    lines = "".join(
        f"<a:p>{f'<a:pPr algn="{side}"/>' if side else ''}{runs}</a:p>" for side, runs in paragraphs
    )
    return f"<xdr:txBody><a:bodyPr{body}>{fit}</a:bodyPr><a:lstStyle/>{lines}</xdr:txBody>"


def _objects() -> list[str]:
    make = _Shapes()
    clip = ' vertOverflow="clip" horzOverflow="clip" rtlCol="0"'
    no_style = _style(0, _scheme("accent1"), 0, _scheme("accent1"), "tx1")
    office = _style(2, _scheme("accent1", ("shade", 50000)), 1, _scheme("accent1"), "lt1")
    line = '<a:ln w="28575">' + _solid(_scheme("accent5", ("lumMod", 75000))) + "</a:ln>"
    pale = _solid(_scheme("accent2", ("lumMod", 40000), ("lumOff", 60000)))
    gradient = (
        '<a:gradFill><a:gsLst><a:gs pos="0"><a:srgbClr val="FFFFFF"/></a:gs>'
        f'<a:gs pos="50000">{_scheme("accent6")}</a:gs><a:gs pos="100000">'
        '<a:srgbClr val="1F3864"/></a:gs></a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>'
    )
    crop = '<a:srcRect l="25000" t="10000" r="25000" b="10000"/>'
    title = [
        ("", _run("Título del cuadro", ' sz="1400" b="1"')),
        ("", _run("Una línea ", ' sz="1100"') + _run("con cursiva", ' sz="1100" i="1"')),
        ("ctr", _run("al centro", ' sz="900" u="sng"') + "<a:br/>" + _run("y otra", ' sz="1600"')),
    ]
    long_text = (
        "Un texto largo que no cabe en una sola línea y se parte en varias dentro del cuadro"
    )
    red = _solid('<a:srgbClr val="C00000"/>')
    glass = _solid('<a:srgbClr val="FF0000"><a:alpha val="40000"/></a:srgbClr>')
    pair = make.picture((100, 50, 120, 80)) + make.picture((240, 70, 60, 40))
    return [
        one_cell((1, 0, 1, 0), 120, 80, make.picture()),
        two_cells((3, 10, 1, 5), (5, 20, 5, 10), make.picture()),
        two_cells((8, 0, 1, 0), (10, 0, 5, 0), make.picture(crop=crop)),
        # El final cae en una columna oculta y se pasa de su ancho.
        two_cells((5, 40, 1, 0), (6, 50, 4, 0), make.picture()),
        two_cells((1, 5, 7, 5), (3, 30, 12, 0), make.group((100, 50, 200, 80), pair)),
        two_cells((4, 0, 7, 0), (5, 40, 13, 0), make.picture(turn=' rot="5400000"')),
        two_cells((8, 0, 7, 0), (9, 40, 11, 0), make.picture(turn=' rot="1800000" flipH="1"')),
        two_cells(
            (1, 0, 14, 0),
            (4, 0, 21, 0),
            make.shape("rect", _solid('<a:srgbClr val="FFF2CC"/>'), _text(title, clip), no_style),
        ),
        two_cells(
            (4, 20, 14, 0),
            (8, 0, 18, 0),
            make.shape(
                "roundRect",
                text=_text([("ctr", _run("Redondeado", ' sz="1100"'))], clip + ' anchor="ctr"'),
                style=office,
            ),
        ),
        two_cells(
            (8, 20, 14, 0),
            (11, 0, 19, 0),
            make.shape(
                "rect", pale + line, _text([("r", _run(long_text))], clip + ' anchor="b"'), no_style
            ),
        ),
        two_cells((4, 20, 19, 0), (6, 0, 23, 0), make.shape("ellipse", gradient, style=office)),
        two_cells((1, 0, 22, 0), (4, 0, 24, 10), make.shape("line", line, turn=' flipV="1"')),
        one_cell(
            (8, 20, 20, 0),
            150,
            25,
            make.shape(
                "rect",
                "<a:noFill/>",
                _text(
                    [("", _run("Sin partir, aunque se salga del cuadro", "", red))],
                    ' vertOverflow="overflow" horzOverflow="overflow" wrap="none"',
                    "<a:spAutoFit/>",
                ),
                no_style,
            ),
        ),
        two_cells(
            (5, 30, 20, 0), (8, 30, 24, 0), make.shape("rect", glass + "<a:ln><a:noFill/></a:ln>")
        ),
        two_cells((0, 0, 0, 0), (12, 0, 26, 0), make.shape("rect", glass, hidden=True)),
        two_cells(
            (1, 0, 25, 0),
            (3, 0, 28, 0),
            make.shape(
                "rect",
                pale,
                _text([("", "<a:r><a:t>Sin tamaño</a:t></a:r>")]),
                turn=' rot="600000"',
            ),
        ),
    ]


def drawn() -> Book:
    """Imágenes, grupo, formas y cuadros de texto, con una columna oculta y altos distintos."""
    content = (
        f'{HEAD}<xdr:wsDr xmlns:xdr="{DRAW}/spreadsheetDrawing" xmlns:a="{DRAW}/main"'
        f' xmlns:r="{DOC_REL}">{"".join(_objects())}</xdr:wsDr>'
    )
    rows = "".join(
        f'<row r="{row}"{' ht="30" customHeight="1"' if row == 4 else ""}>'
        f'<c r="A{row}"><v>{row}</v></c><c r="L{row}"><v>{row}</v></c></row>'
        for row in range(1, 25)
    )
    hidden = f'<col min="{_HIDDEN_COLUMN}" max="{_HIDDEN_COLUMN}" width="9.14" hidden="1"/>'
    sheet = (
        '<sheetFormatPr defaultRowHeight="15"/><cols>'
        f'<col min="1" max="1" width="6.7109375" customWidth="1"/>{hidden}</cols>'
        f'<sheetData>{rows}</sheetData><drawing r:id="rId1"/>'
    )
    return Book(
        [sheet],
        {
            "xl/drawings/drawing1.xml": content,
            "xl/drawings/_rels/drawing1.xml.rels": rels([("image", "../media/image1.png")]),
            "xl/media/image1.png": quarters(),
            "xl/theme/theme1.xml": theme_part(_LINE_WIDTHS),
        },
        [("drawing", "../drawings/drawing1.xml")],
        {"xl/drawings/drawing1.xml": DRAW_TYPE, "xl/theme/theme1.xml": THEME_TYPE},
        [("theme", "theme/theme1.xml")],
    )
