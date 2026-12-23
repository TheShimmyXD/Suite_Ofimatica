"""Las partes del paquete que usa una hoja: leerlas, cambiarlas, quitarlas y saber cuáles hay."""

from __future__ import annotations

from dataclasses import replace
from posixpath import basename

from domain.sheets.editing import EditError
from domain.sheets.workbook import SheetInfo
from services.ooxml.package import CONTENT_TYPES, Package, PackageError
from services.ooxml.relations import read_relations, relations_part
from services.ooxml.structure.tables import TablePart
from services.ooxml.xml_tree import Tree, parse_tree

# Lo que una hoja usa y se sabe correr, o no nombra celdas.
_KNOWN = frozenset(
    ("drawing", "vmlDrawing", "comments", "hyperlink", "table", "control", "ctrlProp", "image")
    + ("printerSettings", "customProperty")
)
_UNKNOWN = {
    "pivotTable": "una tabla dinámica",
    "queryTable": "datos traídos de una consulta",
    "oleObject": "objetos incrustados",
    "package": "objetos incrustados",
    "slicer": "segmentaciones de datos",
    "timeline": "una escala de tiempo",
    "threadedComment": "comentarios con respuestas",
}


def check_parts(package: Package, sheet: SheetInfo) -> None:
    """EditError si la hoja usa algo que quedaría apuntando a otras celdas."""
    if not sheet.has_cells:
        raise EditError("Es una hoja de gráfico: no tiene filas ni columnas.")
    for relation in read_relations(package, sheet.part).values():
        kind = basename(relation.kind)
        if kind not in _KNOWN:
            what = _UNKNOWN.get(kind, f"algo que la suite no conoce ({kind})")
            raise EditError(f"La hoja tiene {what}, que todavía no se puede correr.")
    for name, part in package.parts.items():
        if "pivotCacheDefinition" in name and name.endswith(".xml"):
            source = next(
                (n for n in parse_tree(part.data).root.walk() if n.local == "worksheetSource"), None
            )
            if source is not None and source.get("sheet").casefold() == sheet.name.casefold():
                raise EditError(
                    "Una tabla dinámica toma sus datos de esta hoja, y todavía no se puede correr."
                )


def tree_of(package: Package, name: str) -> Tree:
    if name not in package.parts:
        raise PackageError(f"falta la parte {name}")
    return parse_tree(package.parts[name].data)


def put_tree(package: Package, name: str, tree: Tree) -> None:
    package.parts[name] = replace(package.parts[name], data=tree.to_bytes())


def related(package: Package, source: str, kind: str) -> list[str]:
    """Las partes de ese tipo que usa otra, sin repetir."""
    found = [
        relation.target
        for relation in read_relations(package, source).values()
        if basename(relation.kind) == kind and not relation.external
    ]
    return [name for name in dict.fromkeys(found) if name in package.parts]


def table_parts(package: Package, sheet_part: str) -> list[TablePart]:
    return [
        TablePart(name, tree_of(package, name)) for name in related(package, sheet_part, "table")
    ]


def drop_unnamed(package: Package, source: str, tree: Tree) -> None:
    """Quita lo que una parte ya no usa: el gráfico o la imagen de una forma que se borró."""
    used = {value for node in tree.root.walk() for value in node.attributes.values()}
    for key, relation in read_relations(package, source).items():
        if key not in used and not relation.external:
            remove_part(package, source, relation.target)


def remove_part(package: Package, source: str, target: str) -> None:
    """Quita una parte, lo que solo ella usaba y lo que la nombra desde source."""
    relations = relations_part(source)
    tree = tree_of(package, relations)
    for key, relation in read_relations(package, source).items():
        if relation.target == target and not relation.external:
            node = next(node for node in tree.root.children if node.get("Id") == key)
            tree.root.remove(node)
    if tree.root.children:
        put_tree(package, relations, tree)
    else:
        del package.parts[relations]
    _drop_unused(package, target)


def _drop_unused(package: Package, name: str) -> None:
    if name not in package.parts or name in _used(package):
        return
    own = [r.target for r in read_relations(package, name).values() if not r.external]
    del package.parts[name]
    package.parts.pop(relations_part(name), None)
    types = tree_of(package, CONTENT_TYPES)
    for node in types.root.children:
        if node.get("PartName").lstrip("/").casefold() == name.casefold():
            types.root.remove(node)
    put_tree(package, CONTENT_TYPES, types)
    for target in own:
        _drop_unused(package, target)


def _used(package: Package) -> set[str]:
    """Todo lo que nombra alguna relación del paquete."""
    found = set()
    for name in package.parts:
        folder, slash, file = name.rpartition("_rels/")
        if slash and file.endswith(".rels"):
            relations = read_relations(package, folder + file.removesuffix(".rels"))
            found |= {item.target for item in relations.values() if not item.external}
    return found
