"""Un elemento en bytes, para copiarlo con algo cambiado y lo demás como venía."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from services.ooxml.xml_splice import (
    is_empty_tag,
    parse_utf8,
    prefix_of,
    set_attribute,
    tag_at,
)


@dataclass(frozen=True, slots=True)
class Element:
    """tag es la etiqueta de apertura, sin cerrar; children, sus hijos por nombre sin prefijo."""

    tag: bytes
    children: tuple[tuple[str, bytes], ...] = ()

    @property
    def prefix(self) -> str:
        return prefix_of(self.tag).decode()

    def to_bytes(self) -> bytes:
        if not self.children:
            return self.tag[:-1].rstrip() + b"/>"
        name = self.tag[1:-1].split(None, 1)[0]
        return self.tag + b"".join(xml for _, xml in self.children) + b"</" + name + b">"

    def with_attributes(self, attributes: dict[str, str | None]) -> Element:
        """Con esos atributos; None los quita."""
        tag = self.tag
        for name, value in attributes.items():
            tag = set_attribute(tag, name, value)
        return replace(self, tag=tag)

    def child(self, name: str) -> bytes | None:
        return next((xml for found, xml in self.children if found == name), None)

    def with_child(self, name: str, xml: bytes | None, order: Sequence[str]) -> Element:
        """Con ese hijo cambiado, o puesto donde le toca según order; None lo quita."""
        others = [item for item in self.children if item[0] != name]
        if xml is None:
            return replace(self, children=tuple(others))
        after = set(order[order.index(name) + 1 :])
        place = next((i for i, item in enumerate(others) if item[0] in after), len(others))
        return replace(self, children=(*others[:place], (name, xml), *others[place:]))


@dataclass(slots=True)
class Group:
    """Un hijo de la raíz con sus elementos. end es dónde empieza su cierre."""

    start: int
    tag: bytes
    end: int = 0
    items: list[Element] = field(default_factory=list)


def read_groups(data: bytes) -> tuple[bytes, dict[str, Group]]:
    """La etiqueta de la raíz y sus hijos por nombre sin prefijo, cada uno con sus elementos."""
    root = b""
    groups: dict[str, Group] = {}
    path: list[str] = []
    child_start = 0

    def on_start(index: int, name: str, _: dict[str, str]) -> None:
        nonlocal root, child_start
        path.append(name.rpartition("}")[2])
        if len(path) == 1:
            root = tag_at(data, index)
        elif len(path) == 2:
            groups[path[1]] = Group(index, tag_at(data, index))
        elif len(path) == 3:
            tag = tag_at(data, index)
            opened = tag[:-2].rstrip() + b">" if is_empty_tag(tag) else tag
            groups[path[1]].items.append(Element(opened))
        elif len(path) == 4:
            child_start = index

    def on_end(index: int, _: str) -> None:
        if len(path) == 4:
            items = groups[path[1]].items
            xml = data[child_start : _end_of(data, child_start, index)]
            items[-1] = replace(items[-1], children=(*items[-1].children, (path[3], xml)))
        elif len(path) == 2:
            groups[path[1]].end = index
        path.pop()

    parse_utf8(data, on_start, on_end)
    return root, groups


def _end_of(data: bytes, start: int, closing: int) -> int:
    """Dónde termina un elemento. En uno vacío, expat avisa del cierre en la misma posición."""
    tag = tag_at(data, start)
    return start + len(tag) if is_empty_tag(tag) else data.index(b">", closing) + 1
