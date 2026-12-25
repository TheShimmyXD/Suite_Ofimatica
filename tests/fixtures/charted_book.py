"""El libro charted.xlsx: un gráfico de cada tipo, como los crea la suite."""

from __future__ import annotations

from domain.charts.chart import ChartKind, Grouping, Source
from domain.charts.editorial import Column, editorial
from domain.sheets.drawings import Corner
from services.ooxml.charts.placing import add_chart
from services.ooxml.package import Package, Part
from tests.fixtures.theme import THEME_TYPE, theme_part
from tests.fixtures.xlsx_package import Book, build_parts

MONTHS = ("Ene", "Feb", "Mar", "Abr", "May", "Jun")
VALUES = {
    "Bogotá": (120.0, 132.0, 129.0, 158.0, 171.0, 190.0),
    "Medellín": (98.0, 91.0, 104.0, 99.0, 112.0, 118.0),
    "Cali": (64.0, 70.0, 61.0, 77.0, 74.0, 81.0),
}
KINDS = (
    (ChartKind.COLUMN, Grouping.SIDE, 3),
    (ChartKind.BAR, Grouping.SIDE, 1),
    (ChartKind.LINE, Grouping.SIDE, 3),
    (ChartKind.AREA, Grouping.STACKED, 3),
    (ChartKind.PIE, Grouping.SIDE, 1),
    (ChartKind.DOUGHNUT, Grouping.SIDE, 1),
)
SHEET = "xl/worksheets/sheet1.xml"
_DATE = (2026, 1, 1, 0, 0, 0)
_DEFLATED = 8
_CATEGORIES = Source("Hoja1!$A$2:$A$7", MONTHS)
_ACROSS, _DOWN = 7, 17


def charted() -> dict[str, bytes]:
    """Las partes del libro: los datos en A1:D7 y seis gráficos debajo, de dos en dos."""
    # Los gruesos del tema de Office, en EMU: Excel no abre un tema sin líneas.
    theme = {"xl/theme/theme1.xml": theme_part((6350, 12700, 19050))}
    links = [("theme", "theme/theme1.xml")]
    parts = build_parts(Book([_rows()], theme, types=_THEME, book_rels=links))
    package = Package({name: Part(data, _DATE, _DEFLATED) for name, data in parts.items()})
    for place, (kind, grouping, count) in enumerate(KINDS):
        chart = editorial(kind, _columns(count), _CATEGORIES, _title(kind), grouping)
        row, column = 9 + place // 2 * (_DOWN + 1), 1 + place % 2 * _ACROSS
        corners = Corner(row, column), Corner(row + _DOWN, column + _ACROSS)
        package = add_chart(package, SHEET, chart, corners)
    return {name: part.data for name, part in package.parts.items()}


_THEME = {"xl/theme/theme1.xml": THEME_TYPE}


def _title(kind: ChartKind) -> str:
    return f"Ventas por ciudad ({kind.value})"


def _columns(count: int) -> list[Column]:
    return [
        Column(
            Source(f"Hoja1!${letter}$1", (name,)), Source(f"Hoja1!${letter}$2:${letter}$7", values)
        )
        for letter, (name, values) in zip("BCD", VALUES.items(), strict=True)
    ][:count]


def _rows() -> str:
    def text(spot: str, words: str) -> str:
        return f'<c r="{spot}" t="inlineStr"><is><t>{words}</t></is></c>'

    head = "".join(text(f"{letter}1", name) for letter, name in zip("BCD", VALUES, strict=True))
    lines = [f'<row r="1">{text("A1", "Mes")}{head}</row>']
    for row, (month, *numbers) in enumerate(zip(MONTHS, *VALUES.values(), strict=True), 2):
        cells = "".join(
            f'<c r="{letter}{row}"><v>{number:g}</v></c>'
            for letter, number in zip("BCD", numbers, strict=True)
        )
        lines.append(f'<row r="{row}">{text(f"A{row}", month)}{cells}</row>')
    return f"<sheetData>{''.join(lines)}</sheetData>"
