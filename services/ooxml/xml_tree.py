"""Una parte como árbol que se puede cambiar: lo que no se toca vuelve a salir byte a byte."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from xml.etree import ElementTree
from xml.sax.saxutils import escape

from services.ooxml.xml_splice import is_empty_tag, parse_utf8, set_attribute, tag_at


@dataclass(slots=True)
class Node:
    """
    Un elemento. tag es su etiqueta de apertura como venía; items, lo que lleva dentro: elementos
    y, entre ellos, bytes que no se interpretan. close está vacío en <a/>.
    """

    name: str
    tag: bytes
    attributes: dict[str, str]
    items: list[Node | bytes] = field(default_factory=list)
    close: bytes = b""

    @property
    def local(self) -> str:
        """El nombre sin su espacio de nombres."""
        # Sin espacio de nombres, parse_utf8 lo da con la llave y nada más.
        return self.name.rpartition("}")[2].lstrip("{")

    @property
    def prefix(self) -> str:
        """El prefijo de su etiqueta, con los dos puntos; vacío si no lleva."""
        head, colon, _ = self._written_name().rpartition(b":")
        return (head + colon).decode()

    @property
    def children(self) -> list[Node]:
        return [item for item in self.items if isinstance(item, Node)]

    @property
    def text(self) -> str:
        """El texto que lleva directamente, ya sin escapes."""
        raw = b"".join(item for item in self.items if isinstance(item, bytes))
        if b"&" in raw or b"<" in raw or b"\r" in raw:
            return ElementTree.fromstring(b"<a>" + raw + b"</a>").text or ""
        return raw.decode()

    @text.setter
    def text(self, value: str) -> None:
        self.items = [escape(value).encode()]
        self._open()

    def get(self, name: str, default: str = "") -> str:
        return self.attributes.get(name, default)

    def set(self, name: str, value: str | None) -> None:
        """Cambia un atributo sin prefijo; None lo quita. Si ya vale eso, no toca la etiqueta."""
        if self.attributes.get(name) == value:
            return
        written = None if value is None else escape(value, {'"': "&quot;"})
        self.tag = set_attribute(self.tag, name, written)
        if value is None:
            del self.attributes[name]
        else:
            self.attributes[name] = value

    def walk(self) -> Iterator[Node]:
        """Él y todo lo que tiene dentro, en orden."""
        yield self
        for child in self.children:
            yield from child.walk()

    def find(self, local: str) -> Node | None:
        """Su primer hijo con ese nombre."""
        return next((child for child in self.children if child.local == local), None)

    def remove(self, child: Node) -> None:
        self.items = [item for item in self.items if item is not child]

    def replace(self, child: Node, news: list[Node]) -> None:
        """Pone otros elementos en el sitio de un hijo."""
        place = next(i for i, item in enumerate(self.items) if item is child)
        self.items[place : place + 1] = news

    def append(self, child: Node) -> None:
        self.items.append(child)
        self._open()

    def copy(self) -> Node:
        items = [item if isinstance(item, bytes) else item.copy() for item in self.items]
        return Node(self.name, self.tag, dict(self.attributes), items, self.close)

    def pieces(self) -> Iterator[bytes]:
        yield self.tag
        for item in self.items:
            if isinstance(item, bytes):
                yield item
            else:
                yield from item.pieces()
        yield self.close

    def to_bytes(self) -> bytes:
        return b"".join(self.pieces())

    def _open(self) -> None:
        """Le pone cierre propio a uno vacío, para que quepa algo dentro."""
        if not self.close:
            self.close = b"</" + self._written_name() + b">"
            self.tag = self.tag[:-2].rstrip() + b">"

    def _written_name(self) -> bytes:
        return self.tag[1:].rstrip(b"/>").split(None, 1)[0]


@dataclass(slots=True)
class Tree:
    """La parte entera. before y after son lo que va fuera de la raíz."""

    before: bytes
    root: Node
    after: bytes

    def to_bytes(self) -> bytes:
        return b"".join([self.before, *self.root.pieces(), self.after])


def new_node(name: str, tag: str, /, **attributes: str) -> Node:
    """Un elemento vacío. tag es su nombre como se escribe, con prefijo."""
    node = Node(name, f"<{tag}/>".encode(), {})
    for key, value in attributes.items():
        node.set(key, value)
    return node


def parse_tree(data: bytes) -> Tree:
    """PackageError si la parte está mal formada o no está en UTF-8."""
    roots: list[Node] = []
    path: list[Node] = []
    position = before = 0

    def on_start(index: int, name: str, attributes: dict[str, str]) -> None:
        nonlocal position, before
        tag = tag_at(data, index)
        node = Node(name, tag, attributes)
        if path:
            if index > position:
                path[-1].items.append(data[position:index])
            path[-1].items.append(node)
        else:
            roots.append(node)
            before = index
        path.append(node)
        position = index + len(tag)

    def on_end(index: int, _name: str) -> None:
        nonlocal position
        node = path.pop()
        if is_empty_tag(node.tag):
            return
        if index > position:
            node.items.append(data[position:index])
        position = data.index(b">", index) + 1
        node.close = data[index:position]

    parse_utf8(data, on_start, on_end)
    return Tree(data[:before], roots[0], data[position:])
