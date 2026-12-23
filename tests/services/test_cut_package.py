"""Cortar en el archivo: lo que el banco de Excel no trae, sobre hojas escritas aquí."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from domain.sheets.editing import EditError
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, parse_cell
from paths import FIXTURES_DIR
from services.ooxml.package import Package, read_package
from services.ooxml.structure.cutting import cut_package

FIRST, SECOND = "xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"
OPEN = (
    '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:xr="http://schemas.microsoft.com/office/spreadsheetml/2014/revision">'
)


def book(first: str, second: str = "<sheetData/>") -> Package:
    """El libro de copiar con otro contenido en sus dos hojas."""
    package = read_package((FIXTURES_DIR / "copying.xlsx").read_bytes())
    for part, body in ((FIRST, first), (SECOND, second)):
        data = f"{OPEN}{body}</worksheet>".encode()
        package.parts[part] = replace(package.parts[part], data=data)
    return package


def cut(package: Package, source: str, target: str, to: int = 0) -> tuple[str, str]:
    """Las dos hojas tras cortar, sin la cabecera."""
    before = {name: part.data for name, part in package.parts.items()}
    found = cut_package(package, 0, Area.parse(source), to, parse_cell(target))
    assert {name: part.data for name, part in package.parts.items()} == before
    first, second = (found.parts[part].data.decode() for part in (FIRST, SECOND))
    return tuple(text.removeprefix(OPEN).removesuffix("</worksheet>") for text in (first, second))


def cell(text: str, spot: str) -> str | None:
    found = re.search(rf'<c r="{spot}"[^>]*?(?:/>|>.*?</c>)', text)
    return found and found[0]


def test_cells_that_shared_a_formula_get_their_own() -> None:
    rows = "".join(
        f'<row r="{n}"><c r="A{n}"><v>{n}</v></c><c r="B{n}">{f}</c></row>'
        for n, f in (
            (1, '<f t="shared" ref="B1:B3" si="0">A1*2</f>'),
            (2, '<f t="shared" si="0"/>'),
            (3, '<f t="shared" si="0"/>'),
        )
    )
    first, _ = cut(book(f"<sheetData>{rows}</sheetData>"), "B1", "D9")
    assert cell(first, "D9") == '<c r="D9"><f>A1*2</f></c>'
    assert cell(first, "B2") == '<c r="B2"><f>A2*2</f></c>'
    assert cell(first, "B3") == '<c r="B3"><f>A3*2</f></c>'


def test_untouched_shared_formulas_stay_shared() -> None:
    rows = (
        '<row r="1"><c r="A1"><v>1</v></c><c r="B1"><f t="shared" ref="B1:B2" si="0">$F1*2</f></c>'
        '</row><row r="2"><c r="B2"><f t="shared" si="0"/></c></row>'
    )
    first, _ = cut(book(f"<sheetData>{rows}</sheetData>"), "A1", "A9")
    assert '<f t="shared" ref="B1:B2" si="0">$F1*2</f>' in first
    assert '<f t="shared" si="0"/>' in first


def test_rows_and_cells_without_a_number_keep_their_place() -> None:
    rows = "<row><c><v>1</v></c><c><v>2</v></c><c><v>3</v></c></row><row><c><v>4</v></c></row>"
    first, _ = cut(book(f"<sheetData>{rows}</sheetData>"), "A1", "B2")
    assert first == (
        '<sheetData><row r="1"><c r="B1"><v>2</v></c><c r="C1"><v>3</v></c></row>'
        '<row r="2"><c r="A2"><v>4</v></c><c r="B2"><v>1</v></c></row></sheetData>'
    )


def test_an_empty_cell_takes_the_style_of_its_column_with_it() -> None:
    body = (
        '<cols><col min="2" max="2" style="3" width="9"/></cols>'
        '<sheetData><row r="1"><c r="A1"><v>1</v></c></row><row r="5"><c r="E5"><v>1</v></c></row>'
        "</sheetData>"
    )
    first, _ = cut(book(body), "A1:B1", "D1")
    assert cell(first, "E1") == '<c r="E1" s="3"/>'
    first, _ = cut(book(body), "D1", "B1")
    assert cell(first, "B1") == '<c r="B1"/>'


def test_a_whole_column_takes_its_width_and_the_target_loses_its_own() -> None:
    body = (
        '<cols><col min="1" max="3" width="20" customWidth="1"/>'
        '<col min="5" max="6" width="30" customWidth="1"/></cols>'
        '<sheetData><row r="1"><c r="B1"><v>1</v></c></row></sheetData>'
    )
    first, _ = cut(book(body), f"B1:B{MAX_ROW}", "E1")
    spans = re.findall(r'min="(\d+)" max="(\d+)" width="(\d+)"', first)
    assert spans == [("1", "1", "20"), ("3", "3", "20"), ("5", "5", "20"), ("6", "6", "30")]


def test_a_whole_row_takes_its_height_to_another_sheet() -> None:
    rows = '<row r="2" ht="40" customHeight="1"><c r="A2"><v>1</v></c></row>'
    second = (
        '<sheetData><row r="7" ht="9" customHeight="1"><c r="B7"><v>2</v></c></row></sheetData>'
    )
    last = Area(2, 1, 2, MAX_COLUMN)
    found = cut(book(f"<sheetData>{rows}</sheetData>", second), str(last), "A7", to=1)
    assert found[0] == "<sheetData></sheetData>"
    assert found[1] == (
        '<sheetData><row r="7" ht="40" customHeight="1"><c r="A7"><v>1</v></c></row></sheetData>'
    )


def test_a_filter_with_a_condition_goes_and_shows_its_rows() -> None:
    body = (
        '<sheetData><row r="1"><c r="A1"/></row><row r="2" hidden="1"><c r="A2"/></row>'
        '<row r="9" hidden="1"><c r="A9"/></row></sheetData><autoFilter ref="A1:A3">'
        '<filterColumn colId="0"><filters><filter val="1"/></filters></filterColumn></autoFilter>'
    )
    first, _ = cut(book(body), "A1:B4", "D1")
    assert '<autoFilter ref="D1:D3"></autoFilter>' in first
    assert '<row r="2">' in first
    assert '<row r="9" hidden="1">' in first


RULES = (
    '<sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData>'
    '<conditionalFormatting sqref="A1"><cfRule type="expression" dxfId="0" priority="1" '
    'xr:uid="{1}"><formula>B1&gt;1</formula></cfRule></conditionalFormatting>'
    '<dataValidations count="1"><dataValidation type="whole" sqref="A1" xr:uid="{2}">'
    "<formula1>1</formula1></dataValidation></dataValidations>"
)


def test_what_goes_to_another_sheet_is_put_in_its_order() -> None:
    second = (
        '<sheetData/><conditionalFormatting sqref="J1"><cfRule type="expression" dxfId="0" '
        'priority="4"><formula>1</formula></cfRule></conditionalFormatting>'
        '<pageMargins left="1" right="1" top="1" bottom="1" header="1" footer="1"/>'
    )
    first, other = cut(book(RULES, second), "A1", "C3", to=1)
    assert "cfRule" not in first
    assert "dataValidation" not in first
    # Va detrás de las que había, y sin las marcas de revisión, que la otra hoja no declara.
    assert 'sqref="C3"><cfRule type="expression" dxfId="0" priority="5"><formula>D3&gt;1' in other
    assert '<dataValidations count="1"><dataValidation type="whole" sqref="C3">' in other
    order = re.findall(r"<(sheetData|conditionalF|dataValidations|pageM)", other)
    assert order == ["sheetData", "conditionalF", "conditionalF", "dataValidations", "pageM"]


@pytest.mark.parametrize(
    ("body", "source", "why"),
    [
        ('<c r="A1"><f t="array" ref="A1:A2">B1:B2</f></c>', "A1", "matriz"),
        ('<c r="J9"><f t="array" ref="J9:J10">B1:B2</f></c>', "A1", "matriz"),
    ],
)
def test_a_part_of_an_array_is_not_cut_nor_covered(body: str, source: str, why: str) -> None:
    package = book(f'<sheetData><row r="{body[7:].split(chr(34))[0][1:]}">{body}</row></sheetData>')
    with pytest.raises(EditError, match=why):
        cut(package, source, "J9")


def test_part_of_a_merged_area_is_not_cut() -> None:
    package = book('<sheetData/><mergeCells count="1"><mergeCell ref="A1:B2"/></mergeCells>')
    with pytest.raises(EditError, match="combinadas"):
        cut(package, "A1", "J9")


def test_a_web_link_does_not_go_to_another_sheet_yet() -> None:
    package = book('<sheetData/><hyperlinks><hyperlink ref="A1" r:id="rId1"/></hyperlinks>')
    with pytest.raises(EditError, match="enlace"):
        cut(package, "A1", "A1", to=1)
    assert '<hyperlink ref="C3" r:id="rId1"/>' in cut(package, "A1", "C3")[0]


def test_an_unknown_part_of_the_sheet_is_refused() -> None:
    package = book('<sheetData/><scenarios><scenario name="a"/></scenarios>')
    with pytest.raises(EditError, match="escenarios"):
        cut(package, "A1", "J9")


def test_covering_the_first_of_a_shared_formula_leaves_the_others_theirs() -> None:
    rows = (
        '<row r="1" spans="1:2"><c r="A1"><v>1</v></c>'
        '<c r="B1"><f t="shared" ref="B1:B2" si="0">$F1*2</f></c></row>'
        '<row r="2"><c r="B2"><f t="shared" si="0"/></c></row>'
    )
    first, _ = cut(book(f"<sheetData>{rows}</sheetData>"), "A1", "B1")
    assert first == (
        '<sheetData><row r="1"><c r="B1"><v>1</v></c></row>'
        '<row r="2"><c r="B2"><f>$F2*2</f></c></row></sheetData>'
    )


def test_the_used_area_reaches_what_was_pasted() -> None:
    body = '<dimension ref="A1:B2"/><sheetData><row r="1"><c r="A1"/></row></sheetData>'
    assert '<dimension ref="A1:D9"/>' in cut(book(body), "A1", "D9")[0]


def test_excel_is_asked_to_calculate_again() -> None:
    body = '<sheetData><row r="1"><c r="A1"><v>1</v></c><c r="B1"><f>A1</f></c></row></sheetData>'
    found = cut_package(book(body), 0, Area.parse("A1"), 0, (9, 4))
    assert b'fullCalcOnLoad="1"' in found.parts["xl/workbook.xml"].data
