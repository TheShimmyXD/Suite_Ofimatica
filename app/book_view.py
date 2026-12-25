"""Lo que la ventana sabe de un libro abierto: su nombre, sus pestañas y si tiene algo sin guardar."""

from __future__ import annotations

from app.desk_views import BookView, EditState, SheetTab
from app.workbooks import OpenWorkbook
from domain.sheets.workbook import Visibility


def book_view(book: OpenWorkbook, state: EditState, *, is_new: bool) -> BookView:
    def tabs(visibility: Visibility) -> list[SheetTab]:
        return [
            SheetTab(index, sheet.name, sheet.has_cells, book.tab_color(index))
            for index, sheet in enumerate(book.info.sheets)
            if sheet.visibility is visibility
        ]

    # Las ocultas del todo solo se ven desde las macros: Excel tampoco las ofrece.
    visible, hidden = tabs(Visibility.VISIBLE), tabs(Visibility.HIDDEN)
    name = book.path.stem if is_new else book.path.name
    return BookView(name, str(book.path), is_new, visible, hidden, state)
