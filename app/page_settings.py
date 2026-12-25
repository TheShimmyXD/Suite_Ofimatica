"""El papel, los márgenes y la escala de una hoja del libro abierto."""

from __future__ import annotations

from app.book_content import BookContent
from domain.printing.page_setup import PageSettings, check_settings
from domain.sheets.history import Change, Snapshot
from services.files.workbook_files import WorkbookFileError
from services.ooxml.package import PackageError
from services.ooxml.page_reader import read_page_setup
from services.ooxml.page_writer import with_page_settings
from services.ooxml.sheet_tail import changed_extras


def page_settings(content: BookContent, index: int) -> PageSettings:
    content.check_has_cells(index)
    return read_page_setup(content.package, content.info.sheets[index].part, index).settings


def set_page(content: BookContent, index: int, wanted: PageSettings) -> Change:
    """
    Pone esos ajustes. Ninguna fórmula los lee, así que solo cambia la parte de la hoja. En una
    hoja protegida Excel también deja.
    """
    now = page_settings(content, index)
    check_settings(now, wanted)
    part = content.info.sheets[index].part
    try:
        package = with_page_settings(content.package, part, now, wanted)
        before, after = changed_extras(content.package, package, part)
    except PackageError as exc:
        name = content.info.sheets[index].name
        raise WorkbookFileError(f"No se pudo cambiar la página de {name}: {exc}.") from exc
    content.change_extras(index, package)
    return Change(index, Snapshot({}, extras=before), Snapshot({}, extras=after))
