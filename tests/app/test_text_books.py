"""Un CSV como libro abierto: se edita, se guarda y cambia de formato."""

from __future__ import annotations

import shutil
from dataclasses import replace
from datetime import datetime

import pytest

from app.workbooks import OpenWorkbook, TextFormat, WorkbookFileError, open_workbook
from domain.sheets.cells import CellError, Formula
from domain.sheets.formatting import FormatChange
from domain.sheets.references import Area
from paths import FIXTURES_DIR
from services.delimited.encoding import Encoding
from services.files.workbook_files import backup_path, read_workbook
from services.ooxml.blank_book import blank_book

RAW = b'id;nombre;valor\r\n007;"Ana";1.234,50\r\n008;Luis;3\r\n'


@pytest.fixture
def path(tmp_path):
    found = tmp_path / "datos.csv"
    found.write_bytes(RAW)
    return found


def test_only_the_edited_row_changes(path) -> None:
    book = open_workbook(path)
    book.save()
    assert path.read_bytes() == RAW and not backup_path(path).exists()
    book.set_cell(0, 3, 3, 4.5)
    book.save()
    assert path.read_bytes() == RAW.replace(b"Luis;3", b"Luis;4,5")
    assert backup_path(path).read_bytes() == RAW
    assert not book.has_changes
    book.set_cell(0, 4, 1, "009")
    book.save()
    assert path.read_bytes().endswith(b"Luis;4,5\r\n009;;\r\n")
    assert backup_path(path).read_bytes() == RAW


def test_a_formula_goes_as_its_result(path) -> None:
    book = open_workbook(path)
    book.set_cell(0, 4, 3, Formula("SUM(C2:C3)"))
    book.set_cell(0, 5, 3, Formula("1/0"))
    book.recalculate()
    assert book.sheet(0).cell(5, 3).value == CellError("#DIV/0!")
    book.save()
    assert path.read_bytes().endswith("\r\n;;1237,5\r\n;;#¡DIV/0!\r\n".encode("cp1252"))


def test_another_program_changed_the_file(path) -> None:
    book = open_workbook(path)
    book.set_cell(0, 3, 3, 4.0)
    path.write_bytes(RAW + b"x\r\n")
    with pytest.raises(WorkbookFileError, match="cambió en el disco"):
        book.save()
    assert path.read_bytes() == RAW + b"x\r\n"


def test_opens_as_it_is_told(path) -> None:
    assert open_workbook(path).text.format == TextFormat(";", ",", Encoding.WINDOWS)
    book = open_workbook(path, TextFormat(";", ".", Encoding.WINDOWS))
    assert book.sheet(0).cell(2, 3).value == "1.234,50"
    assert book.info.sheets[0].name == "datos"


def test_a_workbook_becomes_a_csv_and_goes_back(tmp_path) -> None:
    source = shutil.copyfile(FIXTURES_DIR / "cells.xlsx", tmp_path / "libro.xlsx")
    before = source.read_bytes()
    book = open_workbook(source)
    book.save_as(tmp_path / "hoja", wanted=TextFormat(",", ".", Encoding.UTF8))
    target = tmp_path / "hoja.csv"
    assert book.path == target and not book.has_changes
    assert target.read_bytes() and not target.read_bytes().startswith(b"\xef\xbb\xbf")
    assert open_workbook(target).text.format == book.text.format
    book.save_as(tmp_path / "vuelta.xlsx")
    assert book.text is None
    assert (
        read_workbook(tmp_path / "vuelta.xlsx").parts.keys() == read_workbook(source).parts.keys()
    )
    assert source.read_bytes() == before


def test_a_csv_name_is_enough(tmp_path) -> None:
    book = open_workbook(FIXTURES_DIR / "cells.xlsx")
    book.save_as(tmp_path / "hoja.csv")
    assert book.text.format == TextFormat()
    with pytest.raises(WorkbookFileError, match="Ya existe"):
        book.save_as(tmp_path / "hoja.csv")


def test_saving_over_itself_with_another_format(path) -> None:
    book = open_workbook(path)
    book.save_as(path, overwrite=True, wanted=TextFormat("\t", ".", Encoding.UTF8_MARKED))
    assert path.read_bytes() == (
        b"\xef\xbb\xbfid\tnombre\tvalor\r\n007\tAna\t1,234.50\r\n008\tLuis\t3\r\n"
    )
    assert backup_path(path).read_bytes() == RAW
    book.set_cell(0, 3, 3, 5.0)
    book.save()
    assert b"Luis\t5\r\n" in path.read_bytes() and backup_path(path).read_bytes() == RAW


def test_over_another_file_leaves_its_backup(path, tmp_path) -> None:
    other = tmp_path / "otro.csv"
    other.write_bytes(b"viejo\r\n")
    open_workbook(path).save_as(other, overwrite=True)
    assert other.read_bytes() == path.read_bytes() == RAW
    assert backup_path(other).read_bytes() == b"viejo\r\n"
    # Sin la extensión, nadie aceptó pisar el que ya existe.
    with pytest.raises(WorkbookFileError, match="Ya existe"):
        open_workbook(path).save_as(tmp_path / "otro", overwrite=True, wanted=TextFormat())


def test_only_the_shown_sheet_goes(tmp_path) -> None:
    book = open_workbook(FIXTURES_DIR / "formulas.xlsx")
    second = next(i for i, sheet in enumerate(book.info.sheets) if i and sheet.has_cells)
    book.set_cell(second, 1, 1, "de la otra")
    book.save_as(tmp_path / "x.csv", index=second)
    assert "de la otra" in (tmp_path / "x.csv").read_text(encoding="utf-8-sig")
    book.set_cell(second, 1, 1, "otra vez")
    book.save(second)
    assert "otra vez" in (tmp_path / "x.csv").read_text(encoding="utf-8-sig")


def test_dates_of_a_1904_book(tmp_path) -> None:
    package = blank_book(datetime(2026, 12, 25))
    part = package.parts["xl/workbook.xml"]
    data = part.data.replace(b"<workbookPr/>", b'<workbookPr date1904="1"/>')
    package.parts["xl/workbook.xml"] = replace(part, data=data)
    book = OpenWorkbook(package, tmp_path / "libro.xlsx")
    book.set_cell(0, 1, 1, 44919.0)
    book.format_cells(0, Area(1, 1, 1, 1), FormatChange(number_format="yyyy-mm-dd"))
    book.save_as(tmp_path / "x.csv")
    assert (tmp_path / "x.csv").read_text(encoding="utf-8-sig").startswith("2026-12-25")


def test_a_sign_that_does_not_fit_leaves_everything_as_it_was(path) -> None:
    book = open_workbook(path, TextFormat(encoding=Encoding.WINDOWS))
    book.set_cell(0, 2, 2, "\u03c9")
    with pytest.raises(WorkbookFileError, match=r"U\+03C9"):
        book.save()
    assert path.read_bytes() == RAW and book.has_changes


def test_the_backup_is_read_with_the_same_format(path) -> None:
    book = open_workbook(path, TextFormat(";", ".", Encoding.UTF8))
    book.set_cell(0, 3, 3, 4.0)
    book.save()
    again = book.with_package(book.read_backup())
    assert again.sheet(0).cell(2, 3).value == "1.234,50"
    assert again.sheet(0).cell(3, 3).value == 3.0
    again.save()
    assert path.read_bytes() == RAW
