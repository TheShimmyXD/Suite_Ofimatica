"""Los dibujos del libro drawings.xlsx, que Excel abre y pinta sin reparar nada."""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain.sheets.drawings import Corner, Frame, Outline, Picture
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from services.ooxml.drawing_reader import lies_down, read_drawings
from services.ooxml.package import Package

SHEET = "xl/worksheets/sheet1.xml"
DRAWING = "xl/drawings/drawing1.xml"
IMAGE = "xl/media/image1.png"


@pytest.fixture(scope="module")
def package() -> Package:
    return read_workbook(FIXTURES_DIR / "drawings.xlsx")


@pytest.fixture(scope="module")
def drawings(package):
    return read_drawings(package, SHEET)


def edited(package: Package, old: bytes, new: bytes) -> Package:
    """El mismo libro con un cambio en su dibujo."""
    part = package.parts[DRAWING]
    assert old in part.data
    changed = replace(part, data=part.data.replace(old, new, 1))
    return Package({**package.parts, DRAWING: changed})


def shape_with(drawings, text: str):
    for shape in (shape for drawing in drawings for shape in drawing.shapes):
        if shape.text and text in shape.text.paragraphs[0].runs[0].text:
            return shape
    raise AssertionError(text)


def test_sheet_without_drawings():
    assert read_drawings(read_workbook(FIXTURES_DIR / "cells.xlsx"), SHEET) == ()


def test_a_chart_is_not_drawn_yet():
    assert read_drawings(read_workbook(FIXTURES_DIR / "charts.xlsx"), SHEET) == ()


def test_hidden_objects_are_left_out(package, drawings):
    assert package.parts[DRAWING].data.count(b"Anchor><xdr:from>") == len(drawings) + 1


def test_anchor_of_one_cell_brings_its_size(drawings):
    assert drawings[0].start == Corner(2, 2)
    assert (drawings[0].end, drawings[0].size) == (None, (120, 80))
    assert drawings[0].shapes[0].picture == Picture(IMAGE)


def test_anchor_of_two_cells(drawings):
    assert drawings[1].start == Corner(2, 4, down=5, right=10)
    assert (drawings[1].end, drawings[1].size) == (Corner(6, 6, down=10, right=20), None)


def test_cropped_picture(drawings):
    assert drawings[2].shapes[0].picture.crop == (0.25, 0.1, 0.25, 0.1)


def test_group_places_each_picture_inside(drawings):
    big, small = drawings[4].shapes
    assert big.frame == Frame(0, 0, 0.6, 1)
    assert small.frame == Frame(0.7, 0.25, 0.3, 0.5)


def test_group_inside_a_group():
    outer, inner = Frame(0.5, 0, 0.5, 1), Frame(0.5, 0.5, 0.5, 0.5)
    assert outer.inner(inner) == Frame(0.75, 0.5, 0.25, 0.5)


def test_turned_and_flipped(drawings):
    assert drawings[5].shapes[0].degrees == 90
    turned = drawings[6].shapes[0]
    assert (turned.degrees, turned.flip_across, turned.flip_down) == (30, True, False)


@pytest.mark.parametrize(
    ("angle", "expected"),
    [(0, False), (44, False), (45, True), (90, True), (135, False), (270, True), (350, False)],
)
def test_lies_down(angle, expected):
    assert lies_down(angle) is expected


# Los colores son los píxeles que pintó Excel 2024 (2026-12-22).
def test_style_of_the_theme(drawings):
    shape = shape_with(drawings, "Redondeado")
    assert (shape.kind, shape.fill) == ("roundRect", "#4472c4")
    assert shape.outline == Outline(pytest.approx(4 / 3), "#2f528f")
    assert shape.text.paragraphs[0].runs[0].color == "#ffffff"


def test_own_colors_win_over_the_style(drawings):
    shape = shape_with(drawings, "Un texto largo")
    assert (shape.fill, shape.outline) == ("#f8cbad", Outline(3, "#2e75b6"))
    assert (shape.text.anchor, shape.text.paragraphs[0].align) == ("b", "r")


def test_gradient(drawings):
    gradient = next(s.gradient for d in drawings for s in d.shapes if s.gradient)
    assert gradient.degrees == 90
    assert gradient.stops == ((0, "#ffffff"), (0.5, "#70ad47"), (1, "#1f3864"))


def test_transparent_fill_without_outline(drawings):
    shape = next(s for d in drawings for s in d.shapes if s.fill == "#ff000066")
    assert shape.outline is None


def test_text_of_several_looks(drawings):
    title, line, last = shape_with(drawings, "Título").text.paragraphs
    assert (title.runs[0].bold, title.runs[0].size) == (True, pytest.approx(14 * 4 / 3))
    assert [(run.text, run.italic) for run in line.runs] == [
        ("Una línea ", False),
        ("con cursiva", True),
    ]
    assert last.align == "ctr"
    assert [run.text for run in last.runs] == ["al centro", "\n", "y otra"]
    assert last.runs[0].underline


def test_text_that_does_not_wrap(drawings):
    box = shape_with(drawings, "Sin partir").text
    assert (box.wrap, box.clips) == (False, (False, False))
    assert box.margins == (9.6, 4.8, 9.6, 4.8)


# En la foto de Excel, el texto sin partir mide 221 píxeles: 11 puntos son 222,6 y 10, 202,4.
def test_text_without_size_is_of_eleven_points(drawings):
    assert shape_with(drawings, "Sin tamaño").text.paragraphs[0].runs[0].size == pytest.approx(
        11 * 4 / 3
    )


def test_an_object_that_is_not_understood_does_not_hide_the_rest(package, drawings):
    broken = edited(package, b"<xdr:col>1</xdr:col>", b"<xdr:col>1in</xdr:col>")
    assert read_drawings(broken, SHEET) == drawings[1:]


def test_fills_hidden_in_an_extension_are_ignored(package, drawings):
    hidden = (
        b'<a:extLst><a:ext uri="x"><hiddenFill><a:solidFill><a:srgbClr val="FFFFFF"/>'
        b"</a:solidFill></hiddenFill></a:ext></a:extLst></xdr:spPr></xdr:pic>"
    )
    assert read_drawings(edited(package, b"</xdr:spPr></xdr:pic>", hidden), SHEET) == drawings
