"""El libro formats.xlsx: celdas con y sin formato, para cambiárselo y compararlo con Excel."""

from __future__ import annotations

from tests.fixtures.theme import THEME_TYPE, theme_part
from tests.fixtures.xlsx_package import HEAD, MAIN, Book

_SIDES = "".join(
    f'<{side} style="medium"><color rgb="FF0070C0"/></{side}>'
    for side in ("left", "right", "top", "bottom")
)
STYLES = (
    f'{HEAD}<styleSheet xmlns="{MAIN}">'
    '<numFmts count="1"><numFmt numFmtId="164" formatCode="0.000"/></numFmts>'
    '<fonts count="2"><font><sz val="11"/><color theme="1"/><name val="Calibri"/>'
    '<family val="2"/><scheme val="minor"/></font><font><b/><u/><sz val="14"/>'
    '<color rgb="FFC00000"/><name val="Arial"/><family val="2"/></font></fonts>'
    '<fills count="3"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid">'
    '<fgColor rgb="FFFFFF00"/><bgColor indexed="64"/></patternFill></fill></fills>'
    '<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
    f"<border>{_SIDES}<diagonal/></border></borders>"
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="4"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="164" fontId="1" fillId="2" borderId="1" xfId="0" applyNumberFormat="1"'
    ' applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1" applyProtection="1">'
    '<alignment horizontal="center" vertical="center"/><protection locked="0"/></xf>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
    '<alignment horizontal="left" indent="2"/></xf>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
    '<alignment wrapText="1"/></xf></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>"
)


def formatted() -> Book:
    """Una hoja: datos sueltos, una celda con todo puesto (B4), una combinada y un alto fijo."""

    def text(spot: str, value: str, style: int = 0) -> str:
        return f'<c r="{spot}" s="{style}" t="inlineStr"><is><t>{value}</t></is></c>'

    rows = {
        2: text("B2", "arena") + '<c r="C2"><v>1234.5</v></c>' + text("D2", "grava")
        + text("F2", "unida") + '<c r="G2"/>',
        3: text("B3", "arena lavada de rio para concreto") + '<c r="C3"><v>-2.5</v></c>'
        + '<c r="D3" t="b"><v>1</v></c><c r="F3"/><c r="G3"/>',
        4: '<c r="B4" s="1"><v>7.25</v></c>' + text("C4", "x"),
        5: '<c r="B5"><f>C2*2</f><v>2469</v></c>' + text("C5", "arena lavada de rio", 3),
        6: text("C6", "fija"),
        8: text("B8", "a") + text("C8", "b"),
        9: text("C9", "c") + text("D9", "d"),
        10: text("B10", "sangria", 2),
    }  # fmt: skip
    # Los altos que les pone Excel, contando los bordes de B4, y uno fijado a mano.
    heights = {3: ' ht="15.75"', 4: ' ht="18.75"', 5: ' ht="30"', 6: ' ht="30" customHeight="1"'}
    data = "".join(
        f'<row r="{row}"{heights.get(row, "")}>{cells}</row>' for row, cells in rows.items()
    )
    body = (
        '<cols><col min="2" max="4" width="14.7109375" customWidth="1"/></cols>'
        f"<sheetData>{data}</sheetData>"
        '<mergeCells count="1"><mergeCell ref="F2:G3"/></mergeCells>'
    )
    return Book(
        [body],
        {"xl/styles.xml": STYLES, "xl/theme/theme1.xml": theme_part()},
        types={"xl/theme/theme1.xml": THEME_TYPE},
        book_rels=[("theme", "theme/theme1.xml")],
    )
