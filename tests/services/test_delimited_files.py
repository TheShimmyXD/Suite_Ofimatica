"""Un CSV en bytes, de ida y de vuelta."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from domain.delimited.records import Layout
from services.delimited.delimited_files import DelimitedFile, read_delimited, write_delimited
from services.delimited.encoding import Encoding, EncodingError

BANK = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "excel_delimited.json").read_text(encoding="utf-8")
)
SAMPLES = {
    **{case["name"]: base64.b64decode(case["bytes"]) for case in BANK["cases"]["reads"]},
    **{f"excel_{n}": base64.b64decode(raw) for n, raw in BANK["found"]["writes"].items()},
    "utf16": "año;b\r\n".encode("utf-16"),
    "nada": b"",
}


def _write(found: DelimitedFile) -> bytes:
    rows = [record.fields for record in found.records]
    return write_delimited(rows, found.layout, found.encoding, found.records)


@pytest.mark.parametrize("name", SAMPLES)
def test_comes_back_byte_for_byte(name: str) -> None:
    assert _write(read_delimited(SAMPLES[name])) == SAMPLES[name]


@pytest.mark.parametrize(
    ("raw", "encoding"),
    [
        ("año".encode(), Encoding.UTF8),
        ("año".encode("utf-8-sig"), Encoding.UTF8_MARKED),
        ("año".encode("cp1252"), Encoding.WINDOWS),
        ("año".encode("utf-16"), Encoding.UTF16),
    ],
)
def test_finds_the_encoding(raw: bytes, encoding: Encoding) -> None:
    found = read_delimited(raw)
    assert (found.encoding, found.records[0].fields) == (encoding, ("año",))


def test_without_accents_it_is_the_one_of_excel() -> None:
    assert read_delimited(b"a;b\r\n").encoding is Encoding.WINDOWS


def test_what_is_asked_wins() -> None:
    found = read_delimited("ab,b;c".encode("utf-16-le"), Encoding.UTF16, ";")
    assert found.records[0].fields == ("ab,b", "c")
    assert read_delimited("\u00f1".encode(), Encoding.WINDOWS).records[0].fields[0] != "\u00f1"


def test_a_sign_that_does_not_fit_is_an_error() -> None:
    with pytest.raises(EncodingError, match=r"U\+03C9"):
        write_delimited([["\u03c9"]], Layout(), Encoding.WINDOWS)
    with pytest.raises(EncodingError):
        read_delimited(b"\xff", Encoding.UTF8)
