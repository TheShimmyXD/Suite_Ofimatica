"""Un archivo CSV: sus bytes, sus filas y con qué está escrito, de ida y de vuelta."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from domain.delimited.guessing import guess_delimiter, guess_layout, split_announcement
from domain.delimited.records import Layout, Record, read_records, write_records
from services.delimited.encoding import Encoding, decode_text, encode_text


@dataclass(frozen=True, slots=True)
class DelimitedFile:
    """records conserva cómo estaba escrita cada fila, para guardar igual la que no cambie."""

    records: list[Record]
    layout: Layout
    encoding: Encoding


def read_delimited(
    raw: bytes, encoding: Encoding | None = None, delimiter: str | None = None
) -> DelimitedFile:
    """Lo que no se diga se busca en el archivo. EncodingError si no es de esa codificación."""
    decoded = decode_text(raw, encoding)
    announced, text = split_announcement(decoded.text)
    chosen = delimiter or announced or guess_delimiter(text)
    records = read_records(text, chosen)
    layout = guess_layout(text, records, chosen, announced is not None)
    return DelimitedFile(records, layout, decoded.encoding)


def write_delimited(
    rows: Iterable[Sequence[str]],
    layout: Layout,
    encoding: Encoding,
    originals: Sequence[Record] = (),
) -> bytes:
    """
    Los bytes del archivo. originals solo se pasa si el separador es el mismo con que se leyó.
    EncodingError si algún signo no cabe.
    """
    start = f"sep={layout.delimiter}{layout.line_end}" if layout.announces else ""
    return encode_text(start + write_records(rows, layout, originals), encoding)
