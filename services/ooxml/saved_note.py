"""Una nota fuera de su libro: hacerla, cambiar su texto o su caja, y llevarla a otra parte."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from domain.annotations.notes import NEW_SIZE, spread_text
from domain.sheets.drawings import Corner
from services.ooxml.package import PackageError
from services.ooxml.text_runs import escaped
from services.ooxml.xml_names import MAIN, unescape
from services.ooxml.xml_splice import drop_prefixed_attribute
from services.ooxml.xml_tree import Node, new_node, parse_tree

VML_NAMES = (
    'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"'
    ' xmlns:x="urn:schemas-microsoft-com:office:excel"'
)
BOX_KIND_ID = "_x0000_t202"
# La caja como la escribe Excel 2024 en una nota nueva (2026-12-23).
_BOX = (
    f'<xml {VML_NAMES}><v:shape id="" type="#{BOX_KIND_ID}" style=\'position:absolute;'
    f"width:{NEW_SIZE[0] * 0.75:g}pt;height:{NEW_SIZE[1] * 0.75:g}pt;visibility:hidden'"
    ' fillcolor="infoBackground [80]" strokecolor="none [81]" o:insetmode="auto">'
    '<v:fill color2="infoBackground [80]"/><v:shadow color="none [81]" obscured="t"/>'
    "<v:path o:connecttype=\"none\"/><v:textbox style='mso-direction-alt:auto'>"
    "<div style='text-align:left'></div></v:textbox>"
    '<x:ClientData ObjectType="Note"><x:MoveWithCells/><x:SizeWithCells/><x:Anchor>@ANCHOR@'
    "</x:Anchor><x:AutoFill>False</x:AutoFill><x:Row>0</x:Row><x:Column>0</x:Column>"
    "</x:ClientData></v:shape></xml>"
)
_LETTER = '<sz val="9"/><color indexed="81"/><rFont val="Tahoma"/><family val="2"/>'
_RX_RELATION = re.compile(rb"""\s(?:o:relid|r:\w+)\s*=""")
_RX_NAMES = re.compile(rb"""\sxmlns(?::([\w.-]+))?\s*=\s*["']([^"']*)["']""")


@dataclass(frozen=True, slots=True)
class SavedNote:
    """
    Una nota fuera de su libro, para ponerla o devolverla. place es su puesto entre las formas del
    dibujo. Los nombres son los prefijos de su parte: en otra pueden querer decir otra cosa.
    """

    author: str
    comment: Node
    comment_names: dict[bytes, bytes]
    shape: Node | None = None
    shape_names: dict[bytes, bytes] | None = None
    place: int | None = None

    @property
    def text(self) -> str:
        return "".join(unescape(node.text) for node, _ in _text_nodes(self.comment))

    @property
    def uses_parts(self) -> bool:
        """Si su caja nombra otra parte del archivo, como una imagen de fondo."""
        nodes = self.shape.walk() if self.shape else ()
        return any(_RX_RELATION.search(node.tag) for node in nodes)


def new_note(author: str, text: str, corners: tuple[Corner, Corner]) -> SavedNote:
    """Una nota como las que escribe Excel: el nombre de su autor en negrita y, debajo, el texto."""
    title = f"<r><rPr><b/>{_LETTER}</rPr><t>{escaped(author)}:</t></r>" if author else ""
    body = ("\n" if author else "") + text
    comments = parse_tree(
        f'<comments xmlns="{MAIN[1:-1]}"><comment ref="A1" authorId="0" shapeId="0"><text>{title}'
        f'<r><rPr>{_LETTER}</rPr><t xml:space="preserve">{escaped(body)}</t></r></text></comment>'
        "</comments>".encode()
    ).root
    boxes = parse_tree(_BOX.replace("@ANCHOR@", _anchor(corners)).encode()).root
    return SavedNote(
        author, comments.children[0], names_of(comments), boxes.children[0], names_of(boxes)
    )


def with_text(note: SavedNote, text: str) -> SavedNote:
    """La misma nota con otro texto. Cada letra sigue con el formato del tramo donde estaba."""
    comment = note.comment.copy()
    nodes = _text_nodes(comment)
    if not nodes:
        body = comment.find("text")
        if body is None:
            raise PackageError("una nota no tiene dónde poner su texto")
        node = new_node(f"{MAIN}t", f"{body.prefix}t")
        body.append(node)
        nodes = [(node, body)]
    pieces = spread_text([unescape(node.text) for node, _ in nodes], text)
    for (node, holder), piece in zip(nodes, pieces, strict=True):
        if piece:
            _write(node, piece)
        elif holder.local == "r":
            comment.find("text").remove(holder)
        else:
            _write(node, "")
    return replace(note, comment=comment)


def with_box(note: SavedNote, corners: tuple[Corner, Corner]) -> SavedNote:
    """La misma nota con su caja en otro sitio y sin puesto propio entre las formas."""
    if note.shape is None:
        return note
    shape = note.shape.copy()
    data = client_data(shape)
    anchor = data and data.find("Anchor")
    if anchor is None:
        # Las cajas de openpyxl no la traen: solo dicen su tamaño.
        anchor = new_node(f"{data.name.rpartition('}')[0]}}}Anchor", f"{data.prefix}Anchor")
        data.append(anchor)
    anchor.text = _anchor(corners)
    return replace(note, shape=shape, place=None)


def client_data(shape: Node) -> Node | None:
    """Lo que dice una forma del dibujo antiguo sobre la celda a la que pertenece."""
    return next((node for node in shape.walk() if node.local == "ClientData"), None)


def adopted(node: Node, own: dict[bytes, bytes], names: dict[bytes, bytes]) -> Node:
    """Una copia del elemento que se entiende igual bajo otra raíz."""
    node = node.copy()
    for prefix, name in own.items():
        if names.get(prefix) == name:
            continue
        if prefix == b"xr":
            # La marca de revisión no sirve en otra parte, que además tendría que declararla.
            node.tag = drop_prefixed_attribute(node.tag, "uid")
        elif prefix != b"mc":
            key = f"xmlns:{prefix.decode()}" if prefix else "xmlns"
            node.set(key, name.decode())
    return node


def names_of(root: Node) -> dict[bytes, bytes]:
    """Los prefijos que declara una etiqueta; el vacío es el de los nombres sin prefijo."""
    return {match[1] or b"": match[2] for match in _RX_NAMES.finditer(root.tag)}


def _anchor(corners: tuple[Corner, Corner]) -> str:
    """Las ocho medidas de una caja: columna, píxeles, fila y píxeles de cada esquina."""
    numbers = [
        number
        for corner in corners
        for number in (corner.column - 1, corner.right, corner.row - 1, corner.down)
    ]
    return ", ".join(str(round(number)) for number in numbers)


def _text_nodes(comment: Node) -> list[tuple[Node, Node]]:
    """Los <t> de una nota, cada uno con el elemento que lo tiene. No los de una guía fonética."""
    body = comment.find("text")
    found = []
    for child in body.children if body else ():
        if child.local == "t":
            found.append((child, body))
        elif child.local == "r" and (node := child.find("t")) is not None:
            found.append((node, child))
    return found


def _write(node: Node, text: str) -> None:
    if text == unescape(node.text):
        return
    node.set("xml:space", "preserve")
    # Vaciarlo le pone cierre propio a un <t/>.
    node.text = ""
    node.items = [escaped(text).encode()]
