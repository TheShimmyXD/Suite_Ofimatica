"""El libro nuevo por dentro. Que Excel lo abra igual lo mide juez/nuevo.py."""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO

from openpyxl import load_workbook

from services.ooxml.blank_book import blank_book
from services.ooxml.core_properties import read_saved_at
from services.ooxml.package import read_package

NOW = datetime(2026, 12, 23, 17, 30, tzinfo=UTC)
# Como los ve Excel 2024 con juez/nuevo.py --mirar: tamaño, negrita, cursiva, arriba y abajo.
SEEN = {
    "Normal": (11, False, False, None, None),
    "Título": (14, True, False, None, None),
    "Total": (11, True, False, "thin", "medium"),
    "Encabezado de tabla": (11, True, False, "medium", "thin"),
    "Última fila": (11, False, False, None, "medium"),
    "Nota": (9, False, True, None, None),
}


def opened():
    return load_workbook(BytesIO(blank_book(NOW).to_bytes()))


def test_one_empty_sheet_without_gridlines():
    book = opened()
    (sheet,) = book.worksheets
    assert (sheet.title, sheet.sheet_view.showGridLines) == ("Hoja1", False)
    assert [cell.value for row in sheet.iter_rows() for cell in row if cell.value is not None] == []


def test_styles_are_the_ones_excel_shows():
    found = {}
    # openpyxl no deja leer sus estilos con nombre de otra forma.
    for style in opened()._named_styles:
        font, border = style.font, style.border
        assert (font.name, font.color.theme, style.fill.fill_type) == ("Calibri", 1, None)
        assert (border.left.style, border.right.style) == (None, None)
        found[style.name] = (font.sz, font.b, font.i, border.top.style, border.bottom.style)
    assert found == SEEN


def test_applying_a_style_keeps_the_number_format():
    text = blank_book(NOW).parts["xl/styles.xml"].data.decode()
    looks = text[text.index("<cellStyleXfs") : text.index("</cellStyleXfs>")].split("<xf ")[2:]
    assert len(looks) == len(SEEN) - 1
    assert all('applyNumberFormat="0"' in look for look in looks)
    # Los que ponen reglas las aplican; el título y la nota dejan los bordes que haya.
    assert ['applyBorder="0"' in look for look in looks] == [True, False, False, False, True]


def test_date_and_same_book_each_time():
    assert read_saved_at(blank_book(NOW)) == NOW
    assert blank_book(NOW).digest() == blank_book(NOW).digest()
    assert read_package(blank_book(NOW).to_bytes()) == blank_book(NOW)
