"""El filtro de una hoja, o el de una de sus tablas, como está en el archivo (ECMA-376, 18.3.2)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from domain.formulas.moving import quoted
from domain.sheets.filtering import (
    AverageSide,
    ChosenValues,
    ColumnFilter,
    Comparison,
    Condition,
    Conditions,
    MonthsOfYear,
    OtherFilter,
    TopItems,
)
from domain.sheets.references import Area
from services.ooxml.package import Package
from services.ooxml.sheet_tail import put_tail, read_tail
from services.ooxml.structure.parts import put_tree, related, tree_of
from services.ooxml.structure.sheet_order import insert_in_order
from services.ooxml.workbook_reader import FILTER_NAME, read_workbook_info, workbook_part
from services.ooxml.xml_names import MAIN, is_true
from services.ooxml.xml_tree import Node, Tree, new_node

_DATE_PARTS = ("year", "month", "day", "hour", "minute", "second")
_QUARTER = 3
_RX_PERIOD = re.compile(r"M([1-9]|1[0-2])|Q([1-4])")
# Lo que va antes de los nombres del libro (ECMA-376, parte 1, 18.2.27).
_BEFORE_NAMES = frozenset(
    ("fileVersion", "fileSharing", "workbookPr", "workbookProtection", "bookViews", "sheets")
    + ("functionGroups", "externalReferences", "AlternateContent", "revisionPtr")
)


@dataclass(frozen=True, slots=True)
class SavedFilter:
    """El área de las flechas, con su encabezado, y lo que filtra cada columna de la hoja."""

    area: Area
    filters: Mapping[int, ColumnFilter] = field(default_factory=dict)


def read_filter(package: Package, sheet_part: str, table: Area | None = None) -> SavedFilter | None:
    """El filtro de la hoja o, con table, el de la tabla de esa área. None si no tiene flechas."""
    if table is None and b"autoFilter" not in package.parts[sheet_part].data:
        return None
    _, _, node = _find(package, sheet_part, table)
    if node is None or not node.get("ref"):
        return None
    area = Area.parse(node.get("ref"))
    found = {
        area.left + int(column.get("colId")): rule
        for column in node.children
        if column.local == "filterColumn" and (rule := _read_rule(column)) is not None
    }
    return SavedFilter(area, found)


def with_filter(
    package: Package,
    sheet_part: str,
    saved: SavedFilter,
    limits: Mapping[int, float],
    table: Area | None = None,
) -> Package:
    """
    El libro con ese filtro. Una columna que filtra lo mismo queda como estaba, salvo su límite.
    limits es lo que Excel anota junto a los primeros y al promedio. El de entrada no cambia.
    """
    old = read_filter(package, sheet_part, table)
    name, tree, node = _find(package, sheet_part, table)
    if node is None:
        node = new_node(f"{MAIN}autoFilter", f"{tree.root.prefix}autoFilter")
        if table is None:
            insert_in_order(tree.root, node)
        else:
            _put_first(tree.root, node)
    node.set("ref", str(saved.area))
    known = old.filters if old is not None and old.area.left == saved.area.left else {}
    columns = {int(n.get("colId")): n for n in node.children if n.local == "filterColumn"}
    for column in sorted(known.keys() | saved.filters.keys()):
        place, rule = column - saved.area.left, saved.filters.get(column)
        if rule != known.get(column):
            _put_rule(node, columns, place, rule)
        if rule is not None and column in limits:
            attribute = "filterVal" if isinstance(rule, TopItems) else "val"
            columns[place].children[0].set(attribute, _number(limits[column]))
    made = _put(package, sheet_part, name, tree, table)
    return made if table is not None else _named(made, sheet_part, saved.area, is_new=old is None)


def without_filter(package: Package, sheet_part: str, table: Area | None = None) -> Package:
    """El libro sin esas flechas. Como Excel, deja el nombre oculto que tenía la hoja."""
    name, tree, node = _find(package, sheet_part, table)
    if node is None:
        return package
    tree.root.remove(node)
    return _put(package, sheet_part, name, tree, table)


def _find(package: Package, sheet_part: str, table: Area | None) -> tuple[str, Tree, Node | None]:
    """La parte donde va el filtro, abierta, y su elemento si ya está."""
    if table is None:
        tree = read_tail(package.parts[sheet_part].data)
        return sheet_part, tree, tree.root.find("autoFilter")
    for name in related(package, sheet_part, "table"):
        tree = tree_of(package, name)
        if Area.parse(tree.root.get("ref")) == table:
            return name, tree, tree.root.find("autoFilter")
    raise LookupError(f"no hay una tabla en {table}")


def _put(package: Package, sheet_part: str, name: str, tree: Tree, table: Area | None) -> Package:
    made = Package(dict(package.parts))
    if table is None:
        part = package.parts[sheet_part]
        made.parts[sheet_part] = replace(part, data=put_tail(part.data, tree))
    else:
        put_tree(made, name, tree)
    return made


def _put_first(root: Node, node: Node) -> None:
    first = root.children[0]
    root.replace(first, [node, first])


def _named(package: Package, sheet_part: str, area: Area, *, is_new: bool) -> Package:
    """
    Con el nombre oculto que Excel le da al rango de un filtro. Al alargarse el filtro, Excel no
    lo toca.
    """
    sheets = read_workbook_info(package).sheets
    index = next(i for i, sheet in enumerate(sheets) if sheet.part == sheet_part)
    part = workbook_part(package)
    tree = tree_of(package, part)
    holder = tree.root.find("definedNames")
    if holder is None:
        holder = new_node(f"{MAIN}definedNames", f"{tree.root.prefix}definedNames")
        after = next(n for n in reversed(tree.root.children) if n.local in _BEFORE_NAMES)
        tree.root.replace(after, [after, holder])
    own = [
        name
        for name in holder.children
        if name.get("name") == FILTER_NAME and name.get("localSheetId") == str(index)
    ]
    if own and not is_new:
        return package
    if own:
        node = own[0]
    else:
        node = new_node(
            f"{MAIN}definedName",
            f"{tree.root.prefix}definedName",
            name=FILTER_NAME,
            localSheetId=str(index),
            hidden="1",
        )
        if holder.children:
            _put_first(holder, node)
        else:
            holder.append(node)
    corners = re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", _both_corners(area))
    node.text = quoted(sheets[index].name) + corners
    put_tree(package, part, tree)
    return package


def _both_corners(area: Area) -> str:
    text = str(area)
    return text if ":" in text else f"{text}:{text}"


# -- Una columna -----------------------------------------------


def _read_rule(column: Node) -> ColumnFilter | None:
    """Lo que filtra una columna; None si solo dice cómo es su flecha."""
    node = next((child for child in column.children if child.local != "extLst"), None)
    if node is None:
        return None if not column.children else OtherFilter("extLst")
    match node.local:
        case "filters":
            return _read_values(node)
        case "customFilters":
            tests = tuple(
                Condition(Comparison(one.get("operator", "equal")), one.get("val"))
                for one in node.children
            )
            return Conditions(tests, is_true(node.get("and")))
        case "top10":
            is_top = is_true(node.get("top", "1"))
            return TopItems(float(node.get("val")), is_top, is_true(node.get("percent")))
        case "dynamicFilter":
            return _read_dynamic(node.get("type"))
    return OtherFilter(node.local)


def _read_values(node: Node) -> ChosenValues:
    dates = [
        tuple(int(one.get(name)) for name in _DATE_PARTS[: _depth(one)])
        for one in node.children
        if one.local == "dateGroupItem"
    ]
    texts = [one.get("val") for one in node.children if one.local == "filter"]
    return ChosenValues(tuple(texts), is_true(node.get("blank")), tuple(dates))


def _depth(node: Node) -> int:
    return _DATE_PARTS.index(node.get("dateTimeGrouping")) + 1


def _read_dynamic(kind: str) -> ColumnFilter:
    if kind in ("aboveAverage", "belowAverage"):
        return AverageSide(kind == "aboveAverage")
    if (period := _RX_PERIOD.fullmatch(kind)) is None:
        return OtherFilter(kind)
    if period[1]:
        return MonthsOfYear(int(period[1]), int(period[1]))
    last = int(period[2]) * _QUARTER
    return MonthsOfYear(last - _QUARTER + 1, last)


def _put_rule(
    holder: Node, columns: dict[int, Node], place: int, rule: ColumnFilter | None
) -> None:
    """Cambia lo que filtra una columna. Lo que diga de su flecha se queda."""
    node = columns.get(place)
    if rule is None:
        for child in node.children:
            node.remove(child)
        if node.attributes.keys() <= {"colId"}:
            holder.remove(columns.pop(place))
        return
    if node is None:
        node = new_node(f"{MAIN}filterColumn", f"{holder.prefix}filterColumn", colId=str(place))
        later = [n for key, n in columns.items() if key > place]
        later += [n for n in holder.children if n.local != "filterColumn"]
        after = next((n for n in holder.children if n in later), None)
        if after is None:
            holder.append(node)
        else:
            holder.replace(after, [node, after])
        columns[place] = node
    for child in node.children:
        node.remove(child)
    node.append(_written(rule, holder.prefix))


def _written(rule: ColumnFilter, prefix: str) -> Node:
    def make(name: str, **attributes: str) -> Node:
        return new_node(f"{MAIN}{name}", f"{prefix}{name}", **attributes)

    match rule:
        case ChosenValues(texts, has_blanks, dates):
            node = make("filters", **({"blank": "1"} if has_blanks else {}))
            for text in texts:
                node.append(make("filter", val=text))
            for parts in dates:
                said = {name: str(part) for name, part in zip(_DATE_PARTS, parts, strict=False)}
                level = _DATE_PARTS[len(parts) - 1]
                node.append(make("dateGroupItem", **said, dateTimeGrouping=level))
        case Conditions(tests, needs_all):
            node = make("customFilters", **({"and": "1"} if needs_all else {}))
            for test in tests:
                is_equal = test.comparison is Comparison.EQUAL
                said = {} if is_equal else {"operator": test.comparison.value}
                node.append(make("customFilter", **said, val=test.text))
        case TopItems(count, is_top, is_percent):
            said = {} if is_top else {"top": "0"}
            node = make("top10", **said, **({"percent": "1"} if is_percent else {}))
            node.set("val", _number(count))
        case AverageSide(is_above):
            node = make("dynamicFilter", type="aboveAverage" if is_above else "belowAverage")
        case MonthsOfYear(first, last):
            kind = f"M{first}" if first == last else f"Q{last // _QUARTER}"
            node = make("dynamicFilter", type=kind)
        case OtherFilter(name):
            raise ValueError(f"no se escribe un filtro {name}")
    return node


def _number(value: float) -> str:
    return str(int(value)) if value == int(value) else repr(float(value))
