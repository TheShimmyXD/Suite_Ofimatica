"""El libro sizes.xlsx: filas y columnas con medidas, estilos y ocultas, para cambiárselas."""

from __future__ import annotations

from tests.fixtures.formatted_book import STYLES
from tests.fixtures.theme import THEME_TYPE, theme_part
from tests.fixtures.xlsx_package import Book

_COLUMNS = (
    '<cols><col min="2" max="3" width="14.7109375" customWidth="1"/>'
    '<col min="4" max="4" width="10.7109375" hidden="1" customWidth="1"/>'
    '<col min="5" max="5" width="9.140625" style="2"/>'
    '<col min="6" max="7" width="9.7109375" customWidth="1" outlineLevel="1"/></cols>'
)
_ROWS = {
    3: ' ht="30" customHeight="1"',
    4: ' s="1" customFormat="1" ht="18.75"',
    5: ' hidden="1"',
    6: ' ht="30"',
    7: ' outlineLevel="1"',
    9: ' ht="40.5" customHeight="1" hidden="1"',
}


def sized() -> Book:
    """
    Estilos: 1 lleva letra, relleno y borde; 2, sangría; 3, texto ajustado. La fila 4 y la
    columna E tienen estilo propio, y la celda en que se cruzan es de la fila.
    """

    def text(spot: str, value: str, style: int = 0) -> str:
        return f'<c r="{spot}" s="{style}" t="inlineStr"><is><t>{value}</t></is></c>'

    cells = {
        1: text("A1", "Item") + text("B1", "Material"),
        2: text("B2", "arena lavada de rio para concreto") + '<c r="C2"><v>1234.5678</v></c>'
        + text("D2", "grava") + text("E2", "x", 2) + text("I2", "unida") + '<c r="J2"/>',
        3: text("B3", "arena") + '<c r="C3"><v>-2.5</v></c><c r="I3"/><c r="J3"/>',
        4: '<c r="B4" s="1"><v>7.25</v></c><c r="E4" s="1"/>',
        5: text("B5", "oculta"),
        6: text("C6", "arena lavada de rio", 3) + '<c r="E6" s="1"><v>5</v></c>',
        7: text("B7", "agrupada"),
        8: '<c r="C8"><f>C2*2</f><v>2469.1356</v></c>' + text("F8", "unas letras"),
        9: text("B9", "tambien oculta"),
    }  # fmt: skip
    data = "".join(
        f'<row r="{row}"{_ROWS.get(row, "")}>{inside}</row>' for row, inside in cells.items()
    )
    body = (
        '<sheetFormatPr baseColWidth="10" defaultRowHeight="15"/>'
        f"{_COLUMNS}<sheetData>{data}</sheetData>"
        '<mergeCells count="1"><mergeCell ref="I2:J3"/></mergeCells>'
    )
    return Book(
        [body],
        {"xl/styles.xml": STYLES, "xl/theme/theme1.xml": theme_part()},
        types={"xl/theme/theme1.xml": THEME_TYPE},
        book_rels=[("theme", "theme/theme1.xml")],
    )
