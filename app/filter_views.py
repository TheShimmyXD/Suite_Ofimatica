"""Dónde van las flechas de los filtros de una hoja, para que la ventana las pinte."""

from __future__ import annotations

import logging

from app.book_content import BookContent
from app.filtering import saved_filter
from app.sheet_layout import FilterView
from services.files.workbook_files import WorkbookFileError

logger = logging.getLogger(__name__)


def filter_views(content: BookContent, index: int) -> list[FilterView]:
    """El filtro de la hoja y los de sus tablas."""
    found = []
    for table in (None, *content.sheet(index).tables):
        try:
            saved = saved_filter(content, index, table)
        except WorkbookFileError:
            # Un filtro que no se entiende no debe impedir que la hoja se vea.
            logger.warning("No se pudo leer el filtro de una hoja: se muestra sin sus flechas")
            continue
        if saved is not None:
            found.append(FilterView(saved.area, list(saved.filters), in_table=table is not None))
    return found
