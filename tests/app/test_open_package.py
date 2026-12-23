"""El libro abierto cuando cambia su paquete, que es lo que hacen las notas y lo pegado."""

from __future__ import annotations

from app.workbooks import open_workbook
from paths import FIXTURES_DIR


def test_undoing_a_note_leaves_the_book_without_changes() -> None:
    book = open_workbook(FIXTURES_DIR / "structure.xlsx")
    change = book.annotations.write(0, (1, 1), "una nota", "Prueba")
    assert book.has_changes
    book.annotations.undo(change)
    assert not book.has_changes
