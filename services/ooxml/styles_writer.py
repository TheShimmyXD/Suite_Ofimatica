"""Agrega formatos de celda a xl/styles.xml; los que ya estaban no cambian ni se mueven."""

from __future__ import annotations

from services.ooxml.package import PackageError
from services.ooxml.xml_names import MAIN
from services.ooxml.xml_splice import (
    Splice,
    apply_splices,
    is_empty_tag,
    parse_utf8,
    set_attribute,
    tag_at,
)


def add_number_formats(data: bytes, added: list[tuple[int, int]]) -> bytes:
    """
    Agrega al final, por cada par, una copia del formato de celda con otro formato de número.

    La copia conserva letra, relleno, bordes y protección. El primero de un par puede ser una
    posición agregada antes que él.
    """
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
    for base, number in added:
        tag = tag_at(formats[base], 0)
        new = set_attribute(set_attribute(tag, "numFmtId", str(number)), "applyNumberFormat", "1")
        formats.append(new + formats[base][len(tag) :])
    start, end = group
    tag = tag_at(data, start)
    counted = set_attribute(tag, "count", str(len(formats)))
    return apply_splices(
        data,
        [Splice(start, start + len(tag), counted), Splice(end, end, b"".join(formats[old:]))],
    )
