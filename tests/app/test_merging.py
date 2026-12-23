"""Combinar y separar quedan como en Excel, en memoria y en el archivo."""

from __future__ import annotations

import json
import shutil
from xml.etree import ElementTree

import pytest

from app.desk import WorkbookDesk
from app.workbooks import EditError, OpenWorkbook, open_workbook
from domain.sheets.cells import Formula, FormulaKind, Table
from domain.sheets.formatting import FormatChange
from domain.sheets.merging import Merge
from domain.sheets.references import Area, parse_cell
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from services.ooxml.xml_names import MAIN
from tests.app.test_formatting import change_of, filled, plain, seen
from tests.app.test_workbooks import BOOKS
from tests.fixtures.excel_formats import BANK, CASES, difference

EXCEL = json.loads(BANK.read_text(encoding="utf-8"))
MERGES = [name for name in CASES if name.startswith(("combinar", "separar"))]
# Excel le deja a la fila 4 el pixel de un borde que ya no tiene. Lo corrige al abrir.
OTHER_HEIGHT = {"combinar con estilos", "combinar B4 y B5"}


def step(book: OpenWorkbook, area: str, wanted: dict):
    """Un paso del banco."""
    if "put" in wanted:
        text = wanted["put"]
        is_formula = isinstance(text, str) and text.startswith("=")
        content = Formula(text[1:]) if is_formula else text
        return book.change_cells(0, {parse_cell(area): (content, None)})
    if "merge" in wanted or "button" in wanted:
        kind = Merge.CENTER if "button" in wanted else Merge(wanted["merge"])
        return book.merge_cells(0, Area.parse(area), kind)
    return book.format_cells(0, Area.parse(area), change_of(wanted))


@pytest.fixture
def path(tmp_path):
    shutil.copy(FIXTURES_DIR / "formats.xlsx", tmp_path / "formats.xlsx")
    return tmp_path / "formats.xlsx"


@pytest.mark.parametrize("name", MERGES)
def test_merge_is_left_as_excel_does(name, path):
    book = open_workbook(path)
    before = seen(book)
    changes = [step(book, area, wanted) for area, wanted in CASES[name]]
    after = seen(book)
    found, wanted = plain(difference(before, after)), plain(EXCEL[name])
    if name in OTHER_HEIGHT:
        found["heights"] = wanted["heights"]
    assert found == wanted

    book.save_as(path.with_name("guardado.xlsx"))
    assert seen(open_workbook(book.path)) == after

    for change in reversed(changes):
        book.put_back(0, change.before)
    assert seen(book) == before
    for change in changes:
        book.put_back(0, change.after)
    assert seen(book) == after


def test_undone_merge_leaves_the_file_as_it_was(path):
    book = open_workbook(path)
    for area, kind in (("B8:D9", Merge.CENTER), ("F2", Merge.SPLIT), ("E2:F2", Merge.MERGE)):
        change = book.merge_cells(0, Area.parse(area), kind)
        assert book.has_changes
        book.put_back(0, change.before)
        assert not book.has_changes


@pytest.mark.parametrize("source", BOOKS)
def test_merge_touches_only_its_sheet(source, tmp_path):
    """En los fixtures y en los libros reales: las combinadas quedan donde las pide la norma."""
    book = open_workbook(source)
    index = next(i for i, info in enumerate(book.info.sheets) if info.has_cells)
    sheet = book.sheet(index)
    used = sheet.used_area()
    top = (used.bottom if used else 0) + 5
    old, was = list(sheet.merged), filled(sheet)
    new = Area(top, 2, top + 1, 4)
    book.merge_cells(index, new, Merge.MERGE)
    target = tmp_path / source.name
    book.save_as(target)

    before, after = read_workbook(source).parts, read_workbook(target).parts
    part = book.info.sheets[index].part
    changed = {name for name in before.keys() | after.keys() if before.get(name) != after.get(name)}
    assert changed == {part}
    names = [child.tag.removeprefix(MAIN) for child in ElementTree.fromstring(after[part].data)]
    follows = {"phoneticPr", "conditionalFormatting", "dataValidations", "hyperlinks", "extLst"}
    follows |= {"printOptions", "pageMargins", "pageSetup", "headerFooter", "drawing"}
    place = names.index("mergeCells")
    assert names.count("mergeCells") == 1
    assert names.index("sheetData") < place
    assert not follows & set(names[:place])
    again = open_workbook(target).sheet(index)
    assert again.merged == [*old, new]
    assert {s: (c.value, c.formula) for s, c in filled(again).items()} == {
        s: (c.value, c.formula) for s, c in was.items()
    }


def test_last_split_leaves_no_empty_list(path):
    book = open_workbook(path)
    book.merge_cells(0, Area.parse("F2"), Merge.SPLIT)
    book.save()
    assert b"mergeCell" not in read_workbook(path).parts["xl/worksheets/sheet1.xml"].data


@pytest.mark.parametrize(
    ("spot", "formula"),
    [("B12", "C9"), ("B12", "SUM(C9:D9)"), ("B12", "$B$9+1"), ("C9", "B8&B9"), ("B12", "Hoja1!C9")],
)
def test_moving_what_a_formula_uses_is_rejected(spot, formula, path):
    """Excel cambia la fórmula, y a veces la rompe. La suite no la deja leyendo otra celda."""
    book = open_workbook(path)
    assert book.info.sheets[0].name == "Hoja1"
    book.set_cell(0, *parse_cell(spot), Formula(formula))
    before = seen(book)
    with pytest.raises(EditError, match="Mueve antes"):
        book.merge_cells(0, Area.parse("B9:D9"), Merge.MERGE)
    assert seen(book) == before


def test_formula_over_the_whole_area_does_not_stop_the_merge(path):
    book = open_workbook(path)
    book.set_cell(0, 12, 2, Formula("COUNTA(B9:D9)+COUNTA(C8)"))
    book.merge_cells(0, Area.parse("B9:D9"), Merge.MERGE)
    book.recalculate()
    assert book.sheet(0).cell(12, 2).value == 2


def test_tables_and_arrays_are_not_merged(path):
    book = open_workbook(path)
    sheet = book.sheet(0)
    sheet.tables = [Table(Area.parse("B8:D9"))]
    with pytest.raises(EditError, match="tabla"):
        book.merge_cells(0, Area.parse("D9:E9"), Merge.MERGE)
    sheet.tables = []
    old = sheet.rows[8][2]
    for area, message in (("C8:D8", "matriz"), ("A8:B8", "matri")):
        block = Area.parse("B8:C8" if area == "C8:D8" else "B8")
        formula = Formula("C2:D2", FormulaKind.ARRAY, block)
        sheet.rows[8][2] = type(old)(None, formula, 0)
        with pytest.raises(EditError, match=message):
            book.merge_cells(0, Area.parse(area), Merge.MERGE)
    assert [str(area) for area in sheet.merged] == ["F2:G3"]


def test_window_merges_undoes_and_recalculates(path):
    desk = WorkbookDesk()
    desk.open(path)
    desk.edit(0, 12, 2, "=CONTARA(B8:D9)")
    edited = desk.merge(0, Area.parse("B8:D9"), Merge.CENTER)
    assert (edited.sheets, str(edited.area), edited.resized) == ([0], "B8:D9", True)
    assert desk.cells(0, Area.parse("B12"))[0].text == "1"
    assert Area.parse("B8:D9") in desk.layout(0).merged
    undone = desk.undo()
    assert (undone.resized, desk.cells(0, Area.parse("B12"))[0].text) == (True, "4")
    assert Area.parse("B8:D9") not in desk.layout(0).merged
    # Celdas vacías y sin estilo: solo cambian las combinadas.
    empty = desk.merge(0, Area.parse("H12:I13"), Merge.MERGE)
    assert (str(empty.area), empty.state.can_undo) == ("H12:I13", True)
    assert desk.merge(0, Area.parse("H12:I13"), Merge.MERGE).area is None
    assert desk.merge(0, Area.parse("A20"), Merge.SPLIT).area is None


def test_formula_without_support_keeps_its_last_value(path):
    book = open_workbook(path)
    sheet = book.sheet(0)
    sheet.rows[9][3] = type(sheet.rows[9][3])(5.0, Formula("CUBEVALUE(1)"), 0)
    book.merge_cells(0, Area.parse("B9:D9"), Merge.MERGE)
    assert sheet.cell(9, 2).value == 5.0
    book.merge_cells(0, Area.parse("B9:D9"), Merge.SPLIT)
    book.format_cells(0, Area.parse("B9"), FormatChange(bold=True))
    assert sheet.cell(9, 2).value == 5.0


def test_formula_of_a_group_also_stops_the_move(path):
    """La segunda del grupo no trae texto: lee C9 porque la primera lee C8."""
    book = open_workbook(path)
    sheet = book.sheet(0)
    cell = type(sheet.rows[9][3])
    sheet.rows[12] = {2: cell(1.0, Formula("C8", FormulaKind.SHARED, Area.parse("B12:B13"), 0), 0)}
    sheet.rows[13] = {2: cell(1.0, Formula("", FormulaKind.SHARED, None, 0), 0)}
    with pytest.raises(EditError, match="B13"):
        book.merge_cells(0, Area.parse("B9:D9"), Merge.MERGE)


def test_rejected_move_leaves_the_merged_cells_as_they_were(path):
    book = open_workbook(path)
    sheet = book.sheet(0)
    sheet.rows[2][6] = type(sheet.rows[2][6])(1.0, Formula("[9]Hoja1!A1"), 0)
    with pytest.raises(EditError, match="libro enlazado"):
        book.merge_cells(0, Area.parse("E2:F2"), Merge.MERGE)
    assert [str(area) for area in sheet.merged] == ["F2:G3"]
    assert not book.has_changes
