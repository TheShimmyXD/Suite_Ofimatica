"""Un CSV como libro y de vuelta a su archivo."""

from __future__ import annotations

from datetime import datetime

import pytest

from domain.delimited.sheet_rows import TooBigError, cells_of, rows_of, sheet_name_for
from domain.sheets.references import MAX_COLUMN, MAX_ROW
from services.delimited.encoding import Encoding
from services.delimited.text_book import text_book
from services.delimited.text_files import (
    TextFormat,
    has_text_name,
    lost_text_file,
    read_text_file,
    with_rows,
)
from services.files.workbook_files import WorkbookFileError
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_workbook_info
from tests.services.test_delimited_files import SAMPLES

NOW = datetime(2026, 12, 25, 10, 0)


def _through_a_book(path):
    """Las filas del archivo después de pasar por el XML de un libro."""
    text = read_text_file(path)
    package = text_book(text.records, text.layout.decimal, "datos", NOW)
    info = read_workbook_info(package)
    sheet = read_sheet(package.parts[info.sheets[0].part].data, [])
    return text, sheet, info, rows_of(sheet, info.styles, text.layout.decimal)


@pytest.mark.parametrize("name", SAMPLES)
def test_a_file_that_went_through_a_book_comes_back_the_same(name, tmp_path) -> None:
    path = tmp_path / "datos.csv"
    path.write_bytes(SAMPLES[name])
    text, _, _, rows = _through_a_book(path)
    assert with_rows(text, text.format, rows, path.name).raw == SAMPLES[name]


def test_the_sheet_has_values_with_their_format(tmp_path) -> None:
    path = tmp_path / "datos.csv"
    path.write_bytes("código;valor;día\r\n007;1.234,50;2026-12-25\r\n;12%;=A1\r\n".encode())
    _, sheet, info, _ = _through_a_book(path)
    found = {
        spot: (cell.value, info.styles[cell.style].number_format)
        for row, cells in sheet.rows.items()
        for spot, cell in ((f"{row},{column}", cell) for column, cell in cells.items())
    }
    assert found == {
        "1,1": ("código", "General"),
        "1,2": ("valor", "General"),
        "1,3": ("día", "General"),
        "2,1": ("007", "General"),
        "2,2": (1234.5, "#,##0.00"),
        "2,3": (46381.0, "yyyy-mm-dd"),
        "3,2": (0.12, "0%"),
        "3,3": ("=A1", "General"),
    }
    assert all(cell.formula is None for cells in sheet.rows.values() for cell in cells.values())
    assert info.sheets[0].name == "datos"


def test_control_signs_and_line_ends_survive_the_xml(tmp_path) -> None:
    path = tmp_path / "datos.csv"
    raw = b'a\x01b;"dos\r\nlineas";_x0041_; borde \r\n'
    path.write_bytes(raw)
    text, sheet, _, rows = _through_a_book(path)
    assert [cell.value for cell in sheet.rows[1].values()] == list(text.records[0].fields)
    assert with_rows(text, text.format, rows, path.name).raw == raw


def test_what_was_chosen_replaces_what_the_file_had(tmp_path) -> None:
    path = tmp_path / "datos.csv"
    path.write_bytes("año;1,50\n".encode())
    text, sheet, info, _ = _through_a_book(path)
    wanted = TextFormat(",", ".", Encoding.WINDOWS)
    written = with_rows(text, wanted, rows_of(sheet, info.styles, "."), path.name)
    assert written.raw == "año,1.50\n".encode("cp1252")
    assert written.format == wanted
    assert read_text_file(path, TextFormat("|", ".", Encoding.UTF8)).records[0].fields == (
        "año;1,50",
    )


def test_a_new_file_is_written_like_excel_does() -> None:
    assert with_rows(None, TextFormat(), [["año", "1,5"], ["b"]], "x.csv").raw == (
        "\ufeffaño;1,5\r\nb;\r\n".encode()
    )


def test_what_does_not_fit_is_said(tmp_path) -> None:
    with pytest.raises(WorkbookFileError, match=r"x\.csv.*U\+03C9"):
        with_rows(None, TextFormat(encoding=Encoding.WINDOWS), [["\u03c9"]], "x.csv")
    path = tmp_path / "datos.csv"
    path.write_bytes(b"\xff\xfea")
    with pytest.raises(WorkbookFileError, match=r"datos\.csv"):
        read_text_file(path)
    records = read_text_file_of(tmp_path, b"a;b\r\n").records
    with pytest.raises(TooBigError, match="filas"):
        list(cells_of(records * (MAX_ROW + 1), ","))
    wide = read_text_file_of(tmp_path, b";" * MAX_COLUMN).records
    with pytest.raises(TooBigError, match="columnas"):
        list(cells_of(wide, ","))
    long = read_text_file_of(tmp_path, b"a" * 32_768).records
    with pytest.raises(TooBigError, match="caracteres"):
        list(cells_of(long, ","))


def read_text_file_of(folder, raw: bytes):
    path = folder / "otro.csv"
    path.write_bytes(raw)
    return read_text_file(path)


def test_a_workbook_with_a_text_name_is_not_text(tmp_path) -> None:
    path = tmp_path / "libro.csv"
    path.write_bytes(b"PK\x03\x04resto")
    assert read_text_file(path) is None
    path.write_bytes(b"PK;1\r\n")
    assert read_text_file(path).records[0].fields == ("PK", "1")
    assert has_text_name(path) and has_text_name(tmp_path / "A.TXT")
    assert not has_text_name(tmp_path / "libro.xlsx")


def test_the_digest_follows_the_bytes(tmp_path) -> None:
    one = read_text_file_of(tmp_path, b"a;b\r\n")
    assert one.digest() == read_text_file_of(tmp_path, b"a;b\r\n").digest()
    assert one.digest() != read_text_file_of(tmp_path, b"a;b\n").digest()
    assert lost_text_file(one.format).raw is None


@pytest.mark.parametrize(
    ("file", "sheet"),
    [("ventas", "ventas"), ("a/b[1]:*?", "ab1"), ("'x'", "x"), ("[]", ""), ("n" * 40, "n" * 31)],
)
def test_the_sheet_is_named_after_the_file(file: str, sheet: str) -> None:
    assert sheet_name_for(file) == sheet
