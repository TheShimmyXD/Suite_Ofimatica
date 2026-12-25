"""Un gráfico escrito y vuelto a leer, y su sitio en la hoja. Excel abre charted.xlsx sin reparar."""

from __future__ import annotations

import re

import pytest

from domain.charts.chart import Chart, ChartKind, Grouping, Source
from domain.charts.editorial import Column, editorial
from domain.sheets.drawings import Corner
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from services.ooxml.charts.placing import add_chart
from services.ooxml.charts.reader import read_chart
from services.ooxml.package import read_package
from services.ooxml.structure.parts import related
from services.ooxml.theme_reader import Theme
from tests.fixtures.charted_book import KINDS, MONTHS, SHEET, VALUES

CORNERS = Corner(2, 6), Corner(18, 13)


def book(name: str):
    return read_workbook(FIXTURES_DIR / f"{name}.xlsx")


def charts_of(package, sheet_part: str = SHEET) -> list[Chart]:
    [drawing] = related(package, sheet_part, "drawing")
    return [read_chart(package, name, Theme()) for name in related(package, drawing, "chart")]


def rounded(value):
    """Las medidas se guardan en EMU y en centésimas de punto: vuelven con un pelo de diferencia."""
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, tuple):
        return tuple(rounded(item) for item in value)
    if hasattr(value, "__dataclass_fields__"):
        found = {name: rounded(getattr(value, name)) for name in value.__dataclass_fields__}
        # Sin letra propia se escribe la del tema.
        return found | ({"family": ""} if "family" in found else {})
    return value


@pytest.mark.parametrize("place", range(len(KINDS)), ids=[kind.value for kind, *_ in KINDS])
def test_what_is_written_is_what_is_read(place):
    kind, grouping, count = KINDS[place]
    columns = [
        Column(Source("Hoja1!$B$1", (name,)), Source("Hoja1!$B$2:$B$7", values))
        for name, values in list(VALUES.items())[:count]
    ]
    chart = editorial(kind, columns, Source("Hoja1!$A$2:$A$7", MONTHS), "Uno & <dos>", grouping)
    package = add_chart(book("cells"), SHEET, chart, CORNERS)
    [found] = charts_of(read_package(package.to_bytes()))
    assert found.part == "xl/charts/chart1.xml"
    seen, wanted = rounded(found), rounded(chart)
    assert seen | {"part": ""} == wanted


def test_the_sample_has_one_chart_of_each_kind():
    charts = charts_of(book("charted"))
    assert [chart.groups[0].kind for chart in charts] == [kind for kind, *_ in KINDS]
    assert charts[3].groups[0].grouping is Grouping.STACKED
    assert charts[0].groups[0].series[1].values.saved == VALUES["Medellín"]


def test_a_chart_joins_the_drawing_the_sheet_already_has():
    before = book("drawings")
    after = add_chart(before, SHEET, _simple(), CORNERS)
    [drawing] = related(after, SHEET, "drawing")
    assert related(before, SHEET, "drawing") == [drawing]
    old = before.parts[drawing].data
    # Lo que había sigue igual; lo nuevo va encima, al final.
    assert after.parts[drawing].data.startswith(old[: old.rindex(b"</")])
    assert after.parts[SHEET] == before.parts[SHEET]


def test_lying_bars_start_at_the_top_and_keep_their_numbers_below():
    data = book("charted").parts["xl/charts/chart2.xml"].data
    categories, _, values = data.partition(b"<c:valAx>")
    assert b'<c:orientation val="maxMin"/>' in categories
    assert b'<c:crosses val="max"/>' in values
    assert b'<c:tickLblPos val="nextTo"/>' in values


def test_every_object_has_its_own_number():
    after = add_chart(book("drawings"), SHEET, _simple(), CORNERS)
    [drawing] = related(after, SHEET, "drawing")
    ids = re.findall(rb'<xdr:cNvPr id="(\d+)"', after.parts[drawing].data)
    assert len(ids) == len(set(ids))


def test_new_parts_are_declared():
    after = add_chart(book("cells"), SHEET, _simple(), CORNERS)
    types = after.parts["[Content_Types].xml"].data
    for name in ("/xl/drawings/drawing1.xml", "/xl/charts/chart1.xml"):
        assert f'PartName="{name}"'.encode() in types


def test_the_original_package_is_left_alone():
    before = book("cells")
    names = set(before.parts)
    add_chart(before, SHEET, _simple(), CORNERS)
    assert set(before.parts) == names


def test_the_drawing_goes_before_the_old_one_of_the_notes():
    after = add_chart(book("comments"), SHEET, _simple(), CORNERS)
    data = after.parts[SHEET].data
    assert 0 < data.index(b"<drawing ") < data.index(b"<legacyDrawing ")


def test_a_kind_the_suite_does_not_draw_is_named():
    package = book("charts")
    part = package.parts["xl/charts/chart1.xml"]
    data = part.data.replace(b"barChart>", b"radarChart>")
    package.parts["xl/charts/chart1.xml"] = type(part)(data, part.date_time, part.compress_type)
    [chart] = charts_of(package)
    assert (chart.groups, chart.unknown) == ((), ("radarChart",))


def _simple() -> Chart:
    values = Source("Hoja1!$A$1:$A$3", (1.0, 2.0, 3.0))
    return editorial(ChartKind.COLUMN, [Column(None, values)], None, "Prueba")
