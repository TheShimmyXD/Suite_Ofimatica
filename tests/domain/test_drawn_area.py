"""Hasta dónde llega un dibujo en una hoja que esconde las filas que no nombra."""

from __future__ import annotations

from domain.printing.drawn_area import drawn_reach
from domain.printing.print_area import LineSizes
from domain.printing.printer_metrics import printer_metrics
from domain.sheets.cells import RowFormat, Sheet
from domain.sheets.drawings import Corner, Drawing, Frame, Shape
from domain.sheets.references import MAX_ROW
from domain.sheets.styles import Font

NORMAL = Font(name="Calibri", size=11)


def test_it_stops_at_the_last_row_that_can_be_seen():
    asked = []

    class Counted(Sheet):
        def is_row_hidden(self, row):
            asked.append(row)
            return super().is_row_hidden(row)

    rows = {row: RowFormat() for row in range(1, 6)}
    sheet = Counted(row_formats=rows, rows_hidden_by_default=True)
    sizes = LineSizes(sheet, NORMAL)
    # Termina más abajo de lo último que se ve.
    drawing = Drawing(Corner(2, 1), Corner(400, 2), None, (Shape("rect", Frame()),))
    found = drawn_reach([drawing], sizes, printer_metrics(NORMAL))
    assert found is not None
    assert found[0] == 400
    assert len(asked) < 2_000
    assert sizes.last_row == 5
    assert LineSizes(Sheet(), NORMAL).last_row == MAX_ROW
