"""Genera los libros de prueba de tests/fixtures/xlsx/, uno por característica.

El XML se escribe a mano (ECMA-376) y no con openpyxl, que no sabe crear formas, extensiones
x14 ni ActiveX. Todo el texto es inventado y los libros no llevan autor ni docProps.

Uso, desde la raíz del proyecto: .venv/bin/python -m tests.fixtures.build_xlsx
"""

from __future__ import annotations

import struct
import uuid

from paths import FIXTURES_DIR
from tests.fixtures.annotated_book import annotated
from tests.fixtures.charted_book import charted
from tests.fixtures.copying_book import copying
from tests.fixtures.drawn_book import drawn, png
from tests.fixtures.formatted_book import formatted
from tests.fixtures.helping_book import helping
from tests.fixtures.printed_book import printed
from tests.fixtures.printed_drawings import printed_drawings
from tests.fixtures.protected_book import protected
from tests.fixtures.reading_book import reading
from tests.fixtures.ruled_book import ruled
from tests.fixtures.sheets_book import sheets
from tests.fixtures.sized_book import sized
from tests.fixtures.sorting_book import sorting
from tests.fixtures.structured_book import structured, tabled
from tests.fixtures.styled_book import styled
from tests.fixtures.validated_book import validated
from tests.fixtures.xlsx_package import (
    DOC_REL,
    DRAW,
    HEAD,
    MAIN,
    SHEET_TYPE,
    Book,
    build_parts,
    rels,
    write_book,
)

XM = "http://schemas.microsoft.com/office/excel/2006/main"
DRAW_TYPE = "application/vnd.openxmlformats-officedocument.drawing"
CONTROL_REL = "http://schemas.microsoft.com/office/2006/relationships/activeXControlBinary"
# Clase del botón de Microsoft Forms.
BUTTON_CLASS = "{D7053240-CE69-11CD-A777-00DD01143C57}"


# -- Piezas sueltas --------------------------------------------


def number_rows(values: list[int]) -> str:
    """Columna A con números, uno por fila."""
    rows = "".join(
        f'<row r="{i}"><c r="A{i}"><v>{v}</v></c></row>' for i, v in enumerate(values, 1)
    )
    return f"<sheetData>{rows}</sheetData>"


def small_png() -> bytes:
    """Imagen de 8 x 8 píxeles de un color."""
    return png(8, 8, [b"\x2e\x75\xb6" * 8] * 8)


def empty_emf() -> bytes:
    """Metarchivo sin dibujo: cabecera y fin (MS-EMF). Excel pinta el control por su cuenta."""
    end = struct.pack("<IIIII", 14, 20, 0, 0, 20)
    total = 88 + len(end)
    header = struct.pack("<II8i", 1, 88, 0, 0, 95, 31, 0, 0, 2540, 846)
    header += struct.pack(
        "<4sIIIHHIIIiiii", b" EMF", 0x10000, total, 2, 1, 0, 0, 0, 0, 1920, 1080, 508, 286
    )
    return header + end


def button_binary() -> bytes:
    """Estado de un CommandButton (MS-OFORMS 2.2.1): solo texto y tamaño."""
    caption = b"Boton"
    has_caption, has_size = 1 << 3, 1 << 5
    # El bit alto de la longitud dice que el texto va a un byte por letra.
    body = struct.pack("<II", has_caption | has_size, 0x80000000 | len(caption))
    body += caption.ljust(8, b"\x00") + struct.pack("<ii", 2540, 846)
    text_props = struct.pack("<BBHI", 0, 2, 4, 0)
    return (
        uuid.UUID(BUTTON_CLASS).bytes_le + struct.pack("<BBH", 0, 2, len(body)) + body + text_props
    )


def drawing(content: str) -> str:
    """Dibujo con un solo objeto anclado de B2 a E8."""
    return (
        f'{HEAD}<xdr:wsDr xmlns:xdr="{DRAW}/spreadsheetDrawing" xmlns:a="{DRAW}/main"'
        f' xmlns:r="{DOC_REL}"><xdr:twoCellAnchor>'
        "<xdr:from><xdr:col>1</xdr:col><xdr:colOff>0</xdr:colOff>"
        "<xdr:row>1</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>"
        "<xdr:to><xdr:col>4</xdr:col><xdr:colOff>0</xdr:colOff>"
        "<xdr:row>7</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>"
        f"{content}<xdr:clientData/></xdr:twoCellAnchor></xdr:wsDr>"
    )


def vml(shape_id: int, style: str, inner: str, extra: str = "") -> str:
    """Dibujo VML con una forma: así guarda Excel las notas y la vista de los controles."""
    return (
        '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:'
        'office" xmlns:x="urn:schemas-microsoft-com:office:excel">'
        '<o:shapelayout v:ext="edit"><o:idmap v:ext="edit" data="1"/></o:shapelayout>'
        f'<v:shape id="_x0000_s{shape_id}" style="{style}" {extra}>{inner}</v:shape></xml>'
    )


# -- Un libro por característica -------------------------------


def cells() -> Book:
    """Textos compartidos, fecha, combinadas, anchos, paneles fijos y fórmula compartida."""
    body = (
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2"'
        ' activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
        '<cols><col min="1" max="1" width="24" customWidth="1"/></cols><sheetData>'
        '<row r="1" ht="24" customHeight="1"><c r="A1" s="1" t="s"><v>0</v></c>'
        '<c r="B1" s="1"/></row>'
        '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>2</v></c>'
        '<c r="C2"><f t="shared" ref="C2:C3" si="0">B2*2</f><v>4</v></c></row>'
        '<row r="3"><c r="A3" t="s"><v>2</v></c><c r="B3"><v>3.5</v></c>'
        '<c r="C3"><f t="shared" si="0"/><v>7</v></c></row>'
        '<row r="4"><c r="A4" s="2"><v>46023</v></c><c r="B4"><f>SUM(B2:B3)</f><v>5.5</v></c>'
        '<c r="C4" t="b"><v>1</v></c></row></sheetData>'
        '<mergeCells count="1"><mergeCell ref="A1:B1"/></mergeCells>'
    )
    strings = (
        f'{HEAD}<sst xmlns="{MAIN}" count="3" uniqueCount="3"><si><t>Inventario</t></si>'
        '<si><t xml:space="preserve"> café </t></si>'
        "<si><r><t>azúcar </t></r><r><rPr><b/></rPr><t>morena</t></r></si></sst>"
    )
    return Book(
        [body],
        {"xl/sharedStrings.xml": strings},
        types={"xl/sharedStrings.xml": f"{SHEET_TYPE}.sharedStrings+xml"},
    )


def with_drawing(content: str, more: dict[str, str | bytes], links: list[tuple[str, str]]) -> Book:
    """Libro cuya hoja solo tiene números y un dibujo."""
    parts: dict[str, str | bytes] = {"xl/drawings/drawing1.xml": drawing(content), **more}
    if links:
        parts["xl/drawings/_rels/drawing1.xml.rels"] = rels(links)
    return Book(
        [number_rows([1, 2, 3]) + '<drawing r:id="rId1"/>'],
        parts,
        [("drawing", "../drawings/drawing1.xml")],
        {"xl/drawings/drawing1.xml": f"{DRAW_TYPE}+xml"},
    )


def shapes() -> Book:
    """Rectángulo con texto."""
    return with_drawing(
        '<xdr:sp macro="" textlink=""><xdr:nvSpPr><xdr:cNvPr id="2" name="Cuadro 1"/>'
        '<xdr:cNvSpPr txBox="1"/></xdr:nvSpPr><xdr:spPr><a:prstGeom prst="rect"><a:avLst/>'
        '</a:prstGeom><a:solidFill><a:srgbClr val="FFF2CC"/></a:solidFill></xdr:spPr>'
        "<xdr:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>Texto de ejemplo</a:t></a:r></a:p>"
        "</xdr:txBody></xdr:sp>",
        {},
        [],
    )


def images() -> Book:
    """Imagen PNG anclada."""
    return with_drawing(
        '<xdr:pic><xdr:nvPicPr><xdr:cNvPr id="2" name="Imagen 1"/><xdr:cNvPicPr/></xdr:nvPicPr>'
        '<xdr:blipFill><a:blip r:embed="rId1"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>'
        '<xdr:spPr><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic>',
        {"xl/media/image1.png": small_png()},
        [("image", "../media/image1.png")],
    )


def charts() -> Book:
    """Gráfico de barras sobre A1:A3."""
    axis = (
        '<c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/>'
        '<c:axPos val="{pos}"/><c:crossAx val="{cross}"/>'
    )
    chart = (
        f'{HEAD}<c:chartSpace xmlns:c="{DRAW}/chart" xmlns:a="{DRAW}/main"><c:chart><c:plotArea>'
        '<c:layout/><c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:ser>'
        '<c:idx val="0"/><c:order val="0"/><c:val><c:numRef><c:f>Hoja1!$A$1:$A$3</c:f></c:numRef>'
        '</c:val></c:ser><c:axId val="101"/><c:axId val="102"/></c:barChart>'
        f'<c:catAx><c:axId val="101"/>{axis.format(pos="b", cross=102)}</c:catAx>'
        f'<c:valAx><c:axId val="102"/>{axis.format(pos="l", cross=101)}</c:valAx>'
        "</c:plotArea></c:chart></c:chartSpace>"
    )
    book = with_drawing(
        '<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="2" name="Grafico 1"/>'
        '<xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="0" cy="0"/></xdr:xfrm><a:graphic><a:graphicData uri="{DRAW}/chart">'
        f'<c:chart xmlns:c="{DRAW}/chart" r:id="rId1"/></a:graphicData></a:graphic>'
        "</xdr:graphicFrame>",
        {"xl/charts/chart1.xml": chart},
        [("chart", "../charts/chart1.xml")],
    )
    book.types["xl/charts/chart1.xml"] = f"{DRAW_TYPE}ml.chart+xml"
    return book


def conditional_formats() -> Book:
    """Una regla normal y una barra de datos de la extensión x14."""
    rule_id = "{00000000-0000-4000-8000-000000000001}"
    body = (
        number_rows([5, 15, 25]) + '<conditionalFormatting sqref="A1:A3"><cfRule type="cellIs"'
        ' dxfId="0" priority="1" operator="greaterThan"><formula>10</formula></cfRule>'
        "</conditionalFormatting>"
        f'<extLst><ext uri="{{78C0D931-6437-407d-A8EE-F0AAD7539E65}}">'
        f'<x14:conditionalFormattings><x14:conditionalFormatting xmlns:xm="{XM}">'
        f'<x14:cfRule type="dataBar" priority="2" id="{rule_id}">'
        '<x14:dataBar minLength="0" maxLength="100"><x14:cfvo type="autoMin"/>'
        '<x14:cfvo type="autoMax"/><x14:fillColor rgb="FF638EC6"/>'
        '<x14:negativeFillColor rgb="FFFF0000"/><x14:axisColor rgb="FF000000"/></x14:dataBar>'
        "</x14:cfRule><xm:sqref>A1:A3</xm:sqref></x14:conditionalFormatting>"
        "</x14:conditionalFormattings></ext></extLst>"
    )
    return Book([body])


def validations() -> Book:
    """Una lista escrita en la regla y otra de la extensión x14, que apunta a otra hoja."""
    body = (
        number_rows([1]) + '<dataValidations count="1"><dataValidation type="list"'
        ' allowBlank="1" showErrorMessage="1" sqref="B1"><formula1>"uno,dos,tres"</formula1>'
        '</dataValidation></dataValidations><extLst><ext uri="{CCE6A557-97BC-4b89-ADB6-D9C93CAAB3DF}">'
        f'<x14:dataValidations xmlns:xm="{XM}" count="1"><x14:dataValidation type="list"'
        ' allowBlank="1" showErrorMessage="1"><x14:formula1><xm:f>Hoja2!$A$1:$A$3</xm:f>'
        "</x14:formula1><xm:sqref>C1</xm:sqref></x14:dataValidation></x14:dataValidations>"
        "</ext></extLst>"
    )
    return Book([body, number_rows([10, 20, 30])])


def comments() -> Book:
    """Nota en A1."""
    notes = (
        f'{HEAD}<comments xmlns="{MAIN}"><authors><author>Prueba</author></authors><commentList>'
        '<comment ref="A1" authorId="0"><text><r><t>Nota de ejemplo</t></r></text></comment>'
        "</commentList></comments>"
    )
    box = vml(
        1025,
        "position:absolute;margin-left:60pt;margin-top:2pt;width:108pt;height:60pt;visibility:hidden",
        '<v:textbox/><x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/>'
        "<x:Anchor>1, 15, 0, 2, 3, 15, 4, 2</x:Anchor><x:AutoFill>False</x:AutoFill>"
        "<x:Row>0</x:Row><x:Column>0</x:Column></x:ClientData>",
        'fillcolor="#ffffe1" o:insetmode="auto"',
    )
    return Book(
        [number_rows([1]) + '<legacyDrawing r:id="rId1"/>'],
        {"xl/comments1.xml": notes, "xl/drawings/vmlDrawing1.vml": box},
        [("vmlDrawing", "../drawings/vmlDrawing1.vml"), ("comments", "../comments1.xml")],
        {"xl/comments1.xml": f"{SHEET_TYPE}.comments+xml"},
    )


def activex() -> Book:
    """Botón ActiveX sin macro."""
    control = '<control shapeId="1025" r:id="rId2" name="Boton1"{end}'
    anchor = (
        '<anchor moveWithCells="1"><from><xdr:col>1</xdr:col><xdr:colOff>0</xdr:colOff>'
        "<xdr:row>1</xdr:row><xdr:rowOff>0</xdr:rowOff></from><to><xdr:col>3</xdr:col>"
        "<xdr:colOff>0</xdr:colOff><xdr:row>3</xdr:row><xdr:rowOff>0</xdr:rowOff></to></anchor>"
    )
    body = (
        number_rows([1]) + '<legacyDrawing r:id="rId1"/><mc:AlternateContent>'
        '<mc:Choice Requires="x14"><controls><mc:AlternateContent><mc:Choice Requires="x14">'
        + control.format(end=">")
        + f'<controlPr defaultSize="0" autoLine="0" r:id="rId3">{anchor}</controlPr></control>'
        + "</mc:Choice><mc:Fallback>"
        + control.format(end="/>")
        + "</mc:Fallback></mc:AlternateContent></controls></mc:Choice></mc:AlternateContent>"
    )
    view = vml(
        1025,
        "position:absolute;margin-left:48pt;margin-top:15pt;width:96pt;height:30pt",
        '<v:imagedata o:relid="rId1" o:title=""/><x:ClientData ObjectType="Pict">'
        "<x:Anchor>1, 0, 1, 0, 3, 0, 3, 0</x:Anchor><x:CF>Pict</x:CF><x:AutoPict/><x:MapOCX/>"
        "</x:ClientData>",
    )
    ocx = (
        f'{HEAD}<ax:ocx ax:classid="{BUTTON_CLASS}" ax:persistence="persistStreamInit"'
        f' r:id="rId1" xmlns:ax="http://schemas.microsoft.com/office/2006/activeX"'
        f' xmlns:r="{DOC_REL}"/>'
    )
    return Book(
        [body],
        {
            "xl/drawings/vmlDrawing1.vml": view,
            "xl/drawings/_rels/vmlDrawing1.vml.rels": rels([("image", "../media/image1.emf")]),
            "xl/media/image1.emf": empty_emf(),
            "xl/activeX/activeX1.xml": ocx,
            "xl/activeX/_rels/activeX1.xml.rels": rels([(CONTROL_REL, "activeX1.bin")]),
            "xl/activeX/activeX1.bin": button_binary(),
        },
        [
            ("vmlDrawing", "../drawings/vmlDrawing1.vml"),
            ("control", "../activeX/activeX1.xml"),
            ("image", "../media/image1.emf"),
        ],
        {
            "xl/activeX/activeX1.xml": "application/vnd.ms-office.activeX+xml",
            "xl/activeX/activeX1.bin": "application/vnd.ms-office.activeX",
        },
    )


def formulas() -> Book:
    """Referencias a otra hoja, a nombres, a una tabla y a otro libro; compartidas y matriz."""

    def row(number: int, *cells: str) -> str:
        return f'<row r="{number}">{"".join(cells)}</row>'

    def value(ref: str, number: int, formula: str = "") -> str:
        return f'<c r="{ref}">{formula}<v>{number}</v></c>'

    def text(ref: str, content: str) -> str:
        return f'<c r="{ref}" t="inlineStr"><is><t>{content}</t></is></c>'

    # CUBEVALUE pide una conexión que el libro ya no tiene: queda su último valor.
    cube = "CUBEVALUE(&quot;Datos&quot;,A1)"
    body = "".join(
        [
            "<sheetData>",
            row(
                1,
                value("A1", 1),
                value("B1", 6, "<f>SUM(A1:A3)</f>"),
                value("C1", 2, '<f t="shared" ref="C1:C3" si="0">A1*2</f>'),
                value("D1", 10, '<f t="array" ref="D1:D3">A1:A3*10</f>'),
                text("E1", "Nombre"),
                text("F1", "Valor"),
                value("G1", 5, f'<f t="shared" ref="G1:G2" si="1">{cube}</f>'),
            ),
            row(
                2,
                value("A2", 2),
                value("B2", 101, "<f>Hoja2!A1+1</f>"),
                value("C2", 4, '<f t="shared" si="0"/>'),
                value("D2", 20),
                text("E2", "uno"),
                value("F2", 10),
                value("G2", 6, '<f t="shared" si="1"/>'),
            ),
            row(
                3,
                value("A3", 3),
                value("B3", 12, "<f>SUM(Rango)*Factor</f>"),
                value("C3", 6, '<f t="shared" si="0"/>'),
                value("D3", 30),
                text("E3", "dos"),
                value("F3", 20),
                value("G3", 11, "<f>G1+G2</f>"),
            ),
            row(4, value("B4", 30, "<f>SUM(Ventas[Valor])</f>")),
            row(5, value("B5", 14, "<f>[1]Hoja1!$A$1*2</f>")),
            row(6, value("B6", 7, "<f>IFERROR(Externo,0)</f>")),
            row(7, value("B7", 21, "<f>B5+B6</f>")),
            row(8, value("B8", 9, "<f>IFERROR(Cubo,0)</f>")),
            row(9, value("B9", 18, "<f>B8*2</f>")),
            '</sheetData><tableParts count="1"><tablePart r:id="rId1"/></tableParts>',
        ]
    )
    table = (
        f'{HEAD}<table xmlns="{MAIN}" id="1" name="Ventas" displayName="Ventas" ref="E1:F3"'
        ' totalsRowShown="0"><autoFilter ref="E1:F3"/><tableColumns count="2">'
        '<tableColumn id="1" name="Nombre"/><tableColumn id="2" name="Valor"/></tableColumns>'
        "</table>"
    )
    other = (
        f'{HEAD}<externalLink xmlns="{MAIN}"><externalBook xmlns:r="{DOC_REL}" r:id="rId1">'
        '<sheetNames><sheetName val="Hoja1"/></sheetNames><sheetDataSet><sheetData sheetId="0">'
        '<row r="1"><cell r="A1"><v>7</v></cell></row></sheetData></sheetDataSet>'
        "</externalBook></externalLink>"
    )
    return Book(
        [body, number_rows([100])],
        {
            "xl/tables/table1.xml": table,
            "xl/externalLinks/externalLink1.xml": other,
            "xl/externalLinks/_rels/externalLink1.xml.rels": rels(
                [("externalLinkPath", "otro.xlsx")]
            ).replace("/></", ' TargetMode="External"/></'),
        },
        [("table", "../tables/table1.xml")],
        book_rels=[("externalLink", "externalLinks/externalLink1.xml")],
        book_extra='<externalReferences><externalReference r:id="rId4"/></externalReferences>'
        '<definedNames><definedName name="Cubo">CUBEVALUE("Datos",1)</definedName>'
        '<definedName name="Externo">[1]Hoja1!$A$1</definedName>'
        '<definedName name="Factor">2</definedName>'
        '<definedName name="Rango">Hoja1!$A$1:$A$3</definedName></definedNames>',
        types={
            "xl/tables/table1.xml": f"{SHEET_TYPE}.table+xml",
            "xl/externalLinks/externalLink1.xml": f"{SHEET_TYPE}.externalLink+xml",
        },
    )


BOOKS = {
    "cells": cells,
    "shapes": shapes,
    "images": images,
    "charts": charts,
    "conditional_formats": conditional_formats,
    "validations": validations,
    "comments": comments,
    "activex": activex,
    "formulas": formulas,
    "styles": styled,
    "formats": formatted,
    "drawings": drawn,
    "structure": structured,
    "table": tabled,
    "reading": reading,
    "helping": helping,
    "sheets": sheets,
    "copying": copying,
    "rules": ruled,
    "notes": annotated,
    "sizes": sized,
    "protected": protected,
    "sorting": sorting,
    "validated": validated,
    "printing": printed,
    "printed_drawings": printed_drawings,
}


def main() -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    for name, make in BOOKS.items():
        write_book(FIXTURES_DIR / f"{name}.xlsx", build_parts(make()))
    write_book(FIXTURES_DIR / "charted.xlsx", charted())


if __name__ == "__main__":
    main()
