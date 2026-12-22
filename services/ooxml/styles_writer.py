"""Agrega formatos de celda a xl/styles.xml; los que ya estaban no cambian ni se mueven."""

from __future__ import annotations

from dataclasses import dataclass

from services.ooxml.package import PackageError
from services.ooxml.xml_names import MAIN
from services.ooxml.xml_splice import (
    Splice,
    apply_splices,
    is_empty_tag,
    parse_utf8,
    prefix_of,
    set_attribute,
    tag_at,
)


@dataclass(frozen=True, slots=True)
class AddedFormat:
    """
    Una copia del formato de celda base. number_format None conserva el suyo; wraps activa el
    ajuste de texto. base puede ser una posición agregada antes.
    """

    base: int
    number_format: int | None = None
    wraps: bool = False


def add_cell_formats(data: bytes, added: list[AddedFormat]) -> bytes:
    """Agrega las copias al final: conservan letra, relleno, bordes y protección."""
    if not added:
        return data
    starts: list[int] = []
    formats: list[bytes] = []
    group: list[int] = []

    def on_start(index: int, name: str, _: dict[str, str]) -> None:
        if name == f"{MAIN}cellXfs":
            group.append(index)
        elif name == f"{MAIN}xf" and len(group) == 1:
            starts.append(index)

    def on_end(index: int, name: str) -> None:
        if name == f"{MAIN}xf" and len(group) == 1:
            tag = tag_at(data, starts[-1])
            end = starts[-1] + len(tag) if is_empty_tag(tag) else data.index(b">", index) + 1
            formats.append(data[starts[-1] : end])
        elif name == f"{MAIN}cellXfs":
            group.append(index)

    parse_utf8(data, on_start, on_end)
    if not formats:
        raise PackageError("el libro no tiene formatos de celda")
    old = len(formats)
    for item in added:
        new = formats[item.base]
        if item.number_format is not None:
            new = _with_attributes(new, numFmtId=str(item.number_format), applyNumberFormat="1")
        formats.append(_wrapped(new) if item.wraps else new)
    start, end = group
    tag = tag_at(data, start)
    counted = set_attribute(tag, "count", str(len(formats)))
    return apply_splices(
        data,
        [Splice(start, start + len(tag), counted), Splice(end, end, b"".join(formats[old:]))],
    )


def _with_attributes(element: bytes, **attributes: str) -> bytes:
    old = new = tag_at(element, 0)
    for name, value in attributes.items():
        new = set_attribute(new, name, value)
    return new + element[len(old) :]


def _wrapped(element: bytes) -> bytes:
    """El formato con ajuste de texto. alignment va siempre de primero dentro de xf."""
    element = _with_attributes(element, applyAlignment="1")
    tag = tag_at(element, 0)
    prefix, rest = prefix_of(tag), element[len(tag) :]
    if is_empty_tag(tag):
        inside = b"<" + prefix + b'alignment wrapText="1"/>'
        return tag[:-2].rstrip() + b">" + inside + b"</" + prefix + b"xf>"
    start = rest.find(b"<" + prefix + b"alignment")
    if start < 0:
        return tag + b"<" + prefix + b'alignment wrapText="1"/>' + rest
    return tag + rest[:start] + _with_attributes(rest[start:], wrapText="1")
