"""Lo que una hoja dice de sus filas y columnas enteras: <sheetFormatPr>, <cols> y <row>."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from domain.sheets.cells import ColumnFormat, RowFormat
from domain.sheets.lines import LineDefaults
from services.ooxml.xml_splice import set_attribute


@dataclass(frozen=True, slots=True)
class NewLines:
    """
    Cómo quedan las columnas (todas) y las medidas por defecto; None es que no cambiaron.
    usual_width es el ancho de una columna de la que no se dice nada, en caracteres.
    """

    columns: Sequence[ColumnFormat] | None
    defaults: LineDefaults | None
    usual_width: float


def with_row_format(tag: bytes, row: RowFormat) -> bytes:
    """La etiqueta de una fila con su alto, su estilo y si se ve. Lo demás queda igual."""
    tag = set_attribute(tag, "s", None if row.style is None else str(row.style))
    tag = set_attribute(tag, "customFormat", None if row.style is None else "1")
    tag = set_attribute(tag, "ht", None if row.height is None else f"{row.height:g}")
    tag = set_attribute(tag, "customHeight", "1" if row.is_fixed else None)
    return set_attribute(tag, "hidden", "1" if row.hidden else None)


def with_defaults(tag: bytes, new: LineDefaults) -> bytes:
    """La etiqueta <sheetFormatPr> con esas medidas."""
    width = None if new.column_width is None else f"{new.column_width:.10g}"
    tag = set_attribute(tag, "defaultColWidth", width)
    # Sin customHeight, el alto escrito no manda: Excel usa el de la letra normal.
    tag = set_attribute(tag, "customHeight", None if new.row_height is None else "1")
    if new.row_height is not None:
        tag = set_attribute(tag, "defaultRowHeight", f"{new.row_height:g}")
    return set_attribute(tag, "zeroHeight", "1" if new.rows_hidden else None)


def columns_xml(prefix: str, olds: Sequence[dict[str, str]], new: NewLines) -> bytes:
    """
    <cols> con esas columnas. De las que había (olds, los atributos de cada <col>) siguen los que
    la suite no cambia, como los de agrupar. Vacío si no queda ninguna: Excel no abre una lista
    sin nada.
    """
    lines = []
    for item in new.columns or ():
        start = item.first
        while start <= item.last:
            old, end = _old_at(olds, start, item.last)
            lines.append(_column_xml(prefix, start, end, old, item, new.usual_width))
            start = end + 1
    if not lines:
        return b""
    return f"<{prefix}cols>{''.join(lines)}</{prefix}cols>".encode()


def _old_at(olds: Sequence[dict[str, str]], start: int, last: int) -> tuple[dict[str, str], int]:
    """Lo que el archivo decía de esa columna, y hasta cuál dice lo mismo sin pasar de last."""
    end = last
    for old in olds:
        first, until = int(old["min"]), int(old["max"])
        if first <= start <= until:
            return old, min(until, last)
        if first > start:
            end = min(end, first - 1)
    return {}, end


def _column_xml(
    prefix: str, first: int, last: int, old: dict[str, str], new: ColumnFormat, usual: float
) -> str:
    kept = {key: value for key, value in old.items() if "}" not in key}
    old_width = float(kept["width"]) if "width" in kept else None
    # Oculta sin ancho propio: Excel escribe 0, y al mostrarla vuelve al de la hoja.
    width = new.width if new.width is not None else 0.0 if new.hidden else usual
    is_own = new.width is not None and new.width != old_width
    kept |= {"min": str(first), "max": str(last), "width": f"{width:.10g}"}
    changes = {
        "style": str(new.style) if new.style else None,
        "hidden": "1" if new.hidden else None,
        "bestFit": "1" if new.fits else None,
        "customWidth": "1" if is_own or (new.hidden and not width) else kept.get("customWidth"),
    }
    if new.width is None and not new.hidden:
        changes["customWidth"] = None
    kept |= {key: value for key, value in changes.items() if value is not None}
    for key in [key for key, value in changes.items() if value is None]:
        kept.pop(key, None)
    inside = "".join(f' {key}="{value}"' for key, value in kept.items())
    return f"<{prefix}col{inside}/>"
