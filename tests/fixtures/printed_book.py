"""El libro printing.xlsx: una hoja por regla de impresión, con la dirección escrita en sus celdas."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from tests.fixtures.xlsx_package import STYLES, Book

LETTER, LEGAL, A3, A4 = 1, 5, 8, 9
_NORMAL = (0.7, 0.75, 0.7, 0.75)
# Estilos que se suman a los comunes: con relleno y con borde.
FILLED, BOXED = 3, 4
_FILL = '<fill><patternFill patternType="solid"><fgColor rgb="FFFFFF00"/></patternFill></fill>'
_THIN = "".join(f'<{side} style="thin"/>' for side in ("left", "right", "top", "bottom"))


@dataclass(frozen=True, slots=True)
class Printed:
    """Una hoja: su tamaño en celdas y lo que lleva de impresión."""

    rows: int
    columns: int
    paper: int = LETTER
    is_landscape: bool = False
    scale: int = 100
    margins: tuple[float, float, float, float] = _NORMAL
    # Páginas de ancho y de alto; 0 es las que hagan falta.
    fit: tuple[int, int] | None = None
    # Lo que dice <printOptions>.
    options: str = ""
    order: str = ""
    row_breaks: tuple[int, ...] = ()
    column_breaks: tuple[int, ...] = ()
    # En píxeles y en puntos, por número de columna y de fila.
    widths: Mapping[int, float] | None = None
    heights: Mapping[int, float] | None = None
    hidden_rows: tuple[int, ...] = ()
    hidden_columns: tuple[int, ...] = ()
    area: str = ""
    titles: str = ""
    # Celdas sueltas en vez de la rejilla de direcciones.
    cells: str = ""
    # Los atributos y lo de dentro de <headerFooter>.
    header: tuple[str, str] | None = None


_MIXED = dict(
    zip(range(2, 42, 2), (12.75, 18.75, 20.25, 30, 40.5, 9.75, 15.75, 24, 6, 33) * 2, strict=True)
)
_WIDE = {1: 3.7109375, 2: 8.7109375, 3: 14.7109375, 4: 25.7109375, 5: 1.7109375, 6: 5.7109375}

_ODD = (
    '<oddHeader>&amp;Lizq&amp;Ccentro &amp;"Arial,Bold"&amp;14grande&amp;Rpag &amp;P de &amp;N</oddHeader>'
    "<oddFooter>&amp;L&amp;8uno\ndos&amp;C&amp;A&amp;R&amp;Bnegra &amp;P+10</oddFooter>"
)
_OTHERS = (
    "<evenHeader>&amp;Cpar &amp;P</evenHeader><evenFooter>&amp;Rpie par</evenFooter>"
    "<firstHeader>&amp;Cprimera</firstHeader><firstFooter>&amp;Lpie primera</firstFooter>"
)
SHEETS: dict[str, Printed] = {
    "plain": Printed(110, 12),
    "scaled": Printed(130, 14, scale=70),
    "tiny": Printed(150, 14, scale=33),
    "big": Printed(30, 6, scale=200),
    "mixed": Printed(90, 12, widths=_WIDE, heights=_MIXED),
    "mixed63": Printed(130, 14, scale=63, widths=_WIDE, heights=_MIXED),
    "no_margins": Printed(60, 12, margins=(0, 0, 0, 0)),
    "exact_height": Printed(62, 2, heights={row: 11.25 for row in range(1, 63)}, margins=(1, 1, 1, 1)),
    "legal": Printed(70, 10, paper=LEGAL),
    "a4": Printed(60, 11, paper=A4),
    "a3": Printed(80, 16, paper=A3, is_landscape=True),
    "landscape": Printed(60, 13, is_landscape=True),
    "fit_width": Printed(150, 14, fit=(1, 0)),
    "fit_page": Printed(150, 14, fit=(1, 1)),
    "fit_height": Printed(150, 14, fit=(0, 1)),
    "fit_two": Printed(150, 30, fit=(2, 2)),
    "fit_rounding": Printed(80, 23, fit=(1, 0)),
    "fit_small": Printed(10, 3, fit=(1, 1)),
    "fit_none": Printed(60, 12, scale=60, fit=(0, 0)),
    "fit_limit": Printed(700, 3, fit=(1, 1)),
    "fit_titles": Printed(150, 14, fit=(1, 2), titles="$1:$5"),
    "fit_breaks": Printed(120, 14, fit=(1, 0), row_breaks=(10,)),
    "fit_columns": Printed(60, 14, fit=(1, 0), column_breaks=(3,)),
    "page_breaks": Printed(120, 14, fit=(1, 1), row_breaks=(10, 40)),
    "titles": Printed(120, 24, titles="$A:$B,$2:$3"),
    "late_titles": Printed(120, 6, titles="$50:$52"),
    "split_titles": Printed(120, 6, titles="$50:$52", row_breaks=(50,)),
    "hidden_titles": Printed(100, 6, titles="$1:$4", hidden_rows=(2, 3)),
    "area": Printed(120, 14, area="$C$5:$F$100", titles="$1:$2"),
    "areas": Printed(80, 14, area="$A$1:$C$5,$E$10:$G$60", titles="$1:$2"),
    "fit_areas": Printed(150, 14, area="$A$1:$H$100,$A$101:$N$150", fit=(1, 1)),
    "wide_area": Printed(20, 4, area="$A$1:$K$70"),
    "column_area": Printed(60, 5, area="$B:$C"),
    "row_area": Printed(60, 12, area="$3:$9"),
    "over": Printed(110, 14, order="overThenDown"),
    "breaks": Printed(120, 14, row_breaks=(10, 30), column_breaks=(3,)),
    "area_breaks": Printed(120, 6, area="$A$5:$F$100", row_breaks=(3, 4, 20, 100, 110)),
    "hidden": Printed(120, 14, row_breaks=(10,), hidden_rows=(*range(5, 15), 44, 45), hidden_columns=(3,)),
    "centered": Printed(60, 12, options='horizontalCentered="1" verticalCentered="1"'),
    "tall_row": Printed(4, 3, scale=400, heights={2: 300}),
    "wide_column": Printed(5, 4, widths={2: 120.7109375}),
    "header": Printed(100, 9, header=("", _ODD)),
    "header_scaled": Printed(100, 9, scale=60, header=("", _ODD)),
    "header_fixed": Printed(100, 9, scale=60, header=(' scaleWithDoc="0" alignWithMargins="0"', _ODD), margins=(1.5, 1, 1.2, 1)),
    "header_many": Printed(150, 3, header=(' differentOddEven="1" differentFirst="1"', _ODD + _OTHERS)),
    "used_far": Printed(0, 0, cells='<row r="10"><c r="D10" t="inlineStr"><is><t>D10</t></is></c></row>'),
    "used": Printed(0, 0, cells=(
        '<row r="1"><c r="A1" t="inlineStr"><is><t>A1</t></is></c></row>'
        f'<row r="60"><c r="J60" s="{FILLED}"/></row><row r="100"><c r="C100" s="1"/></row>')),
    "used_border": Printed(0, 0, cells=(
        '<row r="1"><c r="A1" t="inlineStr"><is><t>A1</t></is></c></row>'
        f'<row r="70"><c r="C70" s="{BOXED}"/></row>')),
}  # fmt: skip


def column_letters(number: int) -> str:
    letters = ""
    while number:
        number, rest = divmod(number - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters


def is_labeled(row: int, column: int) -> bool:
    """No todas llevan texto, para que el libro pese poco; en cada fila y cada columna hay alguna."""
    return row == 1 or column == 1 or (row - column) % 3 == 0


def printed() -> Book:
    names = "".join(
        f'<definedName name="_xlnm.{name}" localSheetId="{index}">{_whole(sheet_name, value)}'
        "</definedName>"
        for name, field in (("Print_Area", "area"), ("Print_Titles", "titles"))
        for index, (sheet_name, sheet) in enumerate(SHEETS.items())
        if (value := getattr(sheet, field))
    )
    styles = STYLES.replace('<fills count="2">', '<fills count="3">').replace(
        "</fills>", _FILL + "</fills>"
    )
    styles = styles.replace('<borders count="1">', '<borders count="2">')
    styles = styles.replace("</borders>", f"<border>{_THIN}<diagonal/></border></borders>")
    styles = styles.replace('<cellXfs count="3">', '<cellXfs count="5">').replace(
        "</cellXfs>",
        '<xf numFmtId="0" fontId="0" fillId="2" borderId="0" xfId="0" applyFill="1"/>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1"/></cellXfs>',
    )
    return Book(
        [_body(sheet) for sheet in SHEETS.values()],
        {"xl/styles.xml": styles},
        book_extra=f"<definedNames>{names}</definedNames>",
        sheet_names=list(SHEETS),
    )


def _whole(name: str, value: str) -> str:
    return ",".join(f"{name}!{part}" for part in value.split(","))


def _body(sheet: Printed) -> str:
    fits = '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>' if sheet.fit else ""
    left, top, right, bottom = sheet.margins
    setup = f'paperSize="{sheet.paper}"'
    if sheet.scale != 100:
        setup += f' scale="{sheet.scale}"'
    if sheet.fit:
        setup += f' fitToWidth="{sheet.fit[0]}" fitToHeight="{sheet.fit[1]}"'
    if sheet.order:
        setup += f' pageOrder="{sheet.order}"'
    setup += f' orientation="{"landscape" if sheet.is_landscape else "portrait"}"'
    return (
        f'{fits}<sheetFormatPr baseColWidth="10" defaultColWidth="9.140625" defaultRowHeight="15"/>'
        f"{_columns(sheet)}<sheetData>{sheet.cells or _rows(sheet)}</sheetData>"
        + (f"<printOptions {sheet.options}/>" if sheet.options else "")
        + f'<pageMargins left="{left}" right="{right}" top="{top}" bottom="{bottom}"'
        f' header="0.3" footer="0.3"/><pageSetup {setup}/>'
        + (
            f"<headerFooter{sheet.header[0]}>{sheet.header[1]}</headerFooter>"
            if sheet.header
            else ""
        )
        + _breaks("rowBreaks", sheet.row_breaks, 16383)
        + _breaks("colBreaks", sheet.column_breaks, 1048575)
    )


def _columns(sheet: Printed) -> str:
    widths = dict(sheet.widths or {}) | {column: 0.0 for column in sheet.hidden_columns}
    if not widths:
        return ""
    items = "".join(
        f'<col min="{column}" max="{column}" width="{width or 9.140625}" customWidth="1"'
        + (' hidden="1"/>' if column in sheet.hidden_columns else "/>")
        for column, width in sorted(widths.items())
    )
    return f"<cols>{items}</cols>"


def _rows(sheet: Printed) -> str:
    return "".join(
        f'<row r="{row}"{_height(sheet, row)}>'
        + "".join(
            f'<c r="{column_letters(column)}{row}" t="inlineStr"><is><t>{column_letters(column)}{row}'
            "</t></is></c>"
            for column in range(1, sheet.columns + 1)
            if is_labeled(row, column)
        )
        + "</row>"
        for row in range(1, sheet.rows + 1)
    )


def _height(sheet: Printed, row: int) -> str:
    height = (sheet.heights or {}).get(row)
    text = f' ht="{height}" customHeight="1"' if height else ""
    return text + (' hidden="1"' if row in sheet.hidden_rows else "")


def _breaks(name: str, breaks: Iterable[int], last: int) -> str:
    marks = "".join(f'<brk id="{at}" max="{last}" man="1"/>' for at in breaks)
    count = marks.count("<brk")
    return f'<{name} count="{count}" manualBreakCount="{count}">{marks}</{name}>' if marks else ""
