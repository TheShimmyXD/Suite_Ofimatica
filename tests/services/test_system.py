"""Lo que se le pide al sistema, sin abrir nada de verdad."""

from __future__ import annotations

import webbrowser
from types import SimpleNamespace

import pytest

from services.desktop import system


@pytest.mark.parametrize(
    ("gecos", "name"), [("Ana Ruiz,,,", "Ana Ruiz"), ("Ana", "Ana"), ("", "ana"), (",,,", "ana")]
)
def test_the_name_is_the_full_one_or_the_account(monkeypatch, gecos, name):
    monkeypatch.setattr(system.getpass, "getuser", lambda: "ana")
    monkeypatch.setattr(
        system, "pwd", SimpleNamespace(getpwnam=lambda _: SimpleNamespace(pw_gecos=gecos))
    )
    assert system.user_name() == name


def test_windows_says_only_the_account(monkeypatch):
    monkeypatch.setattr(system.getpass, "getuser", lambda: "ana")
    monkeypatch.setattr(system, "pwd", None)
    assert system.user_name() == "ana"


def test_an_unknown_user_has_no_name(monkeypatch):
    def fail() -> str:
        raise OSError

    monkeypatch.setattr(system.getpass, "getuser", fail)
    assert system.user_name() == ""


def test_an_address_goes_to_the_browser_as_it_is(monkeypatch):
    seen = []
    monkeypatch.setattr(webbrowser, "open", lambda address: not seen.append(address))
    assert system.open_address("mailto:a@b.c?subject=x")
    assert seen == ["mailto:a@b.c?subject=x"]

    def fail(_: str) -> bool:
        raise webbrowser.Error

    monkeypatch.setattr(webbrowser, "open", fail)
    assert not system.open_address("https://example.com/")
