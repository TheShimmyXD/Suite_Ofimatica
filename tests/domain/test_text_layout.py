"""Cómo se parte y se coloca un texto en el papel, con una letra en que todo mide lo mismo."""

from __future__ import annotations

import pytest

from domain.printing.box import Box
from domain.printing.letters import Letter
from domain.printing.text_layout import Piece, Placement, is_low, lines_of, margin_of, width_of

LETTER = Letter("Calibri", 90)
BOX = Box(100, 200, 1000, 400)


class EvenRuler:
    """Cada signo ocupa la tercera parte del tamaño; sube 3/4 y baja 1/4."""

    def width(self, text: str, letter: Letter) -> float:
        return len(text) * letter.size / 3

    def ascent(self, letter: Letter) -> int:
        return letter.size * 3 // 4

    def descent(self, letter: Letter) -> int:
        return letter.size // 4


RULER = EvenRuler()


def split(text: str, room: float | None) -> list[str]:
    lines = lines_of([Piece(text, LETTER)], RULER, room, LETTER)
    return ["".join(piece.text for piece in line.pieces) for line in lines]


# Cada signo mide 30.
@pytest.mark.parametrize(
    ("text", "room", "lines"),
    [
        ("uno dos tres", None, ["uno dos tres"]),
        ("uno\ndos", None, ["unodos"]),
        ("uno dos tres", 210, ["uno dos", "tres"]),
        # El espacio del final no cuenta para saber si cabe.
        ("uno dos tres", 90, ["uno", "dos", "tre", "s"]),
        ("abcdefgh", 90, ["abc", "def", "gh"]),
        ("uno\ndos", 1000, ["uno", "dos"]),
        ("uno\r\n\r\ndos", 1000, ["uno", "", "dos"]),
        # Aunque no quepa ni una letra, cada línea lleva una.
        ("ab", 1, ["a", "b"]),
    ],
)
def test_lines(text, room, lines):
    assert split(text, room) == lines


def test_only_the_last_line_of_a_paragraph_ends_it():
    lines = lines_of([Piece("uno dos\ntres", LETTER)], RULER, 100, LETTER)
    assert [line.ends for line in lines] == [False, True, False, True]


def test_a_line_is_as_tall_as_its_biggest_letter():
    pieces = [Piece("uno ", LETTER), Piece("dos", LETTER.resized(180))]
    (line,) = lines_of(pieces, RULER, None, LETTER)
    assert (line.ascent, line.descent, line.width) == (135, 45, 4 * 30 + 3 * 60)
    # Una línea vacía mide lo que la letra normal.
    (empty,) = lines_of([Piece("", LETTER.resized(180))], RULER, None, LETTER)
    assert (empty.ascent, empty.width) == (67, 0)


def test_scripts_are_smaller_and_leave_the_line():
    high, low = (Piece("2", LETTER, script=kind) for kind in ("superscript", "subscript"))
    assert high.drawn.size == low.drawn.size == 60
    assert (high.rise, round(low.rise, 1), Piece("2", LETTER).rise) == (30, -12.9, 0)
    assert width_of([high], RULER) == 20


@pytest.mark.parametrize(
    ("side", "indent", "share", "left"),
    [
        ("left", 0, 1, 112),
        ("left", 50, 1, 162),
        ("right", 0, 1, 1100 - 12 - 8 - 300),
        ("right", 50, 1, 1100 - 12 - 8 - 50 - 300),
        ("center", 0, 1, 450),
        # Con la escala solo encoge aquí la línea de la cuadrícula: margin ya la trae.
        ("right", 0, 0.5, 1100 - 12 - 4 - 300),
    ],
)
def test_sides(side, indent, share, left):
    assert Placement(side, margin=12, indent=indent, share=share).left(BOX, 300) == left


@pytest.mark.parametrize(("size", "margin"), [(90, 8), (60, 5), (180, 15)])
def test_the_margin_follows_the_letter(size, margin):
    assert margin_of(LETTER.resized(size), RULER) == margin


def test_room_leaves_out_the_margins():
    assert Placement("left", margin=12, indent=40).room(BOX) == 1000 - 32 - 40


@pytest.mark.parametrize(
    ("vertical", "lowest", "base"),
    [
        ("top", 0, 200 + 67),
        ("center", 0, 200 + (400 - 8 - 89) / 2 + 67),
        (None, 0, 200 + 400 - 8 - 22),
        ("bottom", 0, 200 + 400 - 8 - 22),
        # Se apoya donde la letra más grande de la fila.
        ("bottom", 40, 200 + 400 - 8 - 40),
        ("center", 40, 200 + (400 - 8 - 89) / 2 + 67),
    ],
)
def test_heights(vertical, lowest, base):
    lines = lines_of([Piece("uno", LETTER)], RULER, None, LETTER)
    assert Placement("left", vertical).bases(BOX, lines, lowest) == [base]


def test_lines_are_one_dot_line_apart():
    lines = lines_of([Piece("uno\ndos", LETTER)], RULER, 1000, LETTER)
    first, second = Placement("left", "top").bases(BOX, lines)
    assert second - first == 67 + 22 + 8


def test_what_goes_low():
    assert [is_low(item) for item in (None, "bottom", "center", "top")] == [
        True, True, False, False,
    ]  # fmt: skip
