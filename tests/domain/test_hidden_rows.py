"""Qué fórmulas miran las filas ocultas y cuáles leen una hoja filtrada."""

import pytest

from domain.formulas.hidden_rows import FilteredSheets, looks_at_rows

FILTERED = FilteredSheets.of(
    ["Datos de 2026"],
    [("Montos", "'Datos de 2026'!$B$2:$B$9"), ("Otros", "Resumen!$A$1"), ("Fijo", "5")],
)


@pytest.mark.parametrize(
    ("text", "wanted"),
    [
        ("SUBTOTAL(9,A1:A5)", True),
        ("1+subtotal(109,A1:A5)", True),
        ("_xlfn.AGGREGATE(9,5,A1:A5)", True),
        ("AGGREGATE(9,5,A1:A5)", True),
        ("SUM(A1:A5)", False),
        ('IF(A1="SUBTOTAL(",1,2)', False),
        ("SUM(Subtotal)", False),
    ],
)
def test_only_two_functions_look_at_the_rows(text, wanted):
    assert looks_at_rows(text) is wanted


@pytest.mark.parametrize(
    ("text", "own", "wanted"),
    [
        ("SUBTOTAL(9,B2:B9)", "Datos de 2026", True),
        ("SUBTOTAL(9,B2:B9)", "Resumen", False),
        ("SUBTOTAL(9,'datos de 2026'!B2:B9)", "Resumen", True),
        ("SUBTOTAL(9,Resumen!B2:B9)", "Datos de 2026", False),
        ("SUBTOTAL(9,montos)", "Resumen", True),
        ("SUBTOTAL(9,Otros)", "Resumen", False),
        ('SUBTOTAL(9,INDIRECT("B2:B9"))', "Datos de 2026", True),
        ('SUBTOTAL(9,INDIRECT("B2:B9"))', "Resumen", False),
    ],
)
def test_a_formula_reads_a_filtered_sheet(text, own, wanted):
    assert FILTERED.are_used(text, own) is wanted


def test_without_filters_no_formula_reads_one():
    assert not FilteredSheets.of([], [("Montos", "Hoja1!A1")]).are_used("SUBTOTAL(9,A1)", "Hoja1")
