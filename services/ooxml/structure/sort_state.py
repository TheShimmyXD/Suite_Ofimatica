"""Anota en el archivo por qué columnas quedó ordenada una lista, para que Excel lo recuerde."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from domain.sheets.references import Area
from services.ooxml.package import Package
from services.ooxml.sheet_tail import put_tail, read_tail
from services.ooxml.structure.parts import put_tree, related, tree_of
from services.ooxml.structure.sheet_order import insert_in_order
from services.ooxml.xml_names import MAIN
from services.ooxml.xml_tree import Node, new_node


@dataclass(frozen=True, slots=True)
class SavedSort:
    """
    Lo que se ordenó. rows son las filas, sin el encabezado; conditions, las celdas de cada
    columna por la que se ordenó, la primera manda, y si va de mayor a menor.
    """

    rows: Area
    conditions: Sequence[tuple[Area, bool]]
    exact: bool = False


def filter_area(package: Package, sheet_part: str) -> Area | None:
    """El rango con las flechas de filtro de la hoja, sin contar los de sus tablas."""
    if b"autoFilter" not in package.parts[sheet_part].data:
        return None
    found = read_tail(package.parts[sheet_part].data).root.find("autoFilter")
    return Area.parse(found.get("ref")) if found is not None and found.get("ref") else None


def with_sort(
    package: Package, sheet_part: str, saved: SavedSort, *, in_filter: bool = False
) -> Package:
    """
    El libro con ese orden anotado en la hoja, en lugar del que tuviera. in_filter es dentro de su
    filtro, donde lo busca Excel si se ordenó lo filtrado. El libro de entrada no cambia.
    """
    part = package.parts[sheet_part]
    tail = read_tail(part.data)
    holder = tail.root.find("autoFilter") if in_filter else tail.root
    old = holder.find("sortState")
    if old is not None:
        holder.remove(old)
    node = _written(saved, tail.root.prefix)
    if not in_filter:
        insert_in_order(tail.root, node)
    elif (after := holder.find("extLst")) is not None:
        holder.replace(after, [node, after])
    else:
        holder.append(node)
    return Package({**package.parts, sheet_part: replace(part, data=put_tail(part.data, tail))})


def with_table_sort(package: Package, sheet_part: str, area: Area, saved: SavedSort) -> Package:
    """El libro con ese orden anotado en la tabla de esa área, donde lo guarda Excel."""
    made = Package(dict(package.parts))
    for name in related(package, sheet_part, "table"):
        tree = tree_of(package, name)
        if Area.parse(tree.root.get("ref")) != area:
            continue
        old, node = tree.root.find("sortState"), _written(saved, tree.root.prefix)
        if old is not None:
            tree.root.remove(old)
        columns = tree.root.find("tableColumns")
        tree.root.replace(columns, [node, columns])
        put_tree(made, name, tree)
    return made


def _written(saved: SavedSort, prefix: str) -> Node:
    node = new_node(f"{MAIN}sortState", f"{prefix}sortState")
    if saved.exact:
        node.set("caseSensitive", "1")
    node.set("ref", str(saved.rows))
    for area, descends in saved.conditions:
        condition = new_node(f"{MAIN}sortCondition", f"{prefix}sortCondition")
        if descends:
            condition.set("descending", "1")
        condition.set("ref", str(area))
        node.append(condition)
    return node
