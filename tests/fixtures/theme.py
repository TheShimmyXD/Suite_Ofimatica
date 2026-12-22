"""El tema de los libros de prueba: los colores y las líneas de Office 2013 en adelante."""

from __future__ import annotations

from tests.fixtures.xlsx_package import DRAW, HEAD

THEME_TYPE = "application/vnd.openxmlformats-officedocument.theme+xml"
_COLORS = {
    **{"dk1": "000000", "lt1": "FFFFFF", "dk2": "44546A", "lt2": "E7E6E6"},
    **{"accent1": "4472C4", "accent2": "ED7D31", "accent3": "A5A5A5", "accent4": "FFC000"},
    **{"accent5": "5B9BD5", "accent6": "70AD47", "hlink": "0563C1", "folHlink": "954F72"},
}


def theme_part(widths: tuple[int, ...] = ()) -> str:
    """xl/theme/theme1.xml. widths son los gruesos de las tres líneas del tema, en EMU."""
    colors = "".join(
        f'<a:{name}><a:srgbClr val="{value}"/></a:{name}>' for name, value in _COLORS.items()
    )
    fonts = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines = "".join(f'<a:ln w="{width}">{fill}</a:ln>' for width in widths)
    return (
        f'{HEAD}<a:theme xmlns:a="{DRAW}/main" name="Prueba"><a:themeElements>'
        f'<a:clrScheme name="Prueba">{colors}</a:clrScheme><a:fontScheme name="Prueba">'
        f"<a:majorFont>{fonts}</a:majorFont><a:minorFont>{fonts}</a:minorFont></a:fontScheme>"
        f'<a:fmtScheme name="Prueba"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>'
        f"{lines or f'<a:ln>{fill}</a:ln>' * 3}</a:lnStyleLst><a:effectStyleLst>"
        f"{'<a:effectStyle><a:effectLst/></a:effectStyle>' * 3}</a:effectStyleLst>"
        f"<a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"
    )
