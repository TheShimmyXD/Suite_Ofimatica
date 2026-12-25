"""Lo que el banco de Excel no trae: códigos de encabezado, papeles y medidas de la impresora."""

from __future__ import annotations

from datetime import datetime

import pytest

from domain.printing.axis import Axis
from domain.printing.header_text import HeaderFont, PageFacts, header_parts
from domain.printing.page_setup import Margins, PageSetup, paper_dots
from domain.printing.paging import Line, Lines, lay_out
from domain.printing.printer_metrics import printer_metrics
from domain.sheets.styles import Font

FACTS = PageFacts(3, 9, datetime(2026, 12, 5, 8, 7), "Hoja1", "libro.xlsx", "/una/")


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("&D &T", "05/12/2026 08:07"),
        ("&Z&F", "/una/libro.xlsx"),
        ("&A && &P/&N", "Hoja1 & 3/9"),
        ("&P-1", "2"),
        ("&Gimagen", "imagen"),
    ],
)
def test_header_codes(text, said):
    # Sin decir de qué lado, es del centro.
    parts = header_parts(text, FACTS)
    assert "".join(run.text for run in parts.center[0]) == said
    assert parts.left == parts.right == ()


def test_header_fonts():
    line = header_parts('&L&"Arial,Bold Italic"&14&KFF0000uno&B&U dos&Rtres', FACTS)
    (first, second), (third,) = line.left[0], line.right[0]
    wanted = HeaderFont("Arial", 14, bold=True, italic=True, color="FF0000")
    assert (first.text, first.font) == ("uno", wanted)
    assert (second.font.bold, second.font.underline) == (False, "single")
    # Cada lado empieza con la letra normal.
    assert third.font == HeaderFont()


@pytest.mark.parametrize(
    ("setup", "size"),
    [
        (PageSetup(), (5100, 6600)),
        (PageSetup(paper=9), (4961, 7016)),
        (PageSetup(paper=9, is_landscape=True), (7016, 4961)),
        # Uno que no se conoce se toma como carta.
        (PageSetup(paper=999), (5100, 6600)),
    ],
)
def test_paper_size(setup, size):
    assert paper_dots(setup) == size


# Medido en Excel con libros de otra letra normal: fila normal y columna de 64 píxeles.
@pytest.mark.parametrize(
    ("name", "size", "line", "width"),
    [
        ("Calibri", 10, 109, 384),
        ("Calibri", 11, 121, 430),
        ("Calibri", 12, 130, 408),
        ("Arial", 10, 103, 421),
        ("Arial", 11, 114, 408),
    ],
)
def test_metrics_follow_the_normal_font(name, size, line, width):
    metrics = printer_metrics(Font(name=name, size=size))
    assert (metrics.printed_line, metrics.width(64)) == (line, width)


def test_an_axis_counts_both_ways():
    axis = Axis(5, 100, lambda line: 0 if line == 6 else 10 * line)
    assert [axis.start(line) for line in (3, 5, 6, 7, 8)] == [30, 100, 150, 150, 220]


@pytest.mark.parametrize(("point", "line"), [(99.5, 1), (100, 2), (199.5, 2), (900, 4)])
def test_a_point_on_the_start_of_a_line_is_in_it(point, line):
    assert Axis(1, 0, lambda _: 100).reaching(1, point, 4) == line


def test_a_line_exactly_as_long_as_the_page_fits():
    setup = PageSetup(margins=Margins(0, 0, 0, 0))
    columns = Lines([Line(1, 10)], [], frozenset())
    rows = Lines([Line(1, 6000), Line(2, 592), Line(3, 1)], [], frozenset())
    pages = lay_out(setup, [(rows, columns)]).pages
    assert [page.rows.numbers for page in pages] == [(1, 2), (3,)]


# Medido en Excel, Calibri 11: los altos donde cambia el resto sobre seis puntos por píxel.
@pytest.mark.parametrize(
    ("pixels", "dots"),
    [(17, 102), (18, 109), (37, 223), (38, 230), (57, 344), (58, 351), (78, 472), (98, 593)],
)
def test_row_heights_are_rounded_as_excel_does(pixels, dots):
    assert printer_metrics(Font(name="Calibri", size=11)).height(pixels) == dots
