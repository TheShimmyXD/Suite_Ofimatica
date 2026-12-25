"""
Las filas de un CSV y sus campos. Medido en tests/fixtures/excel_delimited.json.

Cada fila conserva cómo estaba escrita: la que no cambió se guarda igual, letra por letra, aunque
sus comillas o sus saltos de línea no sean los que pondría Excel.
"""

from __future__ import annotations

import re
from collections import defaultdict, deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache

QUOTE = '"'
_LINE_ENDS = "\r\n"
# Lo que Excel encierra entre comillas al guardar, además del separador.
_QUOTED_MARKS = (QUOTE, "\n", "\r", "\t")


@dataclass(frozen=True, slots=True)
class Layout:
    """
    Cómo está escrito un CSV. announces es que su primera línea dice el separador (sep=;), y
    quotes_all, que todos los campos van entre comillas. closes_last es que la última fila termina
    en un salto de línea.
    """

    delimiter: str = ";"
    decimal: str = ","
    line_end: str = "\r\n"
    announces: bool = False
    quotes_all: bool = False
    closes_last: bool = True


@dataclass(frozen=True, slots=True)
class Record:
    """Una fila: sus campos, cómo estaba escrita sin su salto de línea, y ese salto."""

    fields: tuple[str, ...]
    raw: str
    end: str


def read_records(text: str, delimiter: str) -> list[Record]:
    """
    Las filas, como las separa Excel. Unas comillas solo abren al comienzo del campo; lo que sigue
    a las que cierran es texto normal, y sin cerrar llegan hasta el final del archivo.
    """
    pattern, records, start = _field_pattern(delimiter), [], 0
    while start < len(text):
        fields, place = [], start
        while True:
            match = pattern.match(text, place)
            inside, rest = match.groups()
            fields.append(rest if inside is None else inside.replace(QUOTE * 2, QUOTE) + rest)
            place = match.end()
            if text[place : place + 1] != delimiter:
                break
            place += 1
        end = _line_end(text, place)
        records.append(Record(tuple(fields), text[start:place], end))
        start = place + len(end)
    return records


def write_records(
    rows: Iterable[Sequence[str]], layout: Layout, originals: Sequence[Record] = ()
) -> str:
    """
    El texto del archivo, sin la línea del separador. Una fila con los mismos campos que una de
    originals se escribe como estaba allí; una nueva, como la escribiría Excel, con tantos campos
    como la fila más larga. Las filas y las columnas vacías del final del archivo siguen.
    """
    known: dict[tuple[str, ...], deque[Record]] = defaultdict(deque)
    olds = [_without_empty_end(record.fields) for record in originals]
    for old, record in zip(olds, originals, strict=True):
        known[old].append(record)
    kept = _without_empty_end([_without_empty_end(row) for row in rows])
    full = max((len(record.fields) for record in originals), default=0)
    width = _extent(max(map(len, kept), default=0), max(map(len, olds), default=0), full)
    height = _extent(len(kept), len(_without_empty_end(olds)), len(olds))
    pieces: list[str] = []
    for row in (*kept, *[()] * (height - len(kept))):
        same = known.get(row)
        record = same.popleft() if same else None
        text = _as_it_was(record, full, width, layout.delimiter) if record else None
        if record is None or text is None:
            text = _joined([*row, *[""] * (width - len(row))], layout)
        pieces += (text, record.end if record and record.end else layout.line_end)
    if pieces and not layout.closes_last:
        pieces.pop()
    return "".join(pieces)


def _extent(now: int, before: int, full: int) -> int:
    """Cuánto ocupa lo escrito con lo vacío que lo seguía en el archivo, que iba hasta full."""
    return now + full - before if now <= before else max(now, full)


def _as_it_was(record: Record, full: int, width: int, delimiter: str) -> str | None:
    """
    La fila como estaba. Si la hoja ganó columnas, la que iba hasta la última las gana también;
    None es que ahora le sobran, o que no se le pueden agregar, y hay que escribirla otra vez.
    """
    size = len(record.fields)
    if width == full or size < full and size <= width:
        return record.raw
    longer = record.raw + delimiter * (width - full)
    # No cuadra si le sobran columnas, o si unas comillas sin cerrar se tragan los separadores.
    return longer if len(read_records(longer, delimiter)[0].fields) == width else None


def _joined(row: Sequence[str], layout: Layout) -> str:
    marks = (layout.delimiter, *_QUOTED_MARKS)
    return layout.delimiter.join(
        f"{QUOTE}{field.replace(QUOTE, QUOTE * 2)}{QUOTE}"
        if layout.quotes_all or any(mark in field for mark in marks)
        else field
        for field in row
    )


def _without_empty_end[T](items: Sequence[T]) -> tuple[T, ...]:
    """En una hoja no se sabe cuántos campos vacíos cerraban la fila, ni cuántas filas."""
    size = len(items)
    while size and not items[size - 1]:
        size -= 1
    return tuple(items[:size])


def _line_end(text: str, place: int) -> str:
    return _LINE_ENDS if text.startswith(_LINE_ENDS, place) else text[place : place + 1]


@lru_cache(maxsize=8)
def _field_pattern(delimiter: str) -> re.Pattern[str]:
    """Lo que va entre comillas, si las hay, y lo que sigue hasta el separador o el salto."""
    return re.compile(rf'(?:"((?:[^"]+|"")*+)(?:"|\Z))?([^{re.escape(delimiter)}\r\n]*)')
