"""La clave de una hoja protegida. Los libros los arma tests/fixtures/protected_book.py."""

from __future__ import annotations

from dataclasses import replace

import pytest

from domain.sheets.protection_key import MAX_SPINS, ProtectionKey, UnknownKeyError, old_hash
from tests.fixtures.protected_book import modern_hash

SALT = "c3VpdGUtb2ZpbWF0aWNhMQ=="
KEY = ProtectionKey(
    algorithm="SHA-512",
    hashed=modern_hash("Clave ñ1", b"suite-ofimatica1", 50),
    salt=SALT,
    spins=50,
)


@pytest.mark.parametrize(
    ("password", "opens"),
    [
        ("Clave ñ1", True),
        ("clave ñ1", False),
        ("Clave ñ1 ", False),
        ("Clave n1", False),
        ("", False),
    ],
)
def test_only_the_exact_password_opens(password: str, opens: bool) -> None:
    assert KEY.opens_with(password) is opens


@pytest.mark.parametrize(
    "wrong",
    [{"algorithm": "WHIRLPOOL"}, {"spins": MAX_SPINS + 1}, {"spins": -1}, {"salt": "no es base64"}],
)
def test_what_cannot_be_checked_is_said(wrong: dict) -> None:
    with pytest.raises(UnknownKeyError):
        replace(KEY, **wrong).opens_with("Clave ñ1")


def test_old_key_is_the_number_of_the_file() -> None:
    key = ProtectionKey(old=f"{old_hash('vieja'):04X}")
    assert key.opens_with("vieja")
    assert not key.opens_with("otra")
