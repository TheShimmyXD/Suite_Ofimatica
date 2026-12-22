"""Las relaciones: qué parte usa a cuál."""

from __future__ import annotations

from dataclasses import dataclass
from posixpath import basename, dirname, join, normpath
from xml.etree import ElementTree

from services.ooxml.package import Package, PackageError
from services.ooxml.xml_names import PKG_REL


@dataclass(frozen=True, slots=True)
class Relation:
    """target es el nombre de la parte; en un vínculo externo, la dirección tal cual."""

    kind: str
    target: str
    external: bool = False


def parse_part(package: Package, name: str) -> ElementTree.Element:
    """La parte como árbol, solo para leerla. PackageError si falta o está mal formada."""
    part = package.parts.get(name)
    if part is None:
        raise PackageError(f"falta la parte {name}")
    try:
        return ElementTree.fromstring(part.data)
    except ElementTree.ParseError as exc:
        raise PackageError(f"la parte {name} está mal formada") from exc


def relations_part(source: str) -> str:
    """Dónde están las relaciones de una parte: junto a ella, en _rels."""
    return join(dirname(source), "_rels", f"{basename(source)}.rels")


def read_relations(package: Package, source: str = "") -> dict[str, Relation]:
    """Relaciones de una parte por identificador; sin parte, las del libro entero."""
    name = relations_part(source)
    if name not in package.parts:
        return {}
    found = {}
    for item in parse_part(package, name).iter(f"{PKG_REL}Relationship"):
        target, external = item.get("Target", ""), item.get("TargetMode") == "External"
        if not external:
            # Un destino con / al comienzo parte de la raíz; los demás, de la carpeta de source.
            target = normpath(join("/", dirname(source), target)).lstrip("/")
        found[item.get("Id", "")] = Relation(item.get("Type", ""), target, external)
    return found
