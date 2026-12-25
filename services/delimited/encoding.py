"""Los bytes de un CSV y su texto. Ningún signo se cambia por otro sin avisar."""

from __future__ import annotations

import codecs
from dataclasses import dataclass
from enum import Enum


class EncodingError(Exception):
    """El texto no cabe en esa codificación, o los bytes no son de ella. El mensaje se muestra."""


class Encoding(Enum):
    """Las que ofrece la ventana. El valor es como la llama Python."""

    UTF8 = "utf-8"
    UTF8_MARKED = "utf-8-sig"
    WINDOWS = "cp1252"
    UTF16 = "utf-16"


@dataclass(frozen=True, slots=True)
class DecodedText:
    text: str
    encoding: Encoding


def decode_text(raw: bytes, encoding: Encoding | None = None) -> DecodedText:
    """
    El texto. Sin encoding se busca cuál es: Excel lee como Windows un UTF-8 sin marca y daña sus
    tildes; aquí, si los bytes son UTF-8 válido, se leen así.
    """
    chosen = encoding or _guess(raw)
    try:
        return DecodedText(raw.decode(chosen.value), chosen)
    except UnicodeDecodeError as exc:
        raise EncodingError("el archivo no está escrito en esa codificación") from exc


def encode_text(text: str, encoding: Encoding) -> bytes:
    """Los bytes. Excel cambia por ? lo que no cabe; aquí es un error que dice qué signo es."""
    try:
        return text.encode(encoding.value)
    except UnicodeEncodeError as exc:
        sign = text[exc.start]
        raise EncodingError(
            f"el signo {sign} (U+{ord(sign):04X}) no cabe en esta codificación; elige UTF-8"
        ) from exc


def _guess(raw: bytes) -> Encoding:
    if raw.startswith(codecs.BOM_UTF8):
        return Encoding.UTF8_MARKED
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return Encoding.UTF16
    if raw.isascii():
        # Sirve cualquiera: con la de Excel, una tilde que se escriba después se ve bien en él.
        return Encoding.WINDOWS
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return Encoding.WINDOWS
    return Encoding.UTF8
