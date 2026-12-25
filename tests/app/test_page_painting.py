"""Lo que se dibuja en cada página, contra lo que dibuja Excel (juez/impresion.py)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pytest

import app.printing
from app.printing import PrintError, export_pdf, print_sheets
from app.workbooks import open_workbook
from domain.printing.box import Box
from domain.printing.letters import Letter
from paths import FIXTURES_DIR
from services.printing.pdf_canvas import FontBook, PdfCanvas
from tests.fixtures.printed_book import BOXED, FILLED, printed
from tests.fixtures.printed_book import SHEETS as PRINTED
from tests.fixtures.printed_drawings import at_scale
from tests.fixtures.xlsx_package import Book, build_parts, write_book


def bank(name: str) -> dict:
    return json.loads((FIXTURES_DIR.parent / f"{name}.json").read_text(encoding="utf-8"))


TEXTS = bank("excel_page_texts")["scales"]
DRAWN = bank("excel_page_drawings")["sheets"]
EXCEL_PAGES = bank("excel_pages")["sheets"]
PRINTED_STYLES = printed().parts["xl/styles.xml"]
# Un texto de Excel puede caer hasta estos puntos de 600 por pulgada más allá: 0,42 y 0,25 mm. El que
# más baja es un título centrado en una combinada.
ACROSS, DOWN = 10, 6
# "-" en una celda contable: Excel deja a su derecha dos cifras en blanco y la suite, dos espacios.
SHORT_BLANKS = "-"
_NOW = datetime(2026, 1, 2)


class Recorder(PdfCanvas):
    """El lienzo de siempre, que además recuerda qué se le pidió en cada página."""

    pages: list[dict[str, list]]

    def __init__(self, title: str) -> None:
        super().__init__(title)
        self.pages, self._clips = [], []
        Recorder.last = self

    @contextmanager
    def page(self, width: int, height: int) -> Iterator[None]:
        self.pages.append(
            {
                "size": [width, height],
                "texts": [],
                "fills": [],
                "lines": [],
                "shapes": [],
                "clips": [],
            }
        )
        with super().page(width, height):
            yield

    @contextmanager
    def clipped(self, box: Box, kind: str = "rect", radius: float = 0) -> Iterator[None]:
        self.pages[-1]["clips"].append(box)
        self._clips.append(box)
        with super().clipped(box, kind, radius):
            yield
        self._clips.pop()

    def text(
        self, text: str, left: float, base: float, letter: Letter, color: str, most: float = 0
    ) -> None:
        self.pages[-1]["texts"].append((text, left, base, letter, color))
        # Con qué recorte se escribió: el más de adentro.
        self.pages[-1].setdefault("cuts", []).append(self._clips[-1] if self._clips else None)
        super().text(text, left, base, letter, color, most)

    def fill(self, box: Box, color: str) -> None:
        self.pages[-1]["fills"].append((box, color))
        super().fill(box, color)

    def line(self, start, end, width, color, dash: Sequence[float] = ()) -> None:
        self.pages[-1]["lines"].append((start, end, width, color, tuple(dash)))
        super().line(start, end, width, color, dash)

    def shape(self, kind, box, *, fill=None, line=None, radius=0) -> None:
        self.pages[-1]["shapes"].append((kind, box, fill, line))
        super().shape(kind, box, fill=fill, line=line, radius=radius)


@pytest.fixture
def recorded(monkeypatch):
    """Las páginas de unas hojas de un fixture o de un archivo; sin decir cuáles, de todas."""
    monkeypatch.setattr(app.printing, "PdfCanvas", Recorder)

    def record(source: str | Path, *indexes: int) -> list[dict[str, list]]:
        path = source if isinstance(source, Path) else FIXTURES_DIR / f"{source}.xlsx"
        book = open_workbook(path)
        export_pdf(book, indexes or range(len(book.info.sheets)), "prueba", _NOW)
        return Recorder.last.pages

    return record


@pytest.mark.parametrize("scale", TEXTS)
def test_texts_go_where_excel_puts_them(recorded, tmp_path, scale):
    source = FIXTURES_DIR / "styles.xlsx"
    if scale != "100":
        source = tmp_path / "styles.xlsx"
        source.write_bytes(at_scale((FIXTURES_DIR / "styles.xlsx").read_bytes(), int(scale)))
    pages, theirs = recorded(source, 0), TEXTS[scale]
    assert len(pages) == len(theirs)
    far = [
        (number, text, x, y)
        for number, (page, seen) in enumerate(zip(pages, theirs, strict=True))
        for text, x, y, size in seen
        if text != SHORT_BLANKS
        and 0 <= x < page["size"][0]
        and not _is_said(page, text, x, y, size, ACROSS)
    ]
    assert far == []


def _is_said(page: dict[str, list], text: str, x: float, y: float, size: int, across: int) -> bool:
    for said, left, base, letter, _ in page["texts"]:
        if said.strip() == text:
            # Dónde empieza lo que se ve, sin los espacios de delante.
            blanks = said[: len(said) - len(said.lstrip())]
            left += FontBook().width(blanks, letter)
            if abs(left - x) <= across and abs(base - y) <= DOWN and abs(letter.size - size) <= 1:
                return True
    return False


@pytest.mark.parametrize("name", [name for name in PRINTED if name.startswith("header")])
def test_headers_go_where_excel_puts_them(recorded, name):
    pages, theirs = recorded("printing", list(PRINTED).index(name)), EXCEL_PAGES[name]
    for page, seen in zip(pages, theirs, strict=True):
        for text, x, y, size in seen["texts"]:
            assert _is_said(page, text.strip(), x, y, size, 5), text


# Un dibujo girado no llega como rectángulo.
@pytest.mark.parametrize("name", [name for name in DRAWN if name != "used_turned"])
def test_drawings_go_where_excel_puts_them(recorded, name):
    pages, seen = recorded("printed_drawings", list(DRAWN).index(name)), DRAWN[name]
    assert len(pages) == len(seen["pages"])
    for page, theirs in zip(pages, seen["pages"], strict=True):
        boxes = [box for _, box, fill, _ in page["shapes"] if fill is not None]
        assert len(boxes) == len(theirs)
        for box, place in zip(boxes, theirs, strict=True):
            for mine, excel in zip((box.left, box.top, box.width, box.height), place, strict=True):
                assert abs(mine - excel) <= 2


@pytest.mark.parametrize("name", [name for name in DRAWN if DRAWN[name]["last"]])
def test_the_printed_cells_reach_the_drawings(name):
    book = open_workbook(FIXTURES_DIR / "printed_drawings.xlsx")
    (sheet,) = print_sheets(book, [list(DRAWN).index(name)])
    page = sheet.layout.pages[-1]
    assert [page.rows.numbers[-1], page.columns.numbers[-1]] == DRAWN[name]["last"]
    assert (page.rows.numbers[0], page.columns.numbers[0]) == (1, 1)


def test_a_drawing_is_cut_at_the_margin_and_not_at_the_first_cell(recorded):
    (page,) = recorded("printed_drawings", list(DRAWN).index("corner"))
    # Con el contorno entero: el papel útil empieza 8 puntos antes que las celdas.
    assert Box(420, 450, 2158, 1218) in page["clips"]


def test_black_and_white(recorded):
    (page,) = recorded("printed_drawings", list(DRAWN).index("black"))
    ((_, _, fill, _), (_, _, _, line)) = page["shapes"]
    assert (fill, line[1]) == ("#ffffff", "#000000")


def test_headings_have_their_frame(recorded):
    (page,) = recorded("printed_drawings", list(DRAWN).index("place_headings"))
    drawn = {(box.left, box.top, box.width, box.height) for box, _ in page["fills"]}
    # Lo que dibuja Excel: arriba, izquierda, abajo y derecha, y las dos líneas de las celdas.
    # Las columnas suman 430 puntos cada una; las filas, 121.
    right, bottom = 428 + 173 + 5 * 430, 458 + 11 * 121
    assert {
        (420, 450, right - 420, 8),
        (420, 450, 8, bottom - 450),
        (420, bottom - 8, right - 420, 8),
        (right - 8, 450, 8, bottom - 450),
    } <= drawn
    said = [text for text, *_ in page["texts"]]
    assert said[-15:] == [*map(str, range(1, 11)), *"ABCDE"]


def write(
    path: Path, options: str = "", setup: str = "", after: str = "", beside: str = ""
) -> Path:
    """
    Dos filas: un texto en A1 que se sale, B2 con relleno amarillo, y C2 y D2 con borde. beside va
    después de A1 y after, al final de la hoja.
    """
    styles = PRINTED_STYLES
    body = (
        '<sheetFormatPr defaultRowHeight="15"/><sheetData>'
        '<row r="1"><c r="A1" t="inlineStr"><is><t>un texto que se sale de su celda</t></is></c>'
        f"{beside}</row>"
        f'<row r="2"><c r="B2" s="{FILLED}"/><c r="C2" s="{BOXED}"/><c r="D2" s="{BOXED}"/></row>'
        f'</sheetData>{options}<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75"'
        f' header="0.3" footer="0.3"/><pageSetup paperSize="1"{setup}/>{after}'
    )
    write_book(path, build_parts(Book([body], {"xl/styles.xml": styles})))
    return path


def test_fills_and_borders(recorded, tmp_path):
    (page,) = recorded(write(tmp_path / "libro.xlsx"))
    # B2 empieza en 428 + 430 y 458 + 121; todo relleno va 4 puntos antes que su celda.
    assert page["fills"] == [(Box(854, 575, 431, 122), "#ffff00")]
    lines = {(start, end) for start, end, *_ in page["lines"]}
    top, bottom = 579 - 4, 700 - 4
    # La línea entre C2 y D2 se dibuja una vez.
    assert lines == {
        ((1280, top), (1718, top)), ((1710, top), (2148, top)),
        ((1280, bottom), (1718, bottom)), ((1710, bottom), (2148, bottom)),
        ((1284, 571), (1284, 700)), ((1714, 571), (1714, 700)), ((2144, 571), (2144, 700)),
    }  # fmt: skip
    assert {(width, color, dash) for *_, width, color, dash in page["lines"]} == {
        (8, "#000000", ())
    }


def test_a_long_text_goes_over_the_empty_cells(recorded, tmp_path):
    (page,) = recorded(write(tmp_path / "libro.xlsx"))
    ((text, left, _, _, color),) = page["texts"]
    assert (text, left, color) == ("un texto que se sale de su celda", 440, "#000000")
    width = FontBook().width(text, page["texts"][0][3])
    # Se recorta más allá de donde termina, no en su celda, que acaba en 858.
    (cut,) = page["cuts"]
    assert cut.left == 428
    assert cut.right > 440 + width > 858


def test_a_long_text_goes_on_in_the_next_page(recorded, tmp_path):
    breaks = (
        '<colBreaks count="1" manualBreakCount="1"><brk id="1" max="1048575" man="1"/></colBreaks>'
    )
    first, second = recorded(write(tmp_path / "libro.xlsx", after=breaks))
    ((text, left, *_),), ((same, moved, *_),) = first["texts"], second["texts"]
    # La página 2 empieza en B: el texto de A1 empieza una columna antes y se corta en el margen.
    assert (text, moved) == (same, left - 430)
    assert second["clips"][1].left == 428


def test_a_text_is_cut_at_a_cell_with_something(recorded, tmp_path):
    (page,) = recorded(write(tmp_path / "libro.xlsx", beside='<c r="B1"><v>5</v></c>'))
    cuts = {text: cut for (text, *_), cut in zip(page["texts"], page["cuts"], strict=True)}
    # Sin la línea de la cuadrícula, que mide 8.
    assert cuts["un texto que se sale de su celda"].right == 858 - 8


def test_the_grid_and_black_and_white_cells(recorded, tmp_path):
    options = '<printOptions gridLines="1"/>'
    (page,) = recorded(write(tmp_path / "libro.xlsx", options, ' blackAndWhite="1"'))
    # Dos filas y cuatro columnas: tres y cinco líneas, y ningún relleno.
    tall = [box for box, _ in page["fills"] if box.width == 1]
    wide = [box for box, _ in page["fills"] if box.height == 1]
    assert (len(tall), len(wide), len(page["fills"])) == (5, 3, 8)
    assert {color for _, color in page["fills"]} == {"#000000"}


def test_draft_and_unprinted_sheets_keep_their_cells(recorded):
    for name in ("draft", "not_printed"):
        (page,) = recorded("printed_drawings", list(DRAWN).index(name))
        assert page["shapes"] == []
        assert "A1" in [text for text, *_ in page["texts"]]


def test_pages_are_numbered_from_one_sheet_to_the_next(recorded):
    first, second = (list(PRINTED).index(name) for name in ("header_many", "header"))
    pages = recorded("printing", first, second)
    count, before = len(pages), len(EXCEL_PAGES["header_many"])
    said = [text for text, *_ in pages[before]["texts"]]
    assert f"pag {before + 1} de {count}" in said


def test_nothing_to_print_says_so():
    book = open_workbook(FIXTURES_DIR / "printing.xlsx")
    with pytest.raises(PrintError):
        export_pdf(book, [], "prueba")


def test_the_same_book_gives_the_same_file():
    book = open_workbook(FIXTURES_DIR / "drawings.xlsx")
    first, second = (export_pdf(book, [0], "prueba", _NOW) for _ in range(2))
    assert first == second
    assert first.startswith(b"%PDF-")
