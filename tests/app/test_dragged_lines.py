"""El ratón en los encabezados deja los mismos píxeles que en Excel (grupo mouse del banco)."""

from __future__ import annotations

import pytest

from app.line_sizes import LineSize
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.display import column_pixels, default_row_pixels, height_pixels
from domain.sheets.editing import EditError
from domain.sheets.fonts import measure
from tests.app.test_line_format import EXCEL, is_close, lines, path  # noqa: F401

FITS, FITS_ROWS = LineSize(fits=True), LineSize(fits=True, of_rows=True)
# Lo que la ventana pide en cada caso: web/src/features/workbook/resizing.test.ts comprueba que
# para los arrastres pide justo esto.
ORDERS: dict[str, tuple[str, LineSize]] = {
    "columna": ("B", LineSize(pixels=143)),
    "columnas elegidas con oculta": ("B:E", LineSize(pixels=128)),
    "columna, hasta nada": ("A", LineSize(pixels=0, hides_next=1)),
    "columna, hasta media anterior": ("B", LineSize(pixels=56, hides_next=1)),
    "pasa la oculta, hasta media anterior": ("C", LineSize(pixels=67, hides_next=2)),
    "elegidas, hasta media anterior": ("B:C", LineSize(pixels=0)),
    "fila": ("2", LineSize(pixels=33, of_rows=True)),
    "filas elegidas con oculta": ("4:6", LineSize(pixels=34, of_rows=True)),
    "fila, hasta nada": ("1", LineSize(pixels=0, of_rows=True, hides_next=1)),
    "fila, hasta media anterior": ("2", LineSize(pixels=10, of_rows=True, hides_next=1)),
    "doble clic": ("B", FITS),
    "doble clic en vacia": ("H", FITS),
    "doble clic en elegidas": ("B:C", FITS),
    "doble clic en elegidas con oculta": ("B:E", FITS),
    "doble clic despues de la oculta": ("D", FITS),
    "doble clic en fila": ("3", FITS_ROWS),
    "doble clic en filas elegidas": ("2:4", FITS_ROWS),
    "doble clic en filas con oculta": ("4:6", FITS_ROWS),
    "doble clic despues de la fila oculta": ("5", FITS_ROWS),
}


def pixels(book: OpenWorkbook) -> dict[str, list[int]]:
    """Lo que miden las columnas y las filas que anota el banco."""
    sheet, font = book.sheet(0), measure(book.info.normal_font)
    usual, rows = default_row_pixels(sheet, font), []
    for row in range(1, 11):
        item = sheet.row_formats.get(row)
        shown = usual if item is None or item.height is None else height_pixels(item.height)
        rows.append(0 if sheet.is_row_hidden(row) else shown)
    return {
        "columns": [column_pixels(sheet, column, font) for column in range(1, 10)],
        "rows": rows,
    }


@pytest.fixture
def book(path) -> OpenWorkbook:  # noqa: F811
    return open_workbook(path)


@pytest.mark.parametrize("name", ORDERS)
def test_the_mouse_leaves_the_sizes_of_excel(name, book):
    before, (area, size) = pixels(book), ORDERS[name]
    wanted, start = EXCEL["mouse"][name], EXCEL["mouse"]["nada"]
    change = book.resize_lines(0, lines(area), size)
    after = pixels(book)
    assert before["columns"] == start["columns"] and before["rows"] == start["rows"]
    assert after["columns"] == wanted["columns"]
    for row, (found, excel) in enumerate(zip(after["rows"], wanted["rows"], strict=True), 1):
        # Al autoajustar, las filas 3 a 6 de la muestra admiten hasta 2 píxeles.
        assert found == excel or (size.fits and is_close(name, str(row), found, excel))

    book.put_back(0, change.before)
    assert pixels(book) == before
    book.put_back(0, change.after)
    assert pixels(book) == after


@pytest.mark.parametrize(
    "size",
    [
        LineSize(hidden=True, hides_next=1),
        LineSize(pixels=5, hides_next=-1),
        LineSize(pixels=5, hides_next=20_000),
    ],
)
def test_a_wrong_drag_changes_nothing(size, book):
    before = pixels(book)
    with pytest.raises(EditError):
        book.resize_lines(0, lines("B"), size)
    assert pixels(book) == before
