from __future__ import annotations

import pytest

from domain.formulas.translate import copy_formula, translate


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A1+B$2+$C3+$D$4", "B3+C$2+$C5+$D$4"),
        ("SUM(A1:B2)", "SUM(B3:C4)"),
        ("SUM(A:A)+SUM($A:B)", "SUM(B:B)+SUM($A:C)"),
        ("SUM(1:1)+SUM($2:3)", "SUM(3:3)+SUM($2:5)"),
        ("Hoja1!A1+'A1 b''s'!A1", "Hoja1!B3+'A1 b''s'!B3"),
        ('"A1 ""B2"""&A1', '"A1 ""B2"""&B3'),
        ("LOG10(A1)+ATAN2(1,2)", "LOG10(B3)+ATAN2(1,2)"),
        ("Tabla1[A1]+[1]Hoja1!A1", "Tabla1[A1]+[1]Hoja1!B3"),
        ("IVA19_total+A1.x+1.5E3+TRUE", "IVA19_total+A1.x+1.5E3+TRUE"),
        ("A1#REF!", "B3#REF!"),
    ],
)
def test_relative_references_move(text, expected):
    assert translate(text, 2, 1) == expected


def test_no_move_keeps_the_text():
    assert translate("SUM(A1:B2)*$C$3", 0, 0) == "SUM(A1:B2)*$C$3"


@pytest.mark.parametrize(("rows", "columns"), [(-1, 0), (0, -1), (1_048_576, 0), (0, 16_384)])
def test_reference_out_of_the_sheet(rows, columns):
    with pytest.raises(ValueError, match="se sale"):
        translate("A1", rows, columns)


def test_a_crossed_range_goes_with_its_first_column_ahead() -> None:
    assert copy_formula("SUM($C1:C1)", 0, -1) == "SUM(B1:$C1)"
