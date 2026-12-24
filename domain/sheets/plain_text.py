"""
El texto con que las celdas van y vienen de otros programas: columnas con tabulador y filas con
salto de línea. Medido en tests/fixtures/excel_copying.json, "texts".
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

_QUOTE = '"'
_ROW_END = "\r\n"


def joined_text(rows: Iterable[Sequence[str]]) -> str:
    """Como lo escribe Excel: comillas solo si el texto trae un salto o un tabulador."""
    return "".join("\t".join(map(_quoted, row)) + _ROW_END for row in rows)


def split_text(text: str) -> list[list[str]]:
    """
    Las filas de un texto copiado en otro programa. Unas comillas al comienzo de una celda llegan
    hasta las que las cierran, con saltos y tabuladores adentro; sin cerrar, hasta el final.
    """
    text = text.replace(_ROW_END, "\n").replace("\r", "\n")
    # El último salto cierra la última fila. En Linux Excel dejaría una fila vacía de más.
    text = text.removesuffix("\n")
    rows, start = [[]], 0
    while True:
        cell, end = _cell(text, start)
        rows[-1].append(cell)
        if end >= len(text):
            return rows
        if text[end] == "\n":
            rows.append([])
        start = end + 1


def _quoted(text: str) -> str:
    if "\n" not in text and "\t" not in text:
        return text
    return f"{_QUOTE}{text.replace(_QUOTE, _QUOTE * 2)}{_QUOTE}"


def _cell(text: str, start: int) -> tuple[str, int]:
    """La celda que empieza ahí y dónde termina: en un tabulador, un salto o el final."""
    found, end = "", start
    if text.startswith(_QUOTE, start):
        found, end = _inside(text, start + 1)
    stop = min((i for i in (text.find("\t", end), text.find("\n", end)) if i >= 0), default=None)
    stop = len(text) if stop is None else stop
    return found + text[end:stop], stop


def _inside(text: str, start: int) -> tuple[str, int]:
    """Lo que hay entre comillas, con las dobles como una, y qué sigue después."""
    parts = []
    while True:
        end = text.find(_QUOTE, start)
        if end < 0:
            return "".join([*parts, text[start:]]), len(text)
        parts.append(text[start:end])
        if not text.startswith(_QUOTE, end + 1):
            return "".join(parts), end + 1
        parts.append(_QUOTE)
        start = end + 2
