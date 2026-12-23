"""Libro con todo lo que se corre al insertar o borrar filas, columnas y hojas."""

from __future__ import annotations

from tests.fixtures.xlsx_package import DOC_REL, DRAW, HEAD, MAIN, SHEET_TYPE, X14, Book, rels

XM = "http://schemas.microsoft.com/office/excel/2006/main"
DRAWING_TYPE = "application/vnd.openxmlformats-officedocument.drawing"

# Lo que Hoja2 calcula de Hoja1: una forma de referencia por fórmula.
REFERENCES = (
    "Hoja1!B5",
    "Hoja1!$B$5+Hoja1!B$7+Hoja1!$B8",
    "SUM(Hoja1!B4:B9)",
    "SUM(Hoja1!$B$4:$B$9)",
    "SUM(Hoja1!B4:D9)",
    "SUM(Hoja1!B5:D5)",
    "SUM(Hoja1!B5:B7)",
    "SUM(Hoja1!C:C)",
    "SUM(Hoja1!$B:$D)",
    "SUM(Hoja1!5:5)",
    "SUM(Hoja1!$4:$9)",
    "SUM(Hoja1!B5:B1048576)",
    "SUM(Hoja1!B1:B1048576)",
    "SUM(Hoja1!B4:XFD4)",
    "SUM(Hoja1!B4,Hoja1!B6:B7,Hoja1!C9)",
    "SUM((Hoja1!B4:B6,Hoja1!C8:C9))",
    "SUM(Hoja1:Hoja3!B5)",
    "SUM(Hoja1:Hoja2!C4:C9)",
    '"Hoja1!B5"&amp;Hoja1!B5',
    'INDIRECT("Hoja1!B5")',
    "ROW(Hoja1!B5)+COLUMN(Hoja1!C5)",
    "SUM(OFFSET(Hoja1!B5,1,0))",
    "SUM(Hoja1!B5:INDEX(Hoja1!B:B,8))",
    "SUM(Hoja1!B:B Hoja1!6:6)",
    "Hoja1!A1048576",
    "Hoja1!XFD1",
    "Total+Celda",
    "SUM(Titulos)",
    "Formula*Constante",
    "SUM(D5,Hoja2!D6)",
    "SUM(Tabla1[Monto])",
    "IF(Hoja1!B4&gt;1,Hoja1!C4,Hoja3!C5)",
    "SUM(Hoja3!B4:B7)",
    "SUM('Hoja1'!C5:C6)",
    "Suelta",
)
# Fórmulas que están en la hoja que cambia, con celdas de arriba, de abajo y de sus lados.
LOCAL = (
    (11, "B", "SUM(B4:B9)"),
    (11, "C", "SUM(C4:C10)"),
    (11, "D", "SUM(D$4:D10)+$B$11"),
    (12, "B", "B11/COUNT(B4:B9)"),
    (12, "C", "SUM(B12,Hoja1!B5)"),
    (12, "D", "Hoja2!B5+B17"),
    (18, "B", "SUM(B4:D4)"),
    (18, "C", "SUM(B:B)-B18"),
    (18, "D", "SUM(4:9)"),
)
NAMES = (
    '<definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">Hoja1!$B$3:$D$9'
    "</definedName>"
    '<definedName name="_xlnm.Print_Area" localSheetId="0">Hoja1!$A$1:$E$20</definedName>'
    '<definedName name="_xlnm.Print_Titles" localSheetId="0">Hoja1!$A:$A,Hoja1!$3:$3</definedName>'
    '<definedName name="Celda">Hoja1!$C$7</definedName>'
    '<definedName name="Constante">3</definedName>'
    '<definedName name="Formula">SUM(Hoja1!$B$4:$B$9)*2</definedName>'
    '<definedName name="Local" localSheetId="0">Hoja1!$D$6</definedName>'
    '<definedName name="Relativo">Hoja1!B5</definedName>'
    '<definedName name="Suelta">Hoja1!$B$5</definedName>'
    '<definedName name="Titulos">Hoja1!$B$4:$B$5,Hoja1!$C$8</definedName>'
    '<definedName name="Total">SUM(Hoja1!$B$6:$C$6)</definedName>'
)
TOTALS = ' totalsRowCount="1"'
BAR_ID = "{00000000-0000-4000-8000-000000000002}"


def cell(ref: str, value: object = None, formula: str = "", style: int = 0) -> str:
    look = f' s="{style}"' if style else ""
    if formula:
        return f'<c r="{ref}"{look}><f>{formula}</f></c>'
    if isinstance(value, str):
        return f'<c r="{ref}"{look} t="inlineStr"><is><t>{value}</t></is></c>'
    return f'<c r="{ref}"{look}/>' if value is None else f'<c r="{ref}"{look}><v>{value}</v></c>'


def rows_xml(rows: dict[int, list[str]], formats: dict[int, str]) -> str:
    lines = (
        f'<row r="{row}" {formats.get(row, "")}>{"".join(rows.get(row, []))}</row>'
        for row in sorted({*rows, *formats})
    )
    return f"<sheetData>{''.join(lines)}</sheetData>"


def main_sheet() -> str:
    """Hoja1: la que cambia."""
    rows: dict[int, list[str]] = {1: [cell("A1", "Inventario", style=1)]}
    rows[3] = [cell(f"{c}3", text, style=1) for c, text in zip("BCD", "XYZ", strict=True)]
    for row in range(4, 10):
        shared = (
            '<f t="shared" ref="D4:D9" si="0">C4*2</f>' if row == 4 else '<f t="shared" si="0"/>'
        )
        rows[row] = [
            cell(f"A{row}", style=1),
            cell(f"B{row}", row * 10),
            cell(f"C{row}", row, style=2),
            f'<c r="D{row}">{shared}</c>',
        ]
    for row, column, formula in LOCAL:
        rows.setdefault(row, []).append(cell(f"{column}{row}", formula=formula))
    rows[14] = [cell("B14", "Bloque", style=1), cell("D14", 7)]
    rows[17] = [cell("B17", 5)]
    rows[22] = [
        '<c r="B22"><f t="array" ref="B22:B24">B4:B6*2</f><v>80</v></c>',
        '<c r="D22"><f t="array" ref="D22">SUM(B4:B9*C4:C9)</f><v>0</v></c>',
    ]
    rows[23], rows[24] = [cell("B23", 100)], [cell("B24", 120)]
    formats = {
        1: 'ht="24" customHeight="1"',
        6: 'ht="30" customHeight="1"',
        8: 'hidden="1"',
        10: 's="1" customFormat="1"',
    }
    bar = (
        '<conditionalFormatting sqref="D4:D9"><cfRule type="dataBar" priority="4"><dataBar>'
        '<cfvo type="min"/><cfvo type="max"/><color rgb="FF638EC6"/></dataBar><extLst>'
        f'<ext xmlns:x14="{X14}" uri="{{B025F937-C7B1-47D3-B67F-A62EFF666E3E}}"><x14:id>{BAR_ID}'
        "</x14:id></ext></extLst></cfRule></conditionalFormatting>"
    )
    return (
        '<sheetPr><tabColor rgb="FF00B050"/></sheetPr>'
        '<sheetViews><sheetView tabSelected="1" workbookViewId="0"><pane xSplit="1" ySplit="3"'
        ' topLeftCell="B4" activePane="bottomRight" state="frozen"/>'
        '<selection pane="topRight" activeCell="B1" sqref="B1"/>'
        '<selection pane="bottomLeft" activeCell="A4" sqref="A4"/>'
        '<selection pane="bottomRight" activeCell="C7" sqref="C7"/></sheetView></sheetViews>'
        '<sheetFormatPr defaultRowHeight="15"/><cols><col min="1" max="1" width="12" customWidth="1"/>'
        '<col min="2" max="4" width="15" customWidth="1"/>'
        '<col min="6" max="6" width="9.140625" style="1" hidden="1"/></cols>'
        + rows_xml(rows, formats)
        + '<autoFilter ref="B3:D9"/><sortState ref="B4:D9"><sortCondition ref="B4:B9"/></sortState>'
        '<mergeCells count="3"><mergeCell ref="A1:C1"/><mergeCell ref="B14:C16"/>'
        '<mergeCell ref="D14:D15"/></mergeCells>'
        '<conditionalFormatting sqref="B4:B9"><cfRule type="cellIs" dxfId="0" priority="1"'
        ' operator="greaterThan"><formula>$C$5*10</formula></cfRule></conditionalFormatting>'
        '<conditionalFormatting sqref="C4:C9 E4:E6"><cfRule type="expression" dxfId="0"'
        ' priority="2"><formula>$B4&gt;C5</formula></cfRule></conditionalFormatting>'
        '<conditionalFormatting sqref="B17"><cfRule type="duplicateValues" dxfId="0"'
        ' priority="3"/></conditionalFormatting>' + bar + '<dataValidations count="3">'
        '<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="E4:E9">'
        "<formula1>Hoja2!$H$1:$H$3</formula1></dataValidation>"
        '<dataValidation type="custom" allowBlank="1" showErrorMessage="1" sqref="C4:C9 C17">'
        "<formula1>B4&gt;$B$5</formula1></dataValidation>"
        '<dataValidation type="whole" allowBlank="1" showErrorMessage="1" sqref="B6">'
        "<formula1>B5</formula1><formula2>$B$9</formula2></dataValidation></dataValidations>"
        '<hyperlinks><hyperlink ref="B17" location="Hoja2!A1" display="ir"/>'
        '<hyperlink ref="D5:D6" r:id="rId4"/></hyperlinks>'
        '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
        '<rowBreaks count="2" manualBreakCount="2"><brk id="9" max="16383" man="1"/>'
        '<brk id="16" max="16383" man="1"/></rowBreaks>'
        '<colBreaks count="1" manualBreakCount="1"><brk id="3" max="1048575" man="1"/></colBreaks>'
        '<drawing r:id="rId1"/><legacyDrawing r:id="rId2"/>'
        '<extLst><ext uri="{78C0D931-6437-407d-A8EE-F0AAD7539E65}"><x14:conditionalFormattings>'
        f'<x14:conditionalFormatting xmlns:xm="{XM}"><x14:cfRule type="dataBar" id="{BAR_ID}">'
        '<x14:dataBar minLength="0" maxLength="100"><x14:cfvo type="num"><xm:f>$B$4</xm:f>'
        '</x14:cfvo><x14:cfvo type="autoMax"/><x14:negativeFillColor rgb="FFFF0000"/>'
        '<x14:axisColor rgb="FF000000"/></x14:dataBar></x14:cfRule><xm:sqref>D4:D9</xm:sqref>'
        "</x14:conditionalFormatting></x14:conditionalFormattings></ext></extLst>"
    )


def reference_sheet() -> str:
    """Hoja2: usa Hoja1 de todas las formas."""
    rows = {row: [cell(f"A{row}", formula=text)] for row, text in enumerate(REFERENCES, 1)}
    for row, text in enumerate(("uno", "dos", "tres"), 1):
        rows[row].append(cell(f"H{row}", text))
    rows[5].append(cell("D5", 11))
    rows[6].append(cell("D6", 13))
    return (
        rows_xml(rows, {})
        + '<conditionalFormatting sqref="A1:A5"><cfRule type="expression" dxfId="0" priority="1">'
        "<formula>A1&gt;Hoja1!$B$6</formula></cfRule></conditionalFormatting>"
        '<dataValidations count="1"><dataValidation type="list" allowBlank="1" sqref="C1">'
        "<formula1>Hoja1!$B$4:$B$9</formula1></dataValidation></dataValidations>"
        '<hyperlinks><hyperlink ref="C3" location="Hoja1!B5" display="ir"/></hyperlinks>'
    )


def table_sheet() -> str:
    """Hoja3: una tabla con totales y columna calculada, otra a su lado y otra debajo."""
    rows = {
        3: [
            cell(f"{c}3", t)
            for c, t in zip("BCDFG", ("Item", "Monto", "Doble", "K", "V"), strict=True)
        ],
        **{
            r: [
                cell(f"B{r}", r),
                cell(f"C{r}", r * 100),
                cell(f"D{r}", formula="Tabla1[[#This Row],[Monto]]*2"),
                *([cell(f"F{r}", r), cell(f"G{r}", r)] if r <= 5 else []),
            ]
            for r in range(4, 8)
        },
        8: [cell("B8", "Total"), cell("C8", formula="SUBTOTAL(109,Tabla1[Monto])"), cell("D8")],
        12: [cell("B12", "P"), cell("C12", "Q")],
        13: [cell("B13", 1), cell("C13", formula="Hoja1!B5*B13")],
        14: [cell("B14", 2), cell("C14", formula="Hoja1!B6*B14")],
    }
    return rows_xml(rows, {}) + (
        '<tableParts count="3"><tablePart r:id="rId1"/><tablePart r:id="rId2"/>'
        '<tablePart r:id="rId3"/></tableParts>'
    )


def table(number: int, area: str, columns: list[str], total: bool = False) -> str:
    """columns son las etiquetas <tableColumn>, sin su id."""
    filtered = area[:-1] + str(int(area[-1]) - 1) if total else area
    items = "".join(f'<tableColumn id="{i}" {c}' for i, c in enumerate(columns, 1))
    return (
        f'{HEAD}<table xmlns="{MAIN}" id="{number}" name="Tabla{number}" displayName="Tabla{number}"'
        f' ref="{area}"{TOTALS if total else ""}>'
        f'<autoFilter ref="{filtered}"/><tableColumns count="{len(columns)}">{items}</tableColumns>'
        '<tableStyleInfo name="TableStyleMedium2" showFirstColumn="0" showLastColumn="0"'
        ' showRowStripes="1" showColumnStripes="0"/></table>'
    )


def shape(number: int, text: str) -> str:
    return (
        f'<xdr:sp macro="" textlink="{text}"><xdr:nvSpPr><xdr:cNvPr id="{number}"'
        f' name="Forma {number}"/><xdr:cNvSpPr/></xdr:nvSpPr><xdr:spPr><a:xfrm><a:off x="0" y="0"/>'
        '<a:ext cx="600000" cy="400000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        "</xdr:spPr><xdr:txBody><a:bodyPr/><a:p><a:r><a:t>x</a:t></a:r></a:p></xdr:txBody></xdr:sp>"
    )


def point(tag: str, column: int, row: int) -> str:
    return (
        f"<xdr:{tag}><xdr:col>{column}</xdr:col><xdr:colOff>95250</xdr:colOff>"
        f"<xdr:row>{row}</xdr:row><xdr:rowOff>47625</xdr:rowOff></xdr:{tag}>"
    )


def drawing() -> str:
    """Una forma por cada manera de moverse con las celdas, y un gráfico."""
    anchors = "".join(
        f'<xdr:twoCellAnchor editAs="{kind}">{point("from", 9 + 3 * i, 4)}{point("to", 11 + 3 * i, 8)}'
        f"{shape(2 + i, 'Hoja1!$B$6' if i == 0 else '')}<xdr:clientData/></xdr:twoCellAnchor>"
        for i, kind in enumerate(("twoCell", "oneCell", "absolute"))
    )
    chart = (
        f'<xdr:twoCellAnchor>{point("from", 9, 12)}{point("to", 14, 20)}<xdr:graphicFrame macro="">'
        '<xdr:nvGraphicFramePr><xdr:cNvPr id="8" name="Grafico"/><xdr:cNvGraphicFramePr/>'
        '</xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
        f'<a:graphic><a:graphicData uri="{DRAW}/chart"><c:chart xmlns:c="{DRAW}/chart" r:id="rId1"/>'
        "</a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>"
    )
    single = (
        f'<xdr:oneCellAnchor>{point("from", 9, 6)}<xdr:ext cx="600000" cy="400000"/>'
        f"{shape(7, '')}<xdr:clientData/></xdr:oneCellAnchor>"
    )
    return (
        f'{HEAD}<xdr:wsDr xmlns:xdr="{DRAW}/spreadsheetDrawing" xmlns:a="{DRAW}/main"'
        f' xmlns:r="{DOC_REL}">{anchors}{single}{chart}</xdr:wsDr>'
    )


def chart() -> str:
    axis = (
        '<c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/>'
        '<c:axPos val="{pos}"/><c:crossAx val="{cross}"/>'
    )
    return (
        f'{HEAD}<c:chartSpace xmlns:c="{DRAW}/chart" xmlns:a="{DRAW}/main"><c:chart><c:plotArea>'
        '<c:layout/><c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:ser>'
        '<c:idx val="0"/><c:order val="0"/><c:tx><c:strRef><c:f>Hoja1!$B$3</c:f></c:strRef></c:tx>'
        "<c:cat><c:numRef><c:f>Hoja1!$C$4:$C$9</c:f></c:numRef></c:cat>"
        "<c:val><c:numRef><c:f>Hoja1!$B$4:$B$9</c:f></c:numRef></c:val></c:ser>"
        '<c:axId val="101"/><c:axId val="102"/></c:barChart>'
        f'<c:catAx><c:axId val="101"/>{axis.format(pos="b", cross=102)}</c:catAx>'
        f'<c:valAx><c:axId val="102"/>{axis.format(pos="l", cross=101)}</c:valAx>'
        "</c:plotArea></c:chart></c:chartSpace>"
    )


def notes() -> tuple[str, str]:
    """Las notas de Hoja1 y su dibujo: una dentro de los datos y otra más abajo."""
    spots = (("B6", 5, 1), ("D12", 11, 3))
    comments = "".join(
        f'<comment ref="{ref}" authorId="0"><text><r><t>Nota {ref}</t></r></text></comment>'
        for ref, _, _ in spots
    )
    shapes = "".join(
        f'<v:shape id="_x0000_s{1025 + i}" type="#_x0000_t202" style="position:absolute;margin-left:'
        '60pt;margin-top:2pt;width:108pt;height:60pt;visibility:hidden" fillcolor="#ffffe1"'
        ' o:insetmode="auto"><v:textbox/><x:ClientData ObjectType="Note"><x:MoveWithCells/>'
        f"<x:SizeWithCells/><x:Anchor>{column + 1}, 15, {row - 1}, 2, {column + 3}, 15, {row + 3}, 2"
        f"</x:Anchor><x:AutoFill>False</x:AutoFill><x:Row>{row}</x:Row><x:Column>{column}</x:Column>"
        "</x:ClientData></v:shape>"
        for i, (_, row, column) in enumerate(spots)
    )
    return (
        f'{HEAD}<comments xmlns="{MAIN}"><authors><author>Prueba</author></authors>'
        f"<commentList>{comments}</commentList></comments>",
        '<xml xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:'
        'office" xmlns:x="urn:schemas-microsoft-com:office:excel"><o:shapelayout v:ext="edit">'
        '<o:idmap v:ext="edit" data="1"/></o:shapelayout><v:shapetype id="_x0000_t202"'
        ' coordsize="21600,21600" o:spt="202" path="m,l,21600r21600,l21600,xe"><v:stroke'
        ' joinstyle="miter"/><v:path gradientshapeok="t" o:connecttype="rect"/></v:shapetype>'
        f"{shapes}</xml>",
    )


def structured() -> Book:
    """Tres hojas: la que cambia, la que la usa y las tablas."""
    comments, shapes = notes()
    tables = {
        1: table(
            1,
            "B3:D8",
            [
                'name="Item" totalsRowLabel="Total"/>',
                'name="Monto" totalsRowFunction="sum"/>',
                'name="Doble"><calculatedColumnFormula>Tabla1[[#This Row],[Monto]]*2'
                "</calculatedColumnFormula></tableColumn>",
            ],
            total=True,
        ),
        2: table(2, "F3:G5", ['name="K"/>', 'name="V"/>']),
        3: table(
            3,
            "B12:C14",
            [
                'name="P"/>',
                'name="Q"><calculatedColumnFormula>Hoja1!B5*B13</calculatedColumnFormula>'
                "</tableColumn>",
            ],
        ),
    }
    return Book(
        [main_sheet(), reference_sheet(), table_sheet()],
        {
            "xl/drawings/drawing1.xml": drawing(),
            "xl/drawings/_rels/drawing1.xml.rels": rels([("chart", "../charts/chart1.xml")]),
            "xl/charts/chart1.xml": chart(),
            "xl/comments1.xml": comments,
            "xl/drawings/vmlDrawing1.vml": shapes,
            "xl/worksheets/_rels/sheet3.xml.rels": rels(
                [("table", f"../tables/table{i}.xml") for i in tables]
            ),
            **{f"xl/tables/table{i}.xml": text for i, text in tables.items()},
        },
        [
            ("drawing", "../drawings/drawing1.xml"),
            ("vmlDrawing", "../drawings/vmlDrawing1.vml"),
            ("comments", "../comments1.xml"),
            ("hyperlink", '#enlace" TargetMode="External'),
        ],
        {
            "xl/drawings/drawing1.xml": f"{DRAWING_TYPE}+xml",
            "xl/charts/chart1.xml": f"{DRAWING_TYPE}ml.chart+xml",
            "xl/comments1.xml": f"{SHEET_TYPE}.comments+xml",
            **{f"xl/tables/table{i}.xml": f"{SHEET_TYPE}.table+xml" for i in tables},
        },
        book_extra=f"<definedNames>{NAMES}</definedNames>",
    )


# Lo que Hoja2 calcula de la tabla sola.
TABLE_REFERENCES = (
    "SUM(Tabla1[Monto])",
    "SUM(Tabla1[[Monto]:[Doble]])",
    "SUM(Tabla1[])",
    "SUM(Tabla1[#All])",
    "Tabla1[[#Totals],[Monto]]",
    "SUM(Hoja1!C4:C7)",
    "SUM(Hoja1!C3:C8)",
    "Hoja1!C5",
    'COUNTA(Tabla1[Item])&amp;"Tabla1[Item]"',
    "SUM(Tabla1[Doble])",
)


def tabled() -> Book:
    """Una sola tabla, con totales y columna calculada: con dos en la misma fila Excel no deja."""
    rows = {
        3: [cell("B3", "Item"), cell("C3", "Monto"), cell("D3", "Doble")],
        **{
            row: [
                cell(f"A{row}", formula=f"C{row}+1"),
                cell(f"B{row}", row),
                cell(f"C{row}", row * 100, style=1),
                cell(f"D{row}", formula="Tabla1[[#This Row],[Monto]]*2"),
                cell(f"F{row}", formula=f"SUM(B{row}:D{row})"),
            ]
            for row in range(4, 8)
        },
        8: [cell("B8", "Total"), cell("C8", formula="SUBTOTAL(109,Tabla1[Monto])"), cell("D8")],
        10: [cell("B10", formula="SUM(B4:B7)"), cell("C10", formula="SUM(C3:C8)")],
    }
    only = table(
        1,
        "B3:D8",
        [
            'name="Item" totalsRowLabel="Total"/>',
            'name="Monto" totalsRowFunction="sum"/>',
            'name="Doble"><calculatedColumnFormula>Tabla1[[#This Row],[Monto]]*2'
            "</calculatedColumnFormula></tableColumn>",
        ],
        total=True,
    )
    used = {row: [cell(f"A{row}", formula=text)] for row, text in enumerate(TABLE_REFERENCES, 1)}
    parts = '<tableParts count="1"><tablePart r:id="rId1"/></tableParts>'
    return Book(
        [rows_xml(rows, {}) + parts, rows_xml(used, {})],
        {"xl/tables/table1.xml": only},
        [("table", "../tables/table1.xml")],
        {"xl/tables/table1.xml": f"{SHEET_TYPE}.table+xml"},
    )
