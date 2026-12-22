"""Cambios sobre los bytes de una parte: lo que no se nombra queda idéntico."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import NamedTuple
from xml.parsers import expat

from services.ooxml.package import PackageError

# Una etiqueta de apertura entera. Un atributo puede traer > entre sus comillas.
_RX_TAG = re.compile(rb"""<(?P<name>[^\s/>]+)(?:[^"'>]|"[^"]*"|'[^']*')*>""")
_RX_ENCODING = re.compile(rb"""^(?:\xef\xbb\xbf)?<\?xml[^>]*encoding=["']([^"']+)["']""")


class Splice(NamedTuple):
    """Cambia los bytes de start a end por data. Con start igual a end, inserta."""

    start: int
    end: int
    data: bytes


def apply_splices(data: bytes, splices: list[Splice]) -> bytes:
    """Aplica los cambios. Los que insertan en el mismo sitio quedan en el orden dado."""
    pieces, position = [], 0
    for splice in sorted(splices, key=lambda item: (item.start, item.end)):
        if splice.start < position:
            raise ValueError("dos cambios pisan los mismos bytes")
        pieces += [data[position : splice.start], splice.data]
        position = splice.end
    pieces.append(data[position:])
    return b"".join(pieces)


def tag_at(data: bytes, index: int) -> bytes:
    """La etiqueta de apertura que empieza en esa posición."""
    match = _RX_TAG.match(data, index)
    if match is None:
        raise PackageError("una etiqueta no está donde se esperaba")
    return match.group()


def is_empty_tag(tag: bytes) -> bool:
    return tag.endswith(b"/>")


def prefix_of(tag: bytes) -> bytes:
    """Prefijo del nombre con sus dos puntos: b'x:' en <x:row>, vacío en <row>."""
    match = _RX_TAG.match(tag)
    prefix, colon, _ = match.group("name").rpartition(b":") if match else (b"", b"", b"")
    return prefix + colon


def _attribute(name: bytes) -> re.Pattern[bytes]:
    return re.compile(rb"\s+" + name + rb"""\s*=\s*("[^"]*"|'[^']*')""")


def drop_prefixed_attribute(tag: bytes, name: str) -> bytes:
    """La etiqueta sin ese atributo de una extensión, con el prefijo que lleve en el archivo."""
    return _attribute(rb"[^\s=:\"'/>]+:" + re.escape(name.encode())).sub(b"", tag, count=1)


def set_attribute(tag: bytes, name: str, value: str | None) -> bytes:
    """La etiqueta con el atributo cambiado o agregado al final; None lo quita."""
    attribute = _attribute(re.escape(name.encode()))
    new = b"" if value is None else f' {name}="{value}"'.encode()
    if attribute.search(tag):
        return attribute.sub(lambda _: new, tag, count=1)
    close = b"/>" if is_empty_tag(tag) else b">"
    return tag[: -len(close)].rstrip() + new + close


def parse_utf8(
    data: bytes,
    start: Callable[[int, str, dict[str, str]], None],
    end: Callable[[int, str], None] | None = None,
) -> None:
    """
    Recorre la parte y avisa de cada etiqueta con su posición en bytes.

    El nombre llega como '{espacio}nombre'. Solo UTF-8: lo que se inserte va en UTF-8.
    """
    encoding = _RX_ENCODING.match(data)
    if data.startswith((b"\xff\xfe", b"\xfe\xff")) or (
        encoding and encoding.group(1).lower() not in (b"utf-8", b"us-ascii")
    ):
        raise PackageError("una parte no está en UTF-8 y no se puede editar")
    parser = expat.ParserCreate(namespace_separator="}")
    parser.StartElementHandler = lambda name, attributes: start(
        parser.CurrentByteIndex, f"{{{name}", attributes
    )
    if end is not None:
        parser.EndElementHandler = lambda name: end(parser.CurrentByteIndex, f"{{{name}")
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise PackageError("una parte está mal formada") from exc


def remove_empty_elements(
    data: bytes, name: str, matches: Callable[[dict[str, str]], bool]
) -> bytes:
    """Quita los elementos sin contenido con ese nombre que cumplan la condición."""
    splices: list[Splice] = []

    def on_start(index: int, found: str, attributes: dict[str, str]) -> None:
        if found == name and matches(attributes):
            tag = tag_at(data, index)
            stop = index + len(tag)
            if not is_empty_tag(tag):
                stop = data.index(b">", data.index(b"</", stop)) + 1
            splices.append(Splice(index, stop, b""))

    parse_utf8(data, on_start)
    return apply_splices(data, splices)
