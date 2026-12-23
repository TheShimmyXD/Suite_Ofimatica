"""Lleva con lo pegado las reglas de formato, las validaciones y los enlaces de sus celdas."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field, replace
from uuid import uuid4

from domain.formulas.copying_rules import extends, landed, rebased, uncovered
from domain.formulas.cutting_rules import joined
from domain.formulas.moving_rules import RulePart
from domain.sheets.editing import EditError
from domain.sheets.pasting import Extra, Landing
from domain.sheets.references import Area
from services.ooxml.package import Package
from services.ooxml.relations import read_relations
from services.ooxml.sheet_tail import put_tail, read_tail, relation_of
from services.ooxml.structure.parts import relate_outside
from services.ooxml.structure.sheet_order import holder_of, insert_in_order, portable
from services.ooxml.structure.sheet_parts import areas_of, is_formula, is_left_empty, write_part
from services.ooxml.xml_names import DOC_REL, MAIN
from services.ooxml.xml_tree import Node, new_node

_X14 = "http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"
_XM = "http://schemas.microsoft.com/office/excel/2006/main"
# Qué extensión de la hoja guarda cada lista (MS-XLSX, 2.2.4).
_EXTENSIONS = {
    "conditionalFormattings": "{78C0D931-6437-407d-A8EE-F0AAD7539E65}",
    "dataValidations": "{CCE6A557-97BC-4b89-ADB6-D9C93CAAB3DF}",
}
_WORDS = {
    Extra.RULES: b"onditionalFormatting",
    Extra.VALIDATIONS: b"dataValidation",
    Extra.LINKS: b"hyperlink",
}
_RX_RELATION = re.compile(rb"""\s[\w.-]+:id\s*=\s*("[^"]*"|'[^']*')""")


@dataclass(frozen=True, slots=True)
class Carrying:
    """
    Qué va con lo pegado. landings es a dónde va cada trozo copiado; is_fill, que se rellena:
    entonces una regla siempre se alarga.
    """

    landings: Sequence[Landing]
    extras: Collection[Extra]
    is_fill: bool = False


def carry_parts(package: Package, source: str, target: str, carrying: Carrying) -> Package:
    """
    El libro con lo que llevaban las celdas copiadas de la hoja source, ya en la hoja target. El
    de entrada no cambia, y sale el mismo si no hay nada que llevar ni que quitar.
    """
    found = [package.parts[part].data for part in {source, target}]
    extras = [
        e for e, word in _WORDS.items() if e in carrying.extras and any(word in d for d in found)
    ]
    if not extras or not carrying.landings:
        return package
    made = Package(dict(package.parts))
    sheet = _Pasting(made, source, target, carrying)
    if Extra.RULES in extras:
        sheet.carry_rules()
    if Extra.VALIDATIONS in extras:
        sheet.carry_validations()
    if Extra.LINKS in extras:
        sheet.carry_links()
    part = made.parts[target]
    data = put_tail(part.data, sheet.tail)
    if data == part.data:
        return package
    made.parts[target] = replace(part, data=data)
    return made


@dataclass(slots=True)
class _Copies:
    """Lo que se agrega a la hoja: suelto y en su extensión x14."""

    plain: list[Node] = field(default_factory=list)
    extended: list[Node] = field(default_factory=list)


class _Pasting:
    def __init__(self, package: Package, source: str, target: str, carrying: Carrying) -> None:
        self._package, self._source, self._target = package, source, target
        self._landings, self._is_fill = carrying.landings, carrying.is_fill
        self._covered = joined([landing.target for landing in carrying.landings])
        self._is_same = source == target
        self.tail = read_tail(package.parts[target].data)
        self._root = self.tail.root
        self._from = self._root if self._is_same else read_tail(package.parts[source].data).root
        if self._from.prefix != self._root.prefix:
            raise EditError("Las dos hojas están escritas de otra manera: pega solo los valores.")

    # -- Reglas de formato -------------------------------------

    def carry_rules(self) -> None:
        clears = self._clears("conditionalFormatting")
        copies = _Copies()
        if not self._is_same:
            for holder, block in _items(self._from, "conditionalFormatting"):
                if new := landed(areas_of(block), self._landings):
                    self._add_copy(copies, holder, _placed(block, new))
        for holder, block in _items(self._root, "conditionalFormatting"):
            areas = areas_of(block)
            new = landed(areas, self._landings) if self._is_same else []
            kept = uncovered(areas, self._covered) if clears else areas
            if new and (self._is_fill or extends(areas, new)):
                kept, new = _together(areas, kept, new), []
            if new:
                self._add_copy(copies, holder, _placed(block, new))
            _keep(holder, block, kept)
        self._number(copies)
        for block in copies.plain:
            insert_in_order(self._root, block)
        for block in copies.extended:
            _extension_of(self._root, "conditionalFormattings").append(block)
        _drop_empty(self._root)

    def _add_copy(self, copies: _Copies, holder: Node, block: Node) -> None:
        if not self._is_same:
            portable(block)
            # Lo que usaba la otra hoja para nombrar la extensión puede faltar en esta.
            block.set("xmlns:x14", _X14)
            block.set("xmlns:xm", _XM)
        (copies.extended if holder.local == "conditionalFormattings" else copies.plain).append(
            block
        )

    def _number(self, copies: _Copies) -> None:
        """
        Las reglas nuevas van después de las que hay, en su orden. Una barra y su pareja de la
        extensión se nombran con el mismo identificador, que no puede repetirse.
        """
        own = [rule for rule in self._root.walk() if rule.local == "cfRule"]
        last = max((int(rule.get("priority", "0")) for rule in own), default=0)
        nodes = [n for block in (*copies.plain, *copies.extended) for n in block.walk()]
        rules = [n for n in nodes if n.local == "cfRule" and n.get("priority")]
        for rule in sorted(rules, key=lambda rule: int(rule.get("priority"))):
            last += 1
            rule.set("priority", str(last))
        keys: dict[str, str] = {}
        for node in nodes:
            if node.local == "id" and node.text:
                node.text = keys.setdefault(node.text, _new_key())
            elif node.local == "cfRule" and node.get("id"):
                node.set("id", keys.setdefault(node.get("id"), _new_key()))

    # -- Validaciones ------------------------------------------

    def carry_validations(self) -> None:
        clears = self._clears("dataValidation")
        arrived = []
        if not self._is_same:
            for holder, item in _items(self._from, "dataValidation"):
                if new := landed(areas_of(item), self._landings):
                    arrived.append((holder.prefix, portable(_placed(item, new))))
        for holder, item in _items(self._root, "dataValidation"):
            areas = areas_of(item)
            kept = uncovered(areas, self._covered) if clears else areas
            if self._is_same and (new := landed(areas, self._landings)):
                kept = _together(areas, kept, new)
            _keep(holder, item, kept)
        for prefix, item in arrived:
            self._add_validation(prefix, item)
        for holder in [n for n in self._root.walk() if n.local == "dataValidations"]:
            is_left_empty(holder)
        _drop_empty(self._root)

    def _add_validation(self, prefix: str, item: Node) -> None:
        """Una validación igual a otra que ya tiene la hoja no se repite: se alarga esa."""
        for holder, other in _items(self._root, "dataValidation"):
            areas = areas_of(other)
            both = joined([*areas, *areas_of(item)])
            if portable(_placed(other, both)).to_bytes() == _placed(item, both).to_bytes():
                _keep(holder, other, both)
                return
        if prefix == self._root.prefix:
            holder_of(self._root, "dataValidations").append(item)
            return
        item.set("xmlns:x14", _X14)
        item.set("xmlns:xm", _XM)
        _extension_of(self._root, "dataValidations").append(item)

    # -- Enlaces -----------------------------------------------

    def carry_links(self) -> None:
        """Medido: tapar una parte de un enlace lo quita entero."""
        copies = []
        links = self._from.find("hyperlinks")
        for item in links.children if links else ():
            for area in landed([Area.parse(item.get("ref"))], self._landings):
                new = item.copy()
                new.set("ref", str(area))
                copies.append(new if self._is_same else self._adopted_link(new))
        own = self._root.find("hyperlinks")
        for item in own.children if own else ():
            if any(box.overlaps(Area.parse(item.get("ref"))) for box in self._covered):
                own.remove(item)
        for new in copies:
            holder_of(self._root, "hyperlinks").append(new)
        _drop_empty(self._root)

    def _adopted_link(self, link: Node) -> Node:
        """El enlace con su dirección anotada en las relaciones de la hoja a la que llega."""
        key = relation_of(link)
        relation = read_relations(self._package, self._source).get(key)
        portable(link)
        link.tag = _RX_RELATION.sub(b"", link.tag)
        if relation is not None:
            link.set("xmlns:r", DOC_REL)
            link.set(
                "r:id", relate_outside(self._package, self._target, "hyperlink", relation.target)
            )
        return link

    def _clears(self, kind: str) -> bool:
        """Rareza de Excel: desde una hoja que no tiene ninguna, las del destino se quedan."""
        return self._is_same or any(node.local == kind for node in self._from.walk())


def _items(root: Node, kind: str) -> list[tuple[Node, Node]]:
    """Las reglas o validaciones de la hoja, también las de su extensión, con quien las tiene."""
    return [(node, child) for node in root.walk() for child in node.children if child.local == kind]


def _placed(node: Node, areas: list[Area]) -> Node:
    new = node.copy()
    _put_areas(new, areas)
    return new


def _put_areas(node: Node, areas: list[Area]) -> None:
    """Cambia dónde se aplica, y con eso la celda para la que están escritas sus fórmulas."""
    rules = [child for child in node.children if child.local == "cfRule"]
    if rules:
        formulas = [n for rule in rules for n in rule.children if is_formula(n)]
    else:
        formulas = [n for n in node.walk() if is_formula(n)]
    texts = rebased([formula.text for formula in formulas], areas_of(node), areas)
    write_part(node, formulas, RulePart(areas, texts))


def _keep(holder: Node, node: Node, areas: list[Area]) -> None:
    if not areas:
        holder.remove(node)
    elif areas != areas_of(node):
        _put_areas(node, areas)


def _together(areas: list[Area], kept: list[Area], new: list[Area]) -> list[Area]:
    """Lo que quedaba y lo pegado; si son las mismas celdas de antes, como estaban escritas."""
    outside = uncovered(new, areas)
    if not outside and not uncovered(areas, [*kept, *new]):
        return areas
    return joined([*uncovered(kept, new), *new])


def _extension_of(root: Node, kind: str) -> Node:
    """La lista x14 de la hoja; si no la tiene, una nueva."""
    extensions = root.find("extLst")
    if extensions is None:
        extensions = new_node(f"{MAIN}extLst", f"{root.prefix}extLst")
        root.append(extensions)
    for extension in extensions.children:
        if found := extension.find(kind):
            return found
    extension = new_node(f"{MAIN}ext", f"{root.prefix}ext", uri=_EXTENSIONS[kind])
    extension.set("xmlns:x14", _X14)
    content = new_node(f"{{{_X14}}}{kind}", f"x14:{kind}")
    if kind == "dataValidations":
        content.set("count", "0")
    extension.append(content)
    extensions.append(extension)
    return content


def _drop_empty(root: Node) -> None:
    """Excel no abre una lista sin nada."""
    for part in root.children:
        if part.local == "extLst":
            for extension in part.children:
                for content in extension.children:
                    if content.local in _EXTENSIONS and not content.children:
                        extension.remove(content)
                if not extension.children:
                    part.remove(extension)
        if part.local in ("extLst", "dataValidations", "hyperlinks") and not part.children:
            root.remove(part)


def _new_key() -> str:
    return f"{{{uuid4()}}}".upper()
