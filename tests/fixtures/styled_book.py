"""El libro styles.xlsx: letras, rellenos, bordes, alineaciones, combinadas y paneles fijos."""

from __future__ import annotations

from html import escape

from tests.fixtures.xlsx_package import DRAW, HEAD, MAIN, Book

THEME_TYPE = "application/vnd.openxmlformats-officedocument.theme+xml"
THEME = {
    **{"dk1": "000000", "lt1": "FFFFFF", "dk2": "44546A", "lt2": "E7E6E6"},
    **{"accent1": "4472C4", "accent2": "ED7D31", "accent3": "A5A5A5", "accent4": "FFC000"},
    **{"accent5": "5B9BD5", "accent6": "70AD47", "hlink": "0563C1", "folHlink": "954F72"},
}
ACCOUNTING = '_("$"\\ * #,##0.00_);_("$"\\ * \\(#,##0.00\\);_("$"\\ * "-"??_);_(@_)'
_LINES = ("thin", "medium", "thick", "double", "hair", "dotted", "dashed", "slantDashDot")
_LAST_ROW, _LAST_COLUMN = 60, 12


class _Styles:
    """Junta las piezas de styles.xml y da la posición de cada formato de celda."""

    def __init__(self) -> None:
        self.fonts = ['<sz val="11"/><color theme="1"/><name val="Calibri"/>']
        self.fills = ['<patternFill patternType="none"/>', '<patternFill patternType="gray125"/>']
        self.borders = ["<left/><right/><top/><bottom/><diagonal/>"]
        self.codes: list[str] = []
        self.formats = [(0, 0, 0, 0, "")]

    def add(
        self, font: str = "", fill: str = "", border: str = "", code: str = "", align: str = ""
    ) -> int:
        number = 0
        if code:
            self.codes.append(code)
            number = 163 + len(self.codes)
        parts = []
        for items, item in ((self.fonts, font), (self.fills, fill), (self.borders, border)):
            if item and item not in items:
                items.append(item)
            parts.append(items.index(item) if item else 0)
        self.formats.append((number, *parts, align))
        return len(self.formats) - 1

    def xml(self) -> str:
        def group(tag: str, item: str, contents: list[str]) -> str:
            inner = "".join(f"<{item}>{content}</{item}>" for content in contents)
            return f'<{tag} count="{len(contents)}">{inner}</{tag}>'

        codes = "".join(
            f'<numFmt numFmtId="{164 + i}" formatCode="{escape(code)}"/>'
            for i, code in enumerate(self.codes)
        )
        looks = "".join(
            f'<xf numFmtId="{number}" fontId="{font}" fillId="{fill}" borderId="{border}" xfId="0"'
            ' applyNumberFormat="1" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
            f"{f'<alignment {align}/>' if align else ''}</xf>"
            for number, font, fill, border, align in self.formats
        )
        return (
            f'{HEAD}<styleSheet xmlns="{MAIN}"><numFmts count="{len(self.codes)}">{codes}</numFmts>'
            + group("fonts", "font", self.fonts)
            + group("fills", "fill", self.fills)
            + group("borders", "border", self.borders)
            + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>'
            f'</cellStyleXfs><cellXfs count="{len(self.formats)}">{looks}</cellXfs></styleSheet>'
        )


def _font(
    extra: str = "", size: float = 11, color: str = 'theme="1"', name: str = "Calibri"
) -> str:
    return f'{extra}<sz val="{size}"/><color {color}/><name val="{name}"/>'


def _solid(color: str) -> str:
    return f'<patternFill patternType="solid"><fgColor {color}/></patternFill>'


def _box(style: str, color: str = 'indexed="64"') -> str:
    sides = (
        f'<{s} style="{style}"><color {color}/></{s}>' for s in ("left", "right", "top", "bottom")
    )
    return "".join(sides) + "<diagonal/>"


def styled() -> Book:
    """Una tabla de precios inventada y, debajo, una muestra de cada borde, relleno y alineación."""
    look = _Styles()
    white = _font("<b/>", 11, 'theme="0"')
    title = look.add(_font("<b/>", 16, 'theme="4"'), align='horizontal="center" vertical="center"')
    head = look.add(
        white,
        _solid('theme="4"'),
        _box("thin"),
        align='horizontal="center" vertical="center" wrapText="1"',
    )
    text = look.add(border=_box("thin"))
    wrapped = look.add(border=_box("thin"), align='vertical="top" wrapText="1"')
    justified = look.add(border=_box("thin"), align='horizontal="justify" vertical="top"')
    money = look.add(border=_box("thin"), code=ACCOUNTING)
    percent = look.add(border=_box("thin"), code="0.0%", align='horizontal="center"')
    date = look.add(border=_box("thin"), code="d\\-mmm\\-yy")
    total = look.add(
        _font("<b/>"), _solid('theme="4" tint="0.79998168889431442"'), _box("double"), ACCOUNTING
    )
    red = look.add(code="#,##0;[Red]\\-#,##0")
    rows: dict[int, dict[int, str]] = {}
    heights = {1: 30, 2: 32}

    def put(row: int, column: int, value: object, style: int = 0) -> None:
        reference = f"{chr(64 + column)}{row}"
        cells = rows.setdefault(row, {})
        if value is None:
            cells[column] = f'<c r="{reference}" s="{style}"/>'
        elif isinstance(value, bool):
            cells[column] = f'<c r="{reference}" s="{style}" t="b"><v>{int(value)}</v></c>'
        elif isinstance(value, str) and value.startswith("#"):
            cells[column] = f'<c r="{reference}" s="{style}" t="e"><v>{value}</v></c>'
        elif isinstance(value, str):
            inner = f'<is><t xml:space="preserve">{escape(value)}</t></is>'
            cells[column] = f'<c r="{reference}" s="{style}" t="inlineStr">{inner}</c>'
        else:
            cells[column] = f'<c r="{reference}" s="{style}"><v>{value!r}</v></c>'

    for column in range(1, 8):
        put(1, column, "Lista de precios de ejemplo" if column == 1 else None, title)
    for column, name in enumerate(
        ("Item", "Material", "Unidad", "Cantidad", "Precio", "Avance", "Entrega"), 1
    ):
        put(2, column, name, head)
    materials = (
        "Cemento gris",
        "Arena lavada de río",
        "Varilla corrugada de media pulgada",
        "Ladrillo",
    )
    for index, material in enumerate(materials):
        row = 3 + index
        cells = (
            index + 1,
            material,
            "un",
            120.5 * (index + 1),
            32500.0 * (index - 1),
            0.125 * index,
            46023 + 40 * index,
        )
        for column, (value, style) in enumerate(
            zip(cells, (text, wrapped, text, text, money, percent, date), strict=True), 1
        ):
            put(row, column, value, style)
    heights[5] = 45
    for column in range(1, 8):
        put(7, column, {1: "Total", 5: 65000.0}.get(column), total)

    put(9, 1, "Un texto largo que se sale hacia las celdas vacías de la derecha")
    put(10, 1, "Este texto se corta porque la vecina está ocupada")
    put(10, 2, "ocupada")
    put(11, 4, "centrado y más ancho que su columna", look.add(align='horizontal="center"'))
    put(12, 6, "a la derecha, sale por la izquierda", look.add(align='horizontal="right"'))
    put(13, 1, 1234567.891)
    put(13, 3, 123456789012.0)
    put(13, 4, -1500.0, red)
    put(13, 5, True)
    put(13, 6, "#N/A")
    put(13, 7, 46023.0, look.add(code="yyyy\\-mm\\-dd hh:mm:ss"))
    put(
        14,
        2,
        "Este párrafo va justificado: cada línea ocupa todo el ancho de la celda, menos la última.",
        justified,
    )
    heights[14] = 75

    for index, style in enumerate(_LINES):
        put(16, 1 + index, style, look.add(border=_box(style)))
    decorations = ("<b/>", "<i/>", "<u/>", "<strike/>", '<u val="double"/>', "<b/><i/>")
    for index, extra in enumerate(decorations):
        put(18, 1 + index, "Muestra", look.add(_font(extra, 11, f'theme="{4 + index}"')))
    for index, size in enumerate((8, 10, 14, 20)):
        put(19, 1 + index, "Letra", look.add(_font("", size, name="Arial")))
    heights[19] = 27
    tints = (
        "-0.499984740745262",
        "-0.249977111117893",
        "0",
        "0.39997558519241921",
        "0.79998168889431442",
    )
    for index, tint in enumerate(tints):
        put(21, 1 + index, None, look.add(fill=_solid(f'theme="5" tint="{tint}"')))
    put(21, 6, None, look.add(fill='<patternFill patternType="lightGray"/>'))
    stops = (
        '<stop position="0"><color theme="0"/></stop><stop position="1"><color theme="4"/></stop>'
    )
    put(21, 7, "degradado", look.add(fill=f'<gradientFill degree="90">{stops}</gradientFill>'))
    placed = [(h, v) for v in ("top", "center", "bottom") for h in ("left", "center", "right")]
    for index, (horizontal, vertical) in enumerate(placed[:7]):
        align = f'horizontal="{horizontal}" vertical="{vertical}"'
        put(23, 1 + index, vertical, look.add(border=_box("hair"), align=align))
    heights[23] = 45
    put(24, 1, "Sangría", look.add(align='horizontal="left" indent="2"'))
    put(24, 2, "Este texto se encoge para caber en la celda", look.add(align='shrinkToFit="1"'))
    band = look.add(fill=_solid('rgb="FFFFF2CC"'))
    for row in range(26, _LAST_ROW + 1):
        for column in range(1, _LAST_COLUMN + 1):
            put(row, column, float(row * column))

    body = "".join(
        f'<row r="{row}"'
        + (f' ht="{heights[row]}" customHeight="1"' if row in heights else "")
        + (f' s="{band}" customFormat="1"' if row == 25 else "")
        + f">{''.join(rows.get(row, {}).values())}</row>"
        for row in range(1, _LAST_ROW + 1)
    )
    widths = (12, 24, 10, 11, 17, 11, 12)
    columns = "".join(
        f'<col min="{i}" max="{i}" width="{width + 5 / 7:.8f}" customWidth="1"/>'
        for i, width in enumerate(widths, 1)
    )
    sheet = (
        '<sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="2" topLeftCell="B3"'
        ' activePane="bottomRight" state="frozen"/></sheetView></sheetViews>'
        f'<cols>{columns}<col min="9" max="9" width="9.14" style="{band}"/></cols>'
        f'<sheetData>{body}</sheetData><mergeCells count="1"><mergeCell ref="A1:G1"/></mergeCells>'
    )
    plain = (
        '<sheetViews><sheetView showGridLines="0" workbookViewId="0"/></sheetViews>'
        '<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>'
    )
    colors = "".join(
        f'<a:{name}><a:srgbClr val="{value}"/></a:{name}>' for name, value in THEME.items()
    )
    fonts = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    theme = (
        f'{HEAD}<a:theme xmlns:a="{DRAW}/main" name="Prueba"><a:themeElements>'
        f'<a:clrScheme name="Prueba">{colors}</a:clrScheme><a:fontScheme name="Prueba">'
        f"<a:majorFont>{fonts}</a:majorFont><a:minorFont>{fonts}</a:minorFont></a:fontScheme>"
        f'<a:fmtScheme name="Prueba"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>'
        f"{f'<a:ln>{fill}</a:ln>' * 3}</a:lnStyleLst><a:effectStyleLst>"
        f"{'<a:effectStyle><a:effectLst/></a:effectStyle>' * 3}</a:effectStyleLst>"
        f"<a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"
    )
    return Book(
        [sheet, plain],
        {"xl/styles.xml": look.xml(), "xl/theme/theme1.xml": theme},
        book_rels=[("theme", "theme/theme1.xml")],
        types={"xl/theme/theme1.xml": THEME_TYPE},
    )
