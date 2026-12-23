"""Cambia el texto de las fórmulas de una hoja y deja lo demás de sus bytes como está."""

from __future__ import annotations

from collections.abc import Callable
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from services.ooxml.xml_names import MAIN
from services.ooxml.xml_splice import Splice, apply_splices, is_empty_tag, parse_utf8, tag_at


def rewrite_formulas(data: bytes, change: Callable[[str, bool], str]) -> bytes:
    """
    La parte de la hoja con cada fórmula pasada por change, que recibe su texto y si es matricial.

    Las etiquetas quedan iguales: una compartida o una matricial siguen siéndolo.
    """
    splices: list[Splice] = []

    def on_start(index: int, name: str, attributes: dict[str, str]) -> None:
        if name != f"{MAIN}f":
            return
        tag = tag_at(data, index)
        if is_empty_tag(tag):
            return
        start = index + len(tag)
        end = data.index(b"</", start)
        text = ElementTree.fromstring(b"<f>" + data[start:end] + b"</f>").text or ""
        if (new := change(text, attributes.get("t") == "array")) != text:
            splices.append(Splice(start, end, escape(new).encode()))

    parse_utf8(data, on_start)
    return apply_splices(data, splices)
