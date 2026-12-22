"""El paquete conserva partes, orden, fechas y compresión, y rechaza zips que no sirven."""

from __future__ import annotations

import io
import zipfile

import pytest

from services.ooxml.package import CONTENT_TYPES, PackageError, read_package


def make_zip(items: list[tuple[str, bytes, int]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        for name, data, compress_type in items:
            info = zipfile.ZipInfo(name, (2020, 5, 4, 3, 2, 2))
            info.compress_type = compress_type
            book.writestr(info, data)
    return buffer.getvalue()


def test_round_trip_keeps_order_dates_and_compression():
    raw = make_zip(
        [
            ("xl/b.xml", b"<b/>", zipfile.ZIP_DEFLATED),
            (CONTENT_TYPES, b"<Types/>", zipfile.ZIP_DEFLATED),
            ("xl/media/a.png", b"\x89PNG", zipfile.ZIP_STORED),
        ]
    )
    package = read_package(raw)
    assert list(package.parts) == ["xl/b.xml", CONTENT_TYPES, "xl/media/a.png"]
    assert read_package(package.to_bytes()) == package


def test_corrupt_part_is_rejected():
    raw = make_zip([(CONTENT_TYPES, b"<Types>contenido</Types>", zipfile.ZIP_STORED)])
    with pytest.raises(PackageError, match="dañado"):
        read_package(raw.replace(b"contenido", b"cambiado!"))


def test_truncated_zip_is_rejected():
    raw = make_zip([(CONTENT_TYPES, b"<Types/>" * 50, zipfile.ZIP_STORED)])
    with pytest.raises(PackageError, match="dañado"):
        read_package(raw[:100])


def test_plain_zip_is_not_an_office_file():
    with pytest.raises(PackageError, match="no un archivo de Office"):
        read_package(make_zip([("notes.txt", b"hola", zipfile.ZIP_STORED)]))


def test_repeated_part_is_rejected():
    items = [(CONTENT_TYPES, b"<Types/>", zipfile.ZIP_STORED)] * 2
    with pytest.warns(UserWarning, match="Duplicate name"):
        raw = make_zip(items)
    with pytest.raises(PackageError, match="mismo nombre"):
        read_package(raw)
