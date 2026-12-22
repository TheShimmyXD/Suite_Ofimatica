"""Lo que no es un libro da un mensaje claro, y guardar nunca pisa un archivo."""

from __future__ import annotations

import pytest

from paths import FIXTURES_DIR
from services.files.workbook_files import (
    WorkbookFileError,
    read_workbook,
    write_new_workbook,
)
from services.ooxml.package import CONTENT_TYPES, Package, Part

OLE = bytes.fromhex("d0cf11e0a1b11ae1")
# Fin de un zip vacío: con esto al final, zipfile.is_zipfile da por bueno cualquier archivo.
ZIP_END = b"PK\x05\x06" + bytes(18)


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"", "está vacío"),
        (b"\r\n<HTML><HEAD>", "página web"),
        (b"\xef\xbb\xbf<!DOCTYPE html><html>", "página web"),
        (OLE + bytes(512), "libro antiguo"),
        (OLE + bytes(512) + ZIP_END, "libro antiguo"),
        (OLE + "EncryptedPackage".encode("utf-16-le"), "contraseña"),
        (b"a;b;c\n1;2;3\n", "no es un libro de Excel"),
        (b"PK\x03\x04 cortado", "dañado"),
    ],
)
def test_file_that_is_not_a_workbook(tmp_path, raw, message):
    path = tmp_path / "sample.xlsx"
    path.write_bytes(raw)
    with pytest.raises(WorkbookFileError, match=message) as error:
        read_workbook(path)
    assert "sample.xlsx" in str(error.value)


def package_of_type(content_type: str) -> Package:
    types = (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Override PartName="/main.xml" ContentType="{content_type}"/></Types>'
    )
    return Package({CONTENT_TYPES: Part(types.encode(), (2026, 1, 1, 0, 0, 0), 8)})


def test_word_document_is_not_a_workbook(tmp_path):
    path = tmp_path / "sample.xlsx"
    kind = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
    write_new_workbook(package_of_type(kind), path)
    with pytest.raises(WorkbookFileError, match="no es un libro de Excel"):
        read_workbook(path)


def test_workbook_with_macros_is_accepted(tmp_path):
    path = tmp_path / "sample.xlsm"
    package = package_of_type("application/vnd.ms-excel.sheet.macroEnabled.main+xml")
    write_new_workbook(package, path)
    assert read_workbook(path) == package


def test_missing_file(tmp_path):
    with pytest.raises(WorkbookFileError, match="No existe"):
        read_workbook(tmp_path / "missing.xlsx")


def test_existing_file_is_never_overwritten(tmp_path):
    target = tmp_path / "sample.xlsx"
    target.write_bytes(b"original")
    with pytest.raises(WorkbookFileError, match="Ya existe"):
        write_new_workbook(read_workbook(FIXTURES_DIR / "cells.xlsx"), target)
    assert target.read_bytes() == b"original"
