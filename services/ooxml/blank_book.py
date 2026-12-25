"""
El libro nuevo: una hoja vacía con la letra, los estilos y la paleta de los libros del autor.

La forma de cada parte es la que deja Excel 2024 al cambiar esos mismos estilos y ocultar la
cuadrícula (medido el 2026-12-23 con juez/nuevo.py).
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from xml.sax.saxutils import quoteattr

from services.ooxml.package import CONTENT_TYPES, Package, Part

FIRST_SHEET = "Hoja1"
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_DRAW = "http://schemas.openxmlformats.org/drawingml/2006/main"
_RELATIONS = "http://schemas.openxmlformats.org/package/2006/relationships"
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_CORE = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
_CORE_KIND = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
_OFFICE_TYPE = "application/vnd.openxmlformats-officedocument"
# La fecha que Excel pone a todas las partes del zip.
_ZIP_DATE = (1980, 1, 1, 0, 0, 0)

# La paleta de Office 2013, la de los libros del autor (8 de 8 con tema de Excel). La de fábrica de
# la suite, OFFICE_THEME, es la de 2007: vale para los libros que no traen tema.
_COLORS = {
    **{"dk1": "000000", "lt1": "FFFFFF", "dk2": "44546A", "lt2": "E7E6E6"},
    **{"accent1": "5B9BD5", "accent2": "ED7D31", "accent3": "A5A5A5"},
    **{"accent4": "FFC000", "accent5": "4472C4", "accent6": "70AD47"},
    **{"hlink": "0563C1", "folHlink": "954F72"},
}
_FONT = "Calibri"
_HEADING_FONT = "Calibri Light"
_SIZE = 11


@dataclass(frozen=True, slots=True)
class _Style:
    """
    Un estilo de celda. top y bottom son los trazos de sus reglas; builtin, su número si Excel
    ya lo trae y aquí solo se cambia.
    """

    name: str
    size: int = _SIZE
    bold: bool = False
    italic: bool = False
    top: str = ""
    bottom: str = ""
    wraps: bool = False
    builtin: int | None = None


# Tres reglas por tabla, sin rellenos ni líneas verticales: gruesa arriba, fina bajo el
# encabezado y gruesa al final, que la pone la última fila o el total.
_STYLES = (
    _Style("Normal", builtin=0),
    _Style("Título", size=14, bold=True, builtin=15),
    _Style("Total", bold=True, top="thin", bottom="medium", builtin=25),
    _Style("Encabezado de tabla", bold=True, top="medium", bottom="thin", wraps=True),
    _Style("Última fila", bottom="medium"),
    _Style("Nota", size=9, italic=True),
)


def blank_book(now: datetime, sheet_name: str = FIRST_SHEET) -> Package:
    """Un libro de una hoja, sin nada escrito. Sin zona, now es la hora de aquí."""
    texts = {
        CONTENT_TYPES: _content_types(),
        "_rels/.rels": _relations(
            (f"{_OFFICE}/officeDocument", "xl/workbook.xml"), (_CORE_KIND, "docProps/core.xml")
        ),
        "xl/workbook.xml": _workbook(sheet_name),
        "xl/_rels/workbook.xml.rels": _relations(
            (f"{_OFFICE}/worksheet", "worksheets/sheet1.xml"),
            (f"{_OFFICE}/theme", "theme/theme1.xml"),
            (f"{_OFFICE}/styles", "styles.xml"),
        ),
        "xl/worksheets/sheet1.xml": _sheet(),
        "xl/theme/theme1.xml": _theme(),
        "xl/styles.xml": _styles(),
        "docProps/core.xml": _core(now),
    }
    return Package(
        {
            name: Part((_HEAD + text).encode(), _ZIP_DATE, zipfile.ZIP_DEFLATED)
            for name, text in texts.items()
        }
    )


def _content_types() -> str:
    kinds = {
        "xl/workbook.xml": f"{_OFFICE_TYPE}.spreadsheetml.sheet.main+xml",
        "xl/worksheets/sheet1.xml": f"{_OFFICE_TYPE}.spreadsheetml.worksheet+xml",
        "xl/theme/theme1.xml": f"{_OFFICE_TYPE}.theme+xml",
        "xl/styles.xml": f"{_OFFICE_TYPE}.spreadsheetml.styles+xml",
        "docProps/core.xml": "application/vnd.openxmlformats-package.core-properties+xml",
    }
    parts = "".join(
        f'<Override PartName="/{name}" ContentType="{kind}"/>' for name, kind in kinds.items()
    )
    return (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        f'<Default Extension="xml" ContentType="application/xml"/>{parts}</Types>'
    )


def _relations(*targets: tuple[str, str]) -> str:
    items = "".join(
        f'<Relationship Id="rId{number}" Type="{kind}" Target="{target}"/>'
        for number, (kind, target) in enumerate(targets, start=1)
    )
    return f'<Relationships xmlns="{_RELATIONS}">{items}</Relationships>'


def _workbook(sheet_name: str) -> str:
    return (
        f'<workbook xmlns="{_MAIN}" xmlns:r="{_OFFICE}"><workbookPr/>'
        '<bookViews><workbookView windowWidth="29040" windowHeight="15720"/></bookViews>'
        f'<sheets><sheet name={quoteattr(sheet_name)} sheetId="1" r:id="rId1"/></sheets>'
        '<calcPr calcId="191029"/></workbook>'
    )


def _sheet() -> str:
    return (
        f'<worksheet xmlns="{_MAIN}"><dimension ref="A1"/>'
        '<sheetViews><sheetView showGridLines="0" tabSelected="1" workbookViewId="0"/>'
        '</sheetViews><sheetFormatPr baseColWidth="10" defaultRowHeight="15"/><sheetData/>'
        '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/>'
        "</worksheet>"
    )


def _styles() -> str:
    """Cada estilo con su letra y sus bordes, en el mismo lugar de las tres listas."""
    fonts = "".join(_font(style) for style in _STYLES)
    borders = "".join(
        f"<border><left/><right/>{_line('top', style.top)}{_line('bottom', style.bottom)}"
        "<diagonal/></border>"
        for style in _STYLES
    )
    looks = "".join(_look(place, style) for place, style in enumerate(_STYLES))
    names = "".join(
        f"<cellStyle name={quoteattr(style.name)} xfId={quoteattr(str(place))}{_builtin(style)}/>"
        for place, style in enumerate(_STYLES)
    )
    count = len(_STYLES)
    return (
        f'<styleSheet xmlns="{_MAIN}"><fonts count="{count}">{fonts}</fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        f'<borders count="{count}">{borders}</borders>'
        f'<cellStyleXfs count="{count}">{looks}</cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        f'</cellXfs><cellStyles count="{count}">{names}</cellStyles><dxfs count="0"/>'
        '<tableStyles count="0" defaultTableStyle="TableStyleMedium2" '
        'defaultPivotStyle="PivotStyleLight16"/></styleSheet>'
    )


def _font(style: _Style) -> str:
    marks = ("<b/>" if style.bold else "") + ("<i/>" if style.italic else "")
    return (
        f'<font>{marks}<sz val="{style.size}"/><color theme="1"/>'
        f'<name val="{_FONT}"/><family val="2"/></font>'
    )


def _line(side: str, kind: str) -> str:
    return f'<{side} style="{kind}"><color indexed="64"/></{side}>' if kind else f"<{side}/>"


def _look(place: int, style: _Style) -> str:
    """Al aplicar el estilo cambia solo lo que trae: un total en pesos sigue en pesos."""
    kept = {
        "NumberFormat": True,
        "Fill": True,
        "Border": not (style.top or style.bottom),
        "Alignment": not style.wraps,
        "Protection": True,
    }
    marks = "".join(f' apply{name}="0"' for name, keeps in kept.items() if keeps and place)
    start = f'<xf numFmtId="0" fontId="{place}" fillId="0" borderId="{place}"{marks}'
    return (
        f'{start}><alignment vertical="center" wrapText="1"/></xf>' if style.wraps else f"{start}/>"
    )


def _builtin(style: _Style) -> str:
    return "" if style.builtin is None else f' builtinId="{style.builtin}" customBuiltin="1"'


def _theme() -> str:
    """La paleta, las letras y lo mínimo que la norma pide a un tema."""
    scheme = "".join(
        f'<a:{name}><a:srgbClr val="{color}"/></a:{name}>' for name, color in _COLORS.items()
    )
    fonts = "".join(
        f'<a:{kind}Font><a:latin typeface="{name}"/><a:ea typeface=""/><a:cs typeface=""/>'
        f"</a:{kind}Font>"
        for kind, name in (("major", _HEADING_FONT), ("minor", _FONT))
    )
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines = "".join(f'<a:ln w="{width}">{fill}</a:ln>' for width in (6350, 12700, 19050))
    effect = "<a:effectStyle><a:effectLst/></a:effectStyle>"
    return (
        f'<a:theme xmlns:a="{_DRAW}" name="Tema de Office"><a:themeElements>'
        f'<a:clrScheme name="Office">{scheme}</a:clrScheme>'
        f'<a:fontScheme name="Office">{fonts}</a:fontScheme>'
        f'<a:fmtScheme name="Office"><a:fillStyleLst>{fill * 3}</a:fillStyleLst>'
        f"<a:lnStyleLst>{lines}</a:lnStyleLst><a:effectStyleLst>{effect * 3}</a:effectStyleLst>"
        f"<a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme>"
        "</a:themeElements></a:theme>"
    )


def _core(now: datetime) -> str:
    moment = now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    dates = "".join(
        f'<dcterms:{name} xsi:type="dcterms:W3CDTF">{moment}</dcterms:{name}>'
        for name in ("created", "modified")
    )
    return (
        f'<cp:coreProperties xmlns:cp="{_CORE}" xmlns:dcterms="http://purl.org/dc/terms/" '
        f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">{dates}</cp:coreProperties>'
    )
