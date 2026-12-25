"""Leer y escribir CSV. Los casos medidos en Excel están en tests/fixtures/excel_delimited.json."""

from __future__ import annotations

import base64
import json
import random
from pathlib import Path

import pytest

from domain.delimited.guessing import guess_delimiter, guess_layout, split_announcement
from domain.delimited.records import Layout, read_records, write_records
from domain.delimited.values import GENERAL, field_text, read_field
from domain.sheets.cells import CellError

BANK = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "excel_delimited.json").read_text(encoding="utf-8")
)
READS = {case["name"]: base64.b64decode(case["bytes"]) for case in BANK["cases"]["reads"]}
WRITES = {name: base64.b64decode(raw) for name, raw in BANK["found"]["writes"].items()}
_MARK = b"\xef\xbb\xbf"
# Excel ejecuta las fórmulas y lee como Windows un UTF-8 sin marca o con sep=: aquí no, a sabiendas.
LEFT_OUT = {"logicos", "tilde_utf8_sin_bom", "sep_con_bom"}


def _guess(text: str) -> Layout:
    announced, rest = split_announcement(text)
    delimiter = announced or guess_delimiter(rest)
    return guess_layout(rest, read_records(rest, delimiter), delimiter, announced is not None)


@pytest.mark.parametrize("name", sorted(READS.keys() - LEFT_OUT))
def test_splits_like_excel(name: str) -> None:
    raw = READS[name]
    announced, text = split_announcement(
        raw.decode("utf-8-sig" if raw.startswith(_MARK) else "cp1252")
    )
    records = read_records(text, announced or ";")
    cells = BANK["found"]["reads"][name]
    texts = [cell for cell in cells if isinstance(cell[2], str) and not cell[4]]
    assert texts or name in ("largo", "fechas", "numero_entre_comillas")
    for row, column, value, *_ in texts:
        assert records[row - 1].fields[column - 1] == value


@pytest.mark.parametrize("name", ["ceros", "fechas", "numero_entre_comillas", "espacios"])
def test_reads_the_same_value_or_keeps_the_text(name: str) -> None:
    records = read_records(READS[name].decode("cp1252"), ";")
    typed = 0
    for row, column, value, *_ in BANK["found"]["reads"][name]:
        text = records[row - 1].fields[column - 1]
        found = read_field(text, ",").value
        if isinstance(found, float):
            assert found == pytest.approx(value, abs=1e-9)
            typed += 1
        else:
            assert found == text
    assert typed or name == "espacios"


def test_quotes_like_excel() -> None:
    raw = WRITES["utf8"].decode("utf-8-sig")
    rows = [record.fields for record in read_records(raw, ";")]
    assert write_records(rows, Layout()) == raw


@pytest.mark.parametrize(
    ("text", "decimal", "value", "code"),
    [
        ("7", ",", 7.0, GENERAL),
        ("-3,25", ",", -3.25, GENERAL),
        ("1,50", ",", 1.5, "0.00"),
        ("1.50", ".", 1.5, "0.00"),
        ("1.234,5", ",", 1234.5, "#,##0.0"),
        ("1,234.5", ".", 1234.5, "#,##0.0"),
        ("12%", ",", 0.12, "0%"),
        ("12.5%", ".", 0.125, "0.0%"),
        ("2026-12-25", ",", 46381.0, "yyyy-mm-dd"),
        ("05/01/2026", ".", 46027.0, "dd/mm/yyyy"),
        ("12:30", ",", 0.5208333333333334, "hh:mm"),
        ("2026-12-25T12:30:00", ".", 46381.520833333336, "yyyy-mm-dd\\Thh:mm:ss"),
        ("VERDADERO", ",", True, GENERAL),
        ("0,1234567890123", ",", 0.1234567890123, GENERAL),
        ("", ",", None, GENERAL),
    ],
)
def test_reads_a_value_that_writes_back_the_same(
    text: str, decimal: str, value: object, code: str
) -> None:
    found = read_field(text, decimal)
    assert found.value == pytest.approx(value)
    assert found.code == code
    assert field_text(found.value, found.code, decimal) == text


@pytest.mark.parametrize(
    "text",
    [
        *("007", "+4", "-0", "1.5", "1E3", "12345678901234567", "=1+2", "@SUMA(1)", " 5 "),
        # Con 16 cifras y un 0 al final sí cabe, pero sus vecinos de columna no.
        "1885142035985750",
        *("31/02/2026", "2026-13-01", "25:00", "1/2", "00,5", "1.23,4", "TRUE", "#N/D"),
        *("2026-12-25X10:20", "\u0663"),
    ],
)
def test_keeps_as_text_what_would_change(text: str) -> None:
    assert read_field(text, ",").value == text


def test_writes_what_a_cell_shows_with_all_its_figures() -> None:
    assert field_text(12345678901234.0, GENERAL, ",") == "12345678901234"
    assert field_text(1234.5, "#,##0.00", ".") == "1,234.50"
    assert field_text(46381.0, "dd.mm.yyyy", ".") == "25.12.2026"
    assert field_text("a,b.c", GENERAL, ".") == "a,b.c"
    assert field_text(CellError("#N/A"), GENERAL, ",") == "#N/D"
    assert field_text(44919.0, "yyyy-mm-dd", ",", uses_1904=True) == "2026-12-25"
    assert field_text(44919.0, "0.0", ",", uses_1904=True) == "44919,0"
    assert field_text(-1.5, "yyyy-mm-dd", ".") == "-1.5"


@pytest.mark.parametrize(
    ("text", "delimiter"),
    [
        ("a;1,5\r\nb;2,5\r\n", ";"),
        ("a,b,1.5\nc,d,2.5\n", ","),
        ("a\tb, c\nd\te\n", "\t"),
        ("a|b\nc|d\n", "|"),
        ('"x;y",1\n"z",2\n', ","),
        ("palabra\notra\n", ";"),
        ("", ";"),
    ],
)
def test_guesses_the_delimiter(text: str, delimiter: str) -> None:
    assert guess_delimiter(text) == delimiter


def test_guesses_the_rest() -> None:
    assert _guess("a;1.5\nb;2.25") == Layout(";", ".", "\n", closes_last=False)
    assert _guess("a;1.234\r\nb;2,5\r\n") == Layout()
    assert _guess("a;1.234;5.678\r\nb;2,5;x\r\n") == Layout()
    assert _guess("a,1\r\n").decimal == "."
    assert _guess('"a","1,5"\r\n"b","2"\r\n') == Layout(",", ",", quotes_all=True)
    assert _guess("sep=|\na|b\n") == Layout("|", ",", "\n", announces=True)
    assert _guess("") == Layout()


def test_an_unchanged_row_stays_as_it_was_written() -> None:
    text = '"a";b\n"1";2\r\n;;\n\nx;"y"z'
    originals = read_records(text, ";")
    rows = [list(record.fields) for record in originals]
    layout = _guess(text)
    assert write_records(rows, layout, originals) == text
    rows[1][1] = "3;4"
    assert write_records(rows, layout, originals) == '"a";b\n1;"3;4";\n;;\n\nx;"y"z'
    del rows[0]
    assert write_records(rows, layout, originals).startswith('1;"3;4";\n')


def test_a_column_more_or_less_changes_every_row() -> None:
    text = '"a";b;c\r\n1;2;3\r\nx;;\r\ny\r\n'
    originals, layout = read_records(text, ";"), _guess(text)
    fewer = write_records([["a", "b"], ["1", "2"], ["x"], ["y"]], layout, originals)
    assert fewer == "a;b\r\n1;2\r\nx;\r\ny\r\n"
    more = write_records([["a", "b", "c", "d"], ["1", "2", "3"], ["x"], ["y"]], layout, originals)
    assert more == "a;b;c;d\r\n1;2;3;\r\nx;;;\r\ny\r\n"
    kept = write_records([["z", "", "", "d"], ["a", "b", "c"]], layout, originals)
    assert kept == 'z;;;d\r\n"a";b;c;\r\n'


def test_an_open_quote_does_not_swallow_the_new_column() -> None:
    originals = read_records('a;b\r\nc;"d', ";")
    written = write_records([["a", "b", "x"], ["c", "d"]], Layout(), originals)
    assert written == "a;b;x\r\nc;d;\r\n"


def test_what_was_empty_at_the_end_stays() -> None:
    text = "a;b;\n1;2;\n;;\n\n"
    originals, layout = read_records(text, ";"), _guess(text)
    assert write_records([["a", "b"], ["1", "3"]], layout, originals) == "a;b;\n1;3;\n;;\n\n"
    assert write_records([["1", "2"]], layout, originals) == "1;2;\n;;\n\n"
    longer = write_records([["a", "b"], ["1", "2"], ["x"]], layout, originals)
    assert longer == "a;b;\n1;2;\nx;;\n;;\n"


def test_a_new_row_follows_the_file() -> None:
    text = '"a","b"\r\n'
    written = write_records([["a", "b"], ["c"]], _guess(text), read_records(text, ","))
    assert written == '"a","b"\r\n"c",""\r\n'


def test_any_text_comes_back_the_same() -> None:
    chance = random.Random(7)
    for _ in range(3000):
        text = "".join(chance.choices('a1;,"\r\n\t 0.-', k=chance.randrange(30)))
        for delimiter in ";,\t":
            records = read_records(text, delimiter)
            assert "".join(record.raw + record.end for record in records) == text
            values = [[read_field(field, ",") for field in record.fields] for record in records]
            rows = [[field_text(one.value, one.code, ",") for one in row] for row in values]
            layout = guess_layout(text, records, delimiter, False)
            assert write_records(rows, layout, records) == text


def test_an_open_quote_in_a_big_file_does_not_stall() -> None:
    assert len(read_records('"' + 'a""b;\n' * 200_000, ";")) == 1
