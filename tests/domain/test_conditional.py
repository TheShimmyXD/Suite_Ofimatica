"""El formato condicional contra lo que mostró Excel (tests/fixtures/excel_rules.json)."""

from __future__ import annotations

import json

import pytest

from domain.conditional.bars import DataBar, LimitKind, bar_span, limit_value
from domain.conditional.rules import changed_style, compares, find_repeated
from domain.formulas.moving import on_sheet
from domain.sheets.cells import CellError
from domain.sheets.references import Area, column_letters
from paths import FIXTURES_DIR
from services.ooxml.conditional_reader import read_looks, read_rules
from services.ooxml.package import read_package
from services.ooxml.relations import parse_part
from services.ooxml.workbook_reader import read_workbook_info
from tests.fixtures.ruled_book import BARS, LOOKS, REPEATED, VALUES, compared_columns, look_cell

BANK = json.loads((FIXTURES_DIR.parent / "excel_rules.json").read_text(encoding="utf-8"))
PACKAGE = read_package((FIXTURES_DIR / "rules.xlsx").read_bytes())
RULE_LOOKS = read_looks(parse_part(PACKAGE, "xl/styles.xml"))
INFO = read_workbook_info(PACKAGE)
# Lo que ocupa una barra en una columna de 96 píxeles: sin la línea y con un píxel a cada lado.
WIDTH = 93
# Empates de medio píxel, que Excel no redondea siempre igual, y el largo mínimo de la extensión, que Excel corre un 5 %.
KNOWN = {"Q2", "F4", "Y5"} | {f"T{row}" for row in range(1, 11)}


def _rules(sheet: int) -> tuple:
    return read_rules(PACKAGE, f"xl/worksheets/sheet{sheet}.xml", RULE_LOOKS).rules


def _number(text: str) -> float | None:
    """Con la coma decimal del Excel del banco, 1.0 no es un número."""
    try:
        return None if "." in text else float(text)
    except ValueError:
        return None


def test_compares_like_excel() -> None:
    literals = {"5": 5.0, "0": 0.0, "7.5": 7.5, "0.3": 0.3, "TRUE": True, "$Z$1": 5.0}
    literals |= {"$Z$2": "abc", "$Z$3": None, "$Z$5": True, "$Z$6": "5"}
    checked = 0
    for letters, (operator, *texts) in compared_columns():
        if not all(text in literals or text.startswith('"') for text in texts):
            continue
        operands = [literals[t] if t in literals else t.strip('"') for t in texts]
        for row, value in enumerate(VALUES, 1):
            if value in ("=NA()", "=1/0"):
                continue
            known = {"=TRUE": True, "=FALSE": False, '=""': ""}
            cell = known.get(value, value) if isinstance(value, str) else value
            cell = float(cell) if type(cell) is int else cell
            expected = f"{letters}{row}" in BANK["Comparar"][0]
            assert compares(cell, operator, operands) == expected, (operator, texts, value)
            checked += 1
    assert checked > 500


def test_repeated_like_excel() -> None:
    known = {"=TRUE": True, "=FALSE": False, '=""': "", "=NA()": CellError("#N/A")}
    known |= {
        "=1/0": CellError("#DIV/0!"),
        "=0.1+0.2": 0.1 + 0.2,
        "=0.1": 0.1,
        "=1": 1.0,
        "=2": 2.0,
    }
    for where, values in REPEATED:
        zones = [Area.parse(zone) for zone in where.split()]
        spots = [(row, z.left) for z in zones for row in range(z.top, z.bottom + 1)]
        cells = [known.get(v, v) if isinstance(v, str) else v for v in values]
        found = find_repeated(zip(spots, cells, strict=True), _number)
        expected = {s for s in spots if f"{column_letters(s[1])}{s[0]}" in BANK["Repetidos"][0]}
        assert found == expected, where


@pytest.mark.parametrize("number", range(len(LOOKS)))
def test_looks_like_excel(number: int) -> None:
    row, column = look_cell(number)
    looks = []
    for rule in _rules(4):
        if rule.covers(row, column):
            looks.append(rule.look)
            if rule.stops:
                break
    style = changed_style(INFO.styles[LOOKS[number].base], looks)
    excel = BANK["Aspecto"][0][f"{column_letters(column)}{row}"]
    font, css = style.font, INFO.palette.css
    assert (font.bold, font.italic, font.strike) == (
        excel["bold"],
        excel["italic"],
        excel["strike"],
    )
    assert (font.underline is not None) == (excel["underline"] != -4142)
    if style.number_format != "[Red]0.0":
        assert (css(font.color) or "#000000") == _css(excel["color"])
    pattern = style.fill.pattern or "none"
    assert (pattern != "none") == (excel["pattern"] != -4142)
    if pattern != "none":
        back = style.fill.foreground if pattern == "solid" else style.fill.background
        assert (css(back) or "#ffffff") == _css(excel["fill"])
    for side in ("left", "right", "top", "bottom"):
        line = getattr(style.border, side)
        assert (line.style in (None, "none")) == (excel[side] is None), side
        if excel[side] is not None:
            assert (css(line.color) or "#000000") == _css(excel[side][2])


def _css(color: float) -> str:
    number = int(color)
    return f"#{number & 255:02x}{number >> 8 & 255:02x}{number >> 16:02x}"


@pytest.mark.parametrize("number", range(1, len(BARS) + 1))
def test_bars_like_excel(number: int) -> None:
    values, letters = BARS[number - 1].values, column_letters(number)
    bar = next(rule.bar for rule in _rules(5) if rule.covers(1, number))
    numbers = [float(v) for v in values if isinstance(v, int | float)]

    def given(text: str) -> float | None:
        return {"$A$1": 4.0, "$A$4*2": 24.0}.get(text) if "$" in text else float(text or 0)

    low, high = (limit_value(limit, numbers, given(limit.formula)) for limit in (bar.low, bar.high))
    for row, value in enumerate(values, 1):
        ref = f"{letters}{row}"
        if ref in KNOWN:
            continue
        runs = [run for run in BANK["Barras"][ref] if run[0] > 0 and run[2] != "000000"]
        expected = (runs[0][0] - 2, runs[-1][1] - 1) if runs else None
        got = None
        if isinstance(value, int | float):
            got = _pixels(bar, bar_span(bar, float(value), low, high, min(numbers) < 0))
        assert got == expected, (ref, value)


def _pixels(bar: DataBar, span: object) -> tuple[int, int] | None:
    """Desde y hasta, sin contar el último, como los pintará la ventana."""
    if span is None:
        return None
    line = 1 if span.shows_axis else 0
    zero = int((WIDTH - line) * span.origin + 0.5)
    side = zero if span.backwards else WIDTH - line - zero
    length = int(side * span.share + 0.5)
    start = zero - length if span.backwards else zero + line
    if not length:
        return None
    return (WIDTH - start - length, WIDTH - start) if bar.right_to_left else (start, start + length)


def test_limits_of_the_extension_count_only_if_automatic() -> None:
    bars = [rule.bar for rule in _rules(5)]
    assert bars[0].low.kind is LimitKind.AUTO_MIN
    assert bars[18].low.kind is LimitKind.MIN


def test_formula_written_from_another_sheet() -> None:
    assert on_sheet('SUM(A1:$B2,Otra!C3)&"D4"', "Mi hoja") == "SUM('Mi hoja'!A1:$B2,Otra!C3)&\"D4\""
    assert on_sheet("A:A+Tabla[A1]+Nombre", "Hoja1") == "Hoja1!A:A+Tabla[A1]+Nombre"
