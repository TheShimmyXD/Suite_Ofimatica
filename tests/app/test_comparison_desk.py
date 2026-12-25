"""El libro abierto contra su respaldo y contra otro archivo: salen los cambios hechos y nada más."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import app.comparison_views as views
from app.comparison_desk import ComparisonDesk
from app.comparison_views import HIDDEN_FORMULA, ComparisonView
from app.desk import WorkbookDesk
from app.desk_views import DeskError
from app.workbooks import WorkbookFileError
from domain.sheets.formatting import FormatChange
from domain.sheets.merging import Merge
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from paths import FIXTURES_DIR


def opened(name: str, folder: Path) -> tuple[WorkbookDesk, Path]:
    """Una copia del fixture, abierta."""
    path = shutil.copyfile(FIXTURES_DIR / f"{name}.xlsx", folder / f"{name}.xlsx")
    desk = WorkbookDesk()
    desk.open(path)
    return desk, path


def changes(found: ComparisonView) -> list[tuple]:
    """Hoja, clase, sitio en cada versión, y el antes y el ahora o lo que cambió del formato."""
    return [
        (
            pair.name,
            change.kind,
            str(change.old or ""),
            str(change.new or ""),
            *(change.parts or (change.before, change.after)),
        )
        for pair in found.pairs
        for change in pair.differences
    ]


@pytest.mark.parametrize("path", sorted(FIXTURES_DIR.glob("*.xlsx")), ids=lambda path: path.stem)
def test_a_book_is_equal_to_itself(path):
    desk = WorkbookDesk()
    desk.open(path)
    found = ComparisonDesk(desk).with_file(path)
    assert changes(found) == []
    assert found.sheet_changes == []
    assert found.counts == {"sheets": 0}


def test_every_known_change_and_no_other(tmp_path):
    desk, path = opened("structure", tmp_path)
    desk.edit(0, 4, 2, "41")
    desk.edit(0, 18, 2, "=SUM(B4:C4)")
    desk.format(0, Area.parse("A20:C21"), FormatChange(fill="FFFF00"))
    desk.merge(0, Area.parse("J1:K1"), Merge.MERGE)
    desk.edit(1, 30, 8, "nota")
    desk.change_lines(0, Shift(6, 2))
    desk.change_lines(2, Shift(2, 1, by_columns=True))
    desk.change_lines(1, Shift(33, 1, deletes=True))
    desk.edit(0, 6, 1, "Nueva")
    desk.rename_sheet(1, "Resumen")
    desk.add_sheet(3)
    found = ComparisonDesk(desk).with_file(path)
    assert [(item.kind, item.old_name, item.new_name) for item in found.sheet_changes] == [
        ("renamed", "Hoja2", "Resumen"),
        ("added", "", "Hoja4"),
    ]
    assert changes(found) == [
        ("Hoja1", "format", "J1:K1", "J1:K1", "merged"),
        ("Hoja1", "value", "B4", "B4", "40", "41"),
        ("Hoja1", "lines", "", "A6:XFD7", "", ""),
        ("Hoja1", "formula", "B18", "B20", "=SUM(B4:D4)", "=SUM(B4:C4)"),
        ("Hoja1", "format", "A20:C21", "A22:C23", "fill"),
        # Dos matrices que miran las filas 4 a 9; el libro trae la segunda sin calcular.
        ("Hoja1", "result", "B22", "B24", "80", "82"),
        ("Hoja1", "result", "D22", "D24", "0", "2714"),
        ("Hoja1", "result", "B24", "B26", "120", "0"),
        # Apuntaba a la última fila de la hoja, que se salió.
        ("Resumen", "formula", "A25", "A25", "=Hoja1!A1048576", "=Hoja1!#¡REF!"),
        ("Resumen", "value", "H30", "H30", "", "nota"),
        ("Resumen", "lines", "A33:XFD33", "", "", ""),
        ("Hoja3", "lines", "", "B1:B1048576", "", ""),
    ]


def test_the_book_against_its_backup(tmp_path):
    desk, _ = opened("cells", tmp_path)
    comparison = ComparisonDesk(desk)
    with pytest.raises(DeskError, match="aún no tiene respaldo"):
        comparison.with_backup()
    desk.recalculate()
    desk.edit(0, 2, 2, "7,5")
    desk.save()
    found = comparison.with_backup()
    assert found.book.name == "cells.respaldo.xlsx"
    assert [item[:4] for item in changes(found)][0] == ("Hoja1", "value", "B2", "B2")
    assert {item[1] for item in changes(found)[1:]} == {"result"}
    assert found.counts["value"] == 1


def test_changes_not_saved_yet_are_compared_with_the_file(tmp_path):
    desk, path = opened("structure", tmp_path)
    desk.edit(0, 1, 1, "Existencias")
    assert changes(ComparisonDesk(desk).with_file(path)) == [
        ("Hoja1", "value", "A1", "A1", "Inventario", "Existencias")
    ]


def test_the_other_version_is_seen_like_any_book(tmp_path):
    desk, path = opened("structure", tmp_path)
    comparison = ComparisonDesk(desk)
    with pytest.raises(DeskError, match="No se está comparando"):
        _ = comparison.other
    desk.edit(0, 1, 1, "Existencias")
    comparison.with_file(path)
    area = Area.parse("A1:A1")
    assert comparison.other.cells(0, area)[0].text == "Inventario"
    assert desk.cells(0, area)[0].text == "Existencias"
    comparison.close()
    with pytest.raises(DeskError):
        _ = comparison.other


def test_a_file_that_cannot_be_read_leaves_the_comparison_as_it_was(tmp_path):
    desk, path = opened("structure", tmp_path)
    comparison = ComparisonDesk(desk)
    comparison.with_file(path)
    (tmp_path / "roto.xlsx").write_bytes(b"nada")
    with pytest.raises(WorkbookFileError):
        comparison.with_file(tmp_path / "roto.xlsx")
    assert comparison.other.current().name == "structure.xlsx"


def test_a_hidden_formula_is_not_shown(tmp_path):
    """En una hoja protegida, la barra tampoco la muestra."""
    desk, path = opened("protected", tmp_path)
    book = desk._book
    hidden = [
        (index, row, column)
        for index in range(len(book.info.sheets))
        for row, cells in book.sheet(index).rows.items()
        for column, cell in cells.items()
        if cell.formula and desk.protection.hides_formula(book, index, (row, column))
    ]
    texts = views.SideTexts(book, desk.protection)
    assert hidden
    for index, row, column in hidden:
        assert texts.written(index, Area(row, column, row, column)) == HIDDEN_FORMULA


def test_a_list_too_long_is_cut_and_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(views, "MAX_DIFFERENCES", 3)
    desk, path = opened("structure", tmp_path)
    for row in range(4, 9):
        desk.edit(0, row, 2, "1")
    desk.edit(1, 30, 8, "nota")
    found = ComparisonDesk(desk).with_file(path)
    assert found.shown == 3
    assert found.counts["value"] == 6
    assert len(changes(found)) == 3
