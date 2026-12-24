"""El texto que va y viene de otros programas, contra lo que hizo Excel (excel_copying.json)."""

from __future__ import annotations

import pytest

from domain.sheets.plain_text import joined_text, split_text


@pytest.mark.parametrize(
    ("text", "rows"),
    [
        ("1\t2\r\n3\t4\r\n", [["1", "2"], ["3", "4"]]),
        # Así copian los programas de Linux: el último salto no es otra fila.
        ("1\t2\n3\t4\n", [["1", "2"], ["3", "4"]]),
        ("a\t\tb\r\n\r\nc", [["a", "", "b"], [""], ["c"]]),
        ("a\t", [["a", ""]]),
        ("\r\n", [[""]]),
        ("", [[""]]),
        ('"a ""b"" c"\tuna "cita"', [['a "b" c', 'una "cita"']]),
        ('"dos\r\nlíneas"\tx', [["dos\nlíneas", "x"]]),
        ('"a\tb"', [["a\tb"]]),
        ('""\tx', [["", "x"]]),
        ('"sin cerrar\tx', [["sin cerrar\tx"]]),
        ('"cita" y algo\tx', [["cita y algo", "x"]]),
    ],
)
def test_text_is_split_as_excel_does(text: str, rows: list[list[str]]) -> None:
    assert split_text(text) == rows


def test_what_is_copied_is_read_back_the_same() -> None:
    rows = [["a", "", 'con "comillas"'], ['dos\n"líneas"', "tab\tdentro", " x "], ["", "", ""]]
    assert split_text(joined_text(rows)) == rows


def test_only_a_break_or_a_tab_needs_quotes() -> None:
    assert joined_text([['con "comillas"', 'a\n"b"']]) == 'con "comillas"\t"a\n""b"""\r\n'
