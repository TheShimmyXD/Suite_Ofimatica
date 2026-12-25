"""La escala automática de los ejes contra Excel, y el estilo con que nace un gráfico."""

from __future__ import annotations

import json

import pytest

from domain.charts.axis_scale import Scale, automatic_scale, most_steps, most_steps_across
from domain.charts.chart import ChartKind, Grouping, LegendPlace, Source
from domain.charts.editorial import ACCENT, PALETTE, Column, editorial, series_colors
from paths import FIXTURES_DIR

BANK = json.loads((FIXTURES_DIR.parent / "excel_axes.json").read_text(encoding="utf-8"))
# Lo que Excel deja fuera del eje, en puntos, cuando las etiquetas van debajo: con negativos van
# dentro y el largo que dice es mayor, pero la cuenta la hace con este.
AROUND = {
    row["size"]: row["height"] - row["length"]
    for row in BANK
    if row["kind"] != "bar" and row["low"] >= 0
}


def asked(row: dict) -> Scale:
    if row["kind"] == "bar":
        # Un dígito de Calibri de 10 puntos mide 5,07. Con negativos, las categorías van dentro.
        length = row["length"] - (8 if row["low"] < 0 else 0)
        most = most_steps_across(length, row["size"], len(f"{row['max']:.0f}") * 5.07)
    else:
        most = most_steps(row["height"] - AROUND[row["size"]], row["size"])
    return automatic_scale(row["low"], row["high"], most, by_points=row["kind"] == "scatter")


def of_excel(row: dict) -> tuple[float, float, float]:
    return pytest.approx((row["min"], row["max"], row["step"]), rel=1e-9, abs=1e-12)


@pytest.mark.parametrize("kind", ["column", "stacked", "line", "area", "scatter"])
def test_scale_is_the_one_excel_picks(kind):
    rows = [row for row in BANK if row["kind"] == kind]
    assert len(rows) >= 40
    for row in rows:
        scale = asked(row)
        assert (scale.low, scale.high, scale.step) == of_excel(row), row


def test_lying_axis_has_fewer_steps():
    rows = [row for row in BANK if row["kind"] == "bar"]
    wrong = [
        (row["low"], row["high"])
        for row in rows
        if ((s := asked(row)).low, s.high, s.step) != of_excel(row)
    ]
    assert wrong == []


def test_marks_are_round_numbers():
    assert Scale(0.0, 0.4, 0.1).marks() == (0.0, 0.1, 0.2, 0.3, 0.4)
    assert Scale(-10.0, 10.0, 5.0).marks() == (-10.0, -5.0, 0.0, 5.0, 10.0)
    assert Scale(0.0, 200.0, 50.0).share(150) == 0.75


def columns(count: int) -> list[Column]:
    return [Column(Source(saved=(f"S{i}",)), Source(saved=(1.0, 2.0, None))) for i in range(count)]


def test_one_color_stands_out_and_the_rest_are_gray():
    assert series_colors(1) == [ACCENT]
    first, *others = series_colors(4)
    assert first == ACCENT
    assert not set(others) & set(PALETTE)
    assert series_colors(6) == list(PALETTE)


def test_few_lines_carry_their_name_instead_of_a_legend():
    chart = editorial(ChartKind.LINE, columns(3), None, "Ventas")
    assert chart.legend is None
    # En el último punto que tiene un número, no en el vacío que le sigue.
    assert [[place for place, _ in one.point_labels] for one in chart.groups[0].series] == [[1]] * 3
    assert editorial(ChartKind.LINE, columns(5), None, "").legend is LegendPlace.TOP


def test_stacked_columns_go_one_over_another():
    group = editorial(ChartKind.COLUMN, columns(2), None, "", Grouping.STACKED).groups[0]
    assert (group.grouping, group.overlap) == (Grouping.STACKED, 1.0)


def test_a_ring_has_a_look_per_slice_and_no_axes():
    chart = editorial(ChartKind.DOUGHNUT, columns(1), None, "")
    assert len(chart.groups[0].series[0].points) == 3
    assert chart.groups[0].hole > 0.5
