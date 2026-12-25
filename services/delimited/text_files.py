"""Un CSV en el disco: con qué está escrito, y qué bytes le tocan a las filas de una hoja."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from domain.delimited.records import Layout, Record
from services.delimited.delimited_files import read_delimited, write_delimited
from services.delimited.encoding import Encoding, EncodingError
from services.files.workbook_files import WorkbookFileError, read_file

SUFFIX = ".csv"
_SUFFIXES = {SUFFIX, ".tsv", ".tab", ".txt"}
# Un libro moderno es un zip. Con extensión de texto sigue siendo un libro.
_ZIP_START = b"PK\x03\x04"


@dataclass(frozen=True, slots=True)
class TextFormat:
    """Lo que elige el autor. Sin elegir, el "CSV UTF-8" de su Excel."""

    delimiter: str = ";"
    decimal: str = ","
    encoding: Encoding = Encoding.UTF8_MARKED


@dataclass(frozen=True, slots=True)
class TextFile:
    """
    Un CSV como quedó al abrirlo o al guardarlo. raw es None si en el disco ya no hay eso, o no
    se sabe: entonces no se puede guardar encima.
    """

    raw: bytes | None
    records: list[Record]
    layout: Layout
    encoding: Encoding

    @property
    def format(self) -> TextFormat:
        return TextFormat(self.layout.delimiter, self.layout.decimal, self.encoding)

    def digest(self) -> str:
        """Huella del contenido, para saber si el archivo cambió."""
        return hashlib.sha256(self.raw or b"").hexdigest()


def has_text_name(path: Path) -> bool:
    return path.suffix.lower() in _SUFFIXES


def read_text_file(path: Path, wanted: TextFormat | None = None) -> TextFile | None:
    """Sin wanted se busca con qué está escrito. None si por dentro es un libro de Excel."""
    raw = read_file(path)
    if raw.startswith(_ZIP_START):
        return None
    try:
        found = read_delimited(raw, wanted and wanted.encoding, wanted and wanted.delimiter)
    except EncodingError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc
    layout = replace(found.layout, decimal=wanted.decimal) if wanted else found.layout
    return TextFile(raw, found.records, layout, found.encoding)


def lost_text_file(wanted: TextFormat) -> TextFile:
    """El de una copia de recuperación cuyo archivo cambió o ya no está."""
    return TextFile(None, [], Layout(wanted.delimiter, wanted.decimal), wanted.encoding)


def with_rows(
    old: TextFile | None, wanted: TextFormat, rows: Iterable[Sequence[str]], name: str
) -> TextFile:
    """El archivo que queda al guardar esas filas. De old sigue todo lo que no se pidió cambiar."""
    layout = replace(
        old.layout if old else Layout(), delimiter=wanted.delimiter, decimal=wanted.decimal
    )
    originals = old.records if old and old.layout.delimiter == wanted.delimiter else ()
    try:
        raw = write_delimited(rows, layout, wanted.encoding, originals)
    except EncodingError as exc:
        raise WorkbookFileError(f"No se pudo guardar {name}: {exc}.") from exc
    records = read_delimited(raw, wanted.encoding, wanted.delimiter).records
    return TextFile(raw, records, layout, wanted.encoding)
