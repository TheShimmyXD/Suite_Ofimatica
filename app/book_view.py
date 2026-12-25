"""Lo que la ventana sabe de un libro abierto: su nombre, sus pestañas y si tiene algo sin guardar."""

from __future__ import annotations

from app.desk_views import BookView, EditState, SheetTab, TextView
from app.protection import ProtectionBook
from app.workbooks import OpenWorkbook
from domain.sheets.workbook import Visibility


def book_view(
    book: OpenWorkbook, state: EditState, protection: ProtectionBook, *, is_new: bool
) -> BookView:
    def lock_of(index: int) -> str | None:
        """Una hoja de gráfico tiene otra protección, que la suite no quita."""
        found = protection.of_sheet(book, index) if book.info.sheets[index].has_cells else None
        return found and ("open" if found.key is None else "key")

    def tabs(visibility: Visibility) -> list[SheetTab]:
        return [
            SheetTab(index, sheet.name, sheet.has_cells, book.tab_color(index), lock_of(index))
            for index, sheet in enumerate(book.info.sheets)
            if sheet.visibility is visibility
        ]

    # Las ocultas del todo solo se ven desde las macros: Excel tampoco las ofrece.
    visible, hidden = tabs(Visibility.VISIBLE), tabs(Visibility.HIDDEN)
    name = book.path.stem if is_new else book.path.name
    written = book.text and book.text.format
    text = written and TextView(written.delimiter, written.decimal, written.encoding.value)
    return BookView(name, str(book.path), is_new, visible, hidden, state, text)
