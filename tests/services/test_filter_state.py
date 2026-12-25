"""El filtro en el archivo: lo que no se cambia queda como estaba."""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain.sheets.filtering import (
    AverageSide,
    ChosenValues,
    Comparison,
    Condition,
    Conditions,
    MonthsOfYear,
    OtherFilter,
    TopItems,
)
from domain.sheets.references import Area
from paths import FIXTURES_DIR
from services.ooxml.package import Package, read_package
from services.ooxml.structure.filter_state import (
    SavedFilter,
    read_filter,
    with_filter,
    without_filter,
)

SHEET, BOOK = "xl/worksheets/sheet1.xml", "xl/workbook.xml"
AREA = Area.parse("A1:G9")
NAME = '<definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">'
SORT = '<sortState ref="A2:G9"><sortCondition ref="B1:B9"/></sortState>'
RULES = [
    ('<filters blank="1"><filter val="a &amp; b"/><dateGroupItem year="2026" month="3" dateTimeGrouping="month"/></filters>',
     ChosenValues(("a & b",), True, ((2026, 3),))),
    ('<customFilters and="1"><customFilter operator="greaterThan" val="1"/><customFilter val="b*"/></customFilters>',
     Conditions((Condition(Comparison.GREATER, "1"), Condition(Comparison.EQUAL, "b*")), True)),
    ('<top10 top="0" percent="1" val="10"/>', TopItems(10, False, True)),
    ('<top10 val="2.5"/>', TopItems(2.5)),
    ('<dynamicFilter type="belowAverage"/>', AverageSide(False)),
    ('<dynamicFilter type="M12"/>', MonthsOfYear(12, 12)),
    ('<dynamicFilter type="Q4"/>', MonthsOfYear(10, 12)),
]  # fmt: skip


def book_with(inside: str, area: str = "A1:G9") -> Package:
    package = read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes())
    part = package.parts[SHEET]
    written = f'</sheetData><autoFilter ref="{area}">{inside}</autoFilter>'
    data = part.data.replace(b"</sheetData>", written.encode())
    return Package({**package.parts, SHEET: replace(part, data=data)})


def filter_of(package: Package) -> str:
    text = package.parts[SHEET].data.decode()
    return text[text.index("<autoFilter") : text.index("</autoFilter>")].partition(">")[2]


def column(place: int, inside: str, more: str = "") -> str:
    return f'<filterColumn colId="{place}"{more}>{inside}</filterColumn>'


@pytest.mark.parametrize(("text", "rule"), RULES)
def test_every_rule_is_read_and_written_the_same(text, rule):
    package = book_with(column(2, text))
    assert read_filter(package, SHEET) == SavedFilter(AREA, {3: rule})
    empty = read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes())
    made = with_filter(empty, SHEET, SavedFilter(AREA, {3: rule}), {})
    assert filter_of(made) == column(2, text)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ('<colorFilter dxfId="0"/>', "colorFilter"),
        ('<dynamicFilter type="today" val="1" maxVal="2"/>', "today"),
        ("<extLst><ext/></extLst>", "extLst"),
    ],
)
def test_what_is_not_understood_stays_when_another_column_changes(text, kind):
    package = book_with(column(1, text) + SORT)
    saved = read_filter(package, SHEET)
    assert saved.filters == {2: OtherFilter(kind)}
    filters = {**saved.filters, 1: ChosenValues(("a",)), 3: ChosenValues(("b",))}
    found = filter_of(with_filter(package, SHEET, SavedFilter(AREA, filters), {}))
    first, last = (f'<filters><filter val="{v}"/></filters>' for v in "ab")
    assert found == column(0, first) + column(1, text) + column(2, last) + SORT


def test_a_column_keeps_what_it_says_of_its_arrow():
    package = book_with(column(1, '<top10 val="3"/>', ' hiddenButton="1"') + column(2, ""))
    assert read_filter(package, SHEET).filters == {2: TopItems(3)}
    found = filter_of(with_filter(package, SHEET, SavedFilter(AREA), {}))
    assert found == column(1, "", ' hiddenButton="1"') + column(2, "")


def test_the_limit_of_a_rule_is_noted_beside_it():
    saved = SavedFilter(AREA, {2: TopItems(3), 3: AverageSide(True)})
    found = filter_of(with_filter(book_with(""), SHEET, saved, {2: 20.0, 3: 1.5}))
    assert '<top10 val="3" filterVal="20"/>' in found
    assert '<dynamicFilter type="aboveAverage" val="1.5"/>' in found


@pytest.mark.parametrize("sheet", ["Hoja1", "Mi hoja", "L'Aquila"])
def test_a_new_filter_gives_its_name_to_the_range(sheet):
    package = read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes())
    book = package.parts[BOOK]
    text = book.data.decode().replace('name="Hoja1"', f'name="{sheet}"', 1)
    start, end = text.index("<definedNames>"), text.index("</definedNames>") + 15
    package.parts[BOOK] = replace(book, data=(text[:start] + "<calcPr/>" + text[end:]).encode())
    found = with_filter(package, SHEET, SavedFilter(AREA), {}).parts[BOOK].data.decode()
    place = {"Hoja1": "Hoja1", "Mi hoja": "'Mi hoja'", "L'Aquila": "'L''Aquila'"}[sheet]
    name = f"<definedNames>{NAME}{place}!$A$1:$G$9</definedName></definedNames>"
    assert name in found
    assert f"</sheets>{name}<calcPr/>" in found


def test_the_name_moves_only_with_a_new_filter():
    first = with_filter(
        read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes()), SHEET, SavedFilter(AREA), {}
    )
    longer = with_filter(first, SHEET, SavedFilter(replace(AREA, bottom=12)), {})
    assert longer.parts[BOOK] == first.parts[BOOK]
    gone = without_filter(longer, SHEET)
    assert read_filter(gone, SHEET) is None
    assert gone.parts[BOOK] == first.parts[BOOK]
    again = with_filter(gone, SHEET, SavedFilter(Area.parse("J1:J5")), {})
    text = again.parts[BOOK].data.decode()
    assert text.count("_FilterDatabase") == 1
    assert "Hoja1!$J$1:$J$5" in text


def test_nothing_changes_without_a_filter():
    package = read_package((FIXTURES_DIR / "sorting.xlsx").read_bytes())
    assert read_filter(package, SHEET) is None
    assert without_filter(package, SHEET) is package
