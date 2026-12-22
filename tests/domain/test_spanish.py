"""Las conversiones entre texto y número son las del Excel en español."""

from __future__ import annotations

import math
import re

import pytest

from domain.formulas.spanish import (
    criterion_to_engine,
    number_to_text,
    text_to_logical,
    text_to_number,
)
from domain.sheets.cells import CellError
from tests.fixtures.excel_functions import read_cases

_, CASES = read_cases()
# "texto"+0, "texto"*24 y numero&"" son conversiones puras: Excel hace de juez.
_RX_READ = re.compile(r'"([^"]*)"\+0')
_RX_WRITE = re.compile(r'(-?[\d.]+(?:E[+-]\d+)?)&""')
READ = [(m[1], result) for text, result in CASES if (m := _RX_READ.fullmatch(text))]
# Excel corta en 15 cifras lo que lee de una fórmula: esos casos son del motor, no de aquí.
WRITE = [
    (float(m[1]), result)
    for text, result in CASES
    if (m := _RX_WRITE.fullmatch(text)) and len(re.sub(r"\D|E.*", "", m[1]).strip("0")) <= 15
]


def test_there_are_cases_from_excel():
    assert len(READ) >= 40
    assert len(WRITE) >= 25


@pytest.mark.parametrize(("text", "expected"), READ)
def test_reads_numbers_like_excel(text, expected):
    number = text_to_number(text)
    if isinstance(expected, CellError):
        assert number is None
    else:
        assert number is not None and math.isclose(number, expected, rel_tol=1e-12)


@pytest.mark.parametrize(("number", "expected"), WRITE)
def test_writes_numbers_like_excel(number, expected):
    assert number_to_text(number) == expected


@pytest.mark.parametrize(
    ("text", "expected"), [("verdadero", True), ("FALSO", False), ("TRUE", None), ("1", None)]
)
def test_logical(text, expected):
    assert text_to_logical(text) is expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (">2,5", ">2.5"),
        ("<>FALSO", "<>FALSE"),
        ("=#N/D", "=#N/A"),
        ("1.000", "1000"),
        (">2/3/2024", ">45353"),
        ("2.5", "2?5"),
        ("TRUE", "TR?E"),
        ("#N/A", "#N?A"),
        ("Obra*", "Obra*"),
        ("", ""),
        ("<>", "<>"),
        (">2.4", ">2.4"),
    ],
)
def test_criterion(text, expected):
    assert criterion_to_engine(text) == expected
