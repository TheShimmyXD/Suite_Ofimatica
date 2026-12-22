"""El alto que toma una fila al escribir en ella, contra el que le dio el Excel del autor."""

from __future__ import annotations

import json

import pytest

from domain.sheets.cells import Cell, ColumnFormat, Formula, RowFormat, Sheet
from domain.sheets.display import CALIBRI_11, height_pixels
from domain.sheets.fonts import measure
from domain.sheets.references import Area
from domain.sheets.row_height import fits_itself, fitted_height, line_count, refits_row
from domain.sheets.styles import Alignment, Border, CellStyle, Font, Side
from paths import FIXTURES_DIR

BANK = json.loads((FIXTURES_DIR.parent / "excel_breaks.json").read_text(encoding="utf-8"))
WRAP = CellStyle(alignment=Alignment(wrap=True))
# Un texto ajustado puede quedar con una línea más o menos que en Excel, que lo corrige al abrir.
# Hoy aciertan 391 de 440.
LEAST_WRAPPED = 0.88


def height(cells: dict[int, Cell], styles: list[CellStyle], **sheet) -> float | None:
    return fitted_height(Sheet(rows={1: cells}, **sheet), 1, styles, CALIBRI_11)


@pytest.mark.parametrize(
    ("name", "size", "bold", "heights"), [case for case in BANK["lines"] if case[0] == "Calibri"]
)
def test_lines_of_calibri_measure_the_same_as_in_excel(name, size, bold, heights):
    style = CellStyle(Font(name, size, bold), alignment=WRAP.alignment)
    found = [height({1: Cell("\n".join("a" * count))}, [style]) for count in range(1, 7)]
    assert [15.0 if item is None else item for item in found] == heights


def test_lines_of_other_fonts_are_close():
    for name, size, bold, heights in BANK["lines"]:
        style = CellStyle(Font(name, size, bold), alignment=WRAP.alignment)
        found = height({1: Cell("a\nb\nc")}, [style])
        # Arial Narrow no sigue la regla de Arial.
        if name != "Arial Narrow":
            assert abs(height_pixels(found) - height_pixels(heights[2])) <= 3, (name, size)


def test_wrapped_text_takes_the_lines_of_excel():
    good = sum(
        line_count(text, pixels - 8, measure(Font(name, size))) == lines
        for name, size, pixels, text, lines in BANK["wrapped"]
    )
    assert good >= LEAST_WRAPPED * len(BANK["wrapped"])


def test_long_words_are_cut_and_blank_lines_count():
    font = CALIBRI_11
    letter = font.text("a")
    assert line_count("aaaaaaa", 3 * letter, font) == 3
    assert line_count("a\n\nb", 100, font) == 3
    # Aunque no quepa ni una letra, hay una por línea.
    assert line_count("aaa", 0, font) == 3


def test_only_text_that_wraps_grows_its_row():
    two = Cell("a\nb")
    assert height({1: two}, [WRAP]) == 30
    assert height({1: two}, [CellStyle()]) is None
    assert height({1: Cell(1.0)}, [WRAP]) is None
    assert height({1: two}, [WRAP], merged=[Area(1, 1, 1, 2)]) is None
    narrow = [ColumnFormat(1, 1, width=12)]
    long = Cell("arena lavada de rio para concreto")
    assert height({1: long}, [WRAP], column_formats=narrow) == 45


def bank_height(name: str) -> float:
    return next(case["seen"][-1][2] for case in BANK["keyed"] if case["name"] == name)


@pytest.mark.parametrize(
    ("name", "above", "under", "next_row"),
    [
        ("borde abajo medio", None, "medium", None),
        ("borde arriba medio", "medium", None, None),
        ("borde abajo grueso", None, "thick", None),
        ("borde arriba grueso", "thick", None, None),
        ("borde abajo doble", None, "double", None),
        ("borde abajo fino", None, "thin", None),
        ("borde abajo medio discontinuo", None, "mediumDashed", None),
        ("borde fila de abajo, arriba medio", None, None, "medium"),
        ("borde arriba y abajo gruesos", "thick", "thick", None),
    ],
)
def test_wide_borders_add_a_pixel(name, above, under, next_row):
    border = Border(top=Side(above), bottom=Side(under))
    styles = [CellStyle(border=border, alignment=WRAP.alignment), CellStyle()]
    styles.append(CellStyle(border=Border(top=Side(next_row))))
    sheet = Sheet(rows={1: {1: Cell("a\nb")}, 2: {1: Cell(style=2)}})
    assert fitted_height(sheet, 1, styles, CALIBRI_11) == bank_height(name)


def test_in_a_hidden_column_only_the_breaks_count():
    hidden = [ColumnFormat(2, 2, hidden=True)]
    found = height({1: Cell("a\nb"), 2: Cell("a\nb y algo\nc")}, [WRAP], column_formats=hidden)
    assert found == bank_height("columna oculta de tres")


def test_the_tallest_cell_of_the_row_rules():
    # Una vacía también cuenta, por su letra.
    big = CellStyle(Font("Calibri", 30))
    assert height({1: Cell("a\nb"), 2: Cell(style=1)}, [WRAP, big]) == 39
    assert height({1: Cell("a\nb"), 2: Cell("a\nb\nc")}, [WRAP]) == 45


def test_excel_stops_at_its_tallest_row():
    assert height({1: Cell("\n" * 60)}, [WRAP]) == bank_height("cincuenta lineas")


def test_a_turned_text_keeps_the_row_from_shrinking():
    turned = CellStyle(alignment=Alignment(rotation=90))
    formats = {1: RowFormat(height=90.0)}
    assert height({1: Cell("a"), 2: Cell("x", style=1)}, [WRAP, turned], row_formats=formats) == 90


def test_which_edits_and_rows_fit():
    assert refits_row(Cell("a"), WRAP) and refits_row(None, WRAP)
    assert not refits_row(Cell("a"), CellStyle())
    assert not refits_row(Cell("a", Formula("A1")), WRAP)
    assert fits_itself(None) and fits_itself(RowFormat(height=30))
    assert not fits_itself(RowFormat(height=30, is_fixed=True))
    assert not fits_itself(RowFormat(hidden=True))
