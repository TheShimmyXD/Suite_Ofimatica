"""El lienzo del PDF: qué instrucciones quedan escritas en la página."""

from __future__ import annotations

import re
import zlib

import pytest

from domain.printing.box import Box
from domain.printing.letters import Letter
from services.printing import pdf_canvas
from services.printing.font_files import line_parts, own_font
from services.printing.pdf_canvas import FontBook, PdfCanvas
from tests.fixtures.drawn_book import quarters

LETTER = Letter("Calibri", 92)
BOX = Box(100, 200, 300, 400)


def raw(draw) -> bytes:
    canvas = PdfCanvas("prueba")
    with canvas.page(5100, 6600):
        draw(canvas)
    return canvas.finish()


def strokes(draw) -> str:
    """Las instrucciones de la única página."""
    data = raw(draw)
    number = re.search(rb"/Contents (\d+) 0 R", data)[1]
    head = re.search(rb"\n" + number + rb" 0 obj\s*(<<.*?>>)\s*stream\r?\n", data, re.S)
    body = data[head.end() : data.index(b"endstream", head.end())]
    return zlib.decompress(body).decode("latin-1")


def alphas(data: bytes) -> set[str]:
    """Las transparencias de relleno que usa el archivo."""
    return {found.decode() for found in re.findall(rb"/ca ([\d.]+)", data)}


def test_a_page_has_the_size_of_the_paper():
    data = raw(lambda canvas: canvas.fill(BOX, "#000000"))
    assert re.search(rb"/MediaBox \[ 0 0 612 792 \]", data)


def test_the_same_drawing_gives_the_same_file():
    def draw(canvas):
        canvas.text("Año", 100, 200, LETTER, "#102030")

    data = raw(draw)
    assert data == raw(draw)
    # Ni quién lo hizo ni con qué.
    assert b"anonymous" not in data


def test_a_transparent_color_keeps_its_color():
    assert "1 0 0 rg" in strokes(lambda canvas: canvas.fill(BOX, "#ff000066"))
    assert alphas(raw(lambda canvas: canvas.fill(BOX, "#ff000066"))) == {".4"}
    assert alphas(raw(lambda canvas: canvas.fill(BOX, "#ff0000"))) <= {"1"}


def test_a_picture_is_not_transparent_after_a_transparent_shape():
    def draw(canvas):
        canvas.fill(BOX, "#ff000066")
        assert canvas.picture(quarters(), BOX)

    text = strokes(draw)
    # La última transparencia puesta antes de la imagen es la entera.
    state = re.findall(r"/(\w+) gs", text[: text.index(" Do")])[-1]
    assert re.search(rb"/" + state.encode() + rb"\s*<<[^>]*/ca 1\b", raw(draw))


@pytest.mark.parametrize(("kind", "curves"), [("rect", 0), ("ellipse", 4), ("roundRect", 4)])
def test_a_gradient_is_cut_to_its_shape(kind, curves):
    stops = [(0.0, "#ffffff"), (1.0, "#000000")]
    text = strokes(lambda canvas: canvas.shade(BOX, 90, stops, kind, radius=20))
    clip = text[: re.search(r"W\*? n", text).start()]
    assert len(re.findall(r" c\b", clip)) == curves
    assert " sh" in text


def test_a_gradient_with_one_transparency_keeps_it_and_with_several_goes_over_the_paper():
    same = [(0.0, "#ff000080"), (1.0, "#0000ff80")]
    mixed = [(0.0, "#ff000080"), (1.0, "#0000ff")]
    assert ".501961" in alphas(raw(lambda canvas: canvas.shade(BOX, 0, same)))
    assert alphas(raw(lambda canvas: canvas.shade(BOX, 0, mixed))) <= {"1"}


def test_a_broken_picture_says_so():
    results = []
    raw(lambda canvas: results.append(canvas.picture(b"nada", BOX)))
    assert results == [False]


def test_letters_take_whole_dots_of_the_printer():
    book = FontBook()
    # Calibri 11 a 600 puntos por pulgada: una cifra, 0,5068 de 92.
    assert book.width("0", LETTER) == 47
    assert book.width("00", LETTER) == 94
    assert (book.ascent(LETTER), book.descent(LETTER)) == (88, 25)


def test_a_missing_sign_comes_from_another_letter():
    book = FontBook()
    pieces = book.pieces("a\u2713b", LETTER)
    assert "".join(text for _, text in pieces) == "a\u2713b"
    assert pieces[0][0] == pieces[-1][0]


def test_an_unknown_family_uses_the_letter_of_the_suite(monkeypatch):
    monkeypatch.setattr(pdf_canvas, "font_file", lambda *_: None)
    pdf_canvas._registered.cache_clear()
    try:
        assert FontBook().pieces("a", Letter("Una que no existe", 92)) == (
            ("suite-Carlito-Regular", "a"),
        )
    finally:
        for cached in (pdf_canvas._registered, pdf_canvas._font_with, pdf_canvas._pieces):
            cached.cache_clear()


def test_a_text_is_squeezed_to_its_room():
    wide = strokes(lambda canvas: canvas.text("0000", 0, 100, LETTER, "#000000"))
    thin = strokes(lambda canvas: canvas.text("0000", 0, 100, LETTER, "#000000", most=94))
    assert "1 0 0 -1 0 100 cm" in wide
    assert ".5 0 0 -1 0 100 cm" in thin


@pytest.mark.parametrize("bold", [False, True])
@pytest.mark.parametrize("italic", [False, True])
def test_the_letters_of_the_suite_measure_like_calibri(bold, italic):
    ascent, descent = line_parts(own_font(bold, italic))
    assert (round(ascent, 3), round(descent, 3)) == (0.952, 0.269)
