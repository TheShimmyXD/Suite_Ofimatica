"""Duplica una hoja de un libro, con sus tablas, dibujos, notas y nombres."""

from __future__ import annotations

import re

from domain.formulas.moving import point_to_copy, rename_table, uses_sheet
from domain.sheets.editing import EditError
from domain.sheets.sheet_names import copy_name, place_after
from domain.sheets.workbook import Visibility
from services.ooxml.package import Package
from services.ooxml.recalculation import ask_to_recalculate
from services.ooxml.relations import read_relations
from services.ooxml.structure.formulas import change_sheet, change_sheet_drawings
from services.ooxml.structure.parts import (
    check_parts,
    copy_part,
    put_tree,
    relate,
    table_parts,
    tree_of,
)
from services.ooxml.structure.sheet_cells import Change
from services.ooxml.structure.sheet_changes import unselect
from services.ooxml.structure.sheets import add_entry, check_structure
from services.ooxml.workbook_reader import read_workbook_info, workbook_part
from services.ooxml.xml_tree import Node

# Una celda, en cualquiera de las dos formas de escribirla: una tabla no se puede llamar así.
_RX_CELL = re.compile(r"[A-Za-z]{1,3}[0-9]+|[Rr][0-9]*[Cc][0-9]*")


def duplicate(package: Package, index: int) -> tuple[Package, int]:
    """
    El libro con una copia de esa hoja, y dónde quedó. El de entrada no cambia.

    Como en Excel, lo que la copia decía de su hoja lo dice de sí misma, y los nombres del libro
    que usan la hoja nacen también en la copia, solo para ella.
    """
    package = Package(dict(package.parts))
    info, book = read_workbook_info(package), workbook_part(package)
    sheet = info.sheets[index]
    tree = tree_of(package, book)
    check_structure(tree.root)
    if not sheet.has_cells:
        raise EditError("Una hoja de gráfico todavía no se puede duplicar.")
    check_parts(package, sheet)
    names = [item.name for item in info.sheets]
    name = copy_name(sheet.name, names)
    part = copy_part(package, sheet.part)
    tables = _rename_tables(package, part, _defined(tree.root))

    def change(text: str) -> str:
        text = point_to_copy(text, sheet.name, name)
        for old, new in tables.items():
            text = rename_table(text, old, new)
        return text

    change_sheet(package, part, change, sheet.name, [*tables])
    change_sheet_drawings(package, part, change)
    _clean(package, part)
    hidden = [item.visibility is not Visibility.VISIBLE for item in info.sheets]
    place = place_after(hidden, index)
    add_entry(tree.root, place, name, relate(package, book, "worksheet", part))
    _copy_names(tree.root, index, place, sheet.name, names, change)
    put_tree(package, book, tree)
    ask_to_recalculate(package)
    return package, place


def _rename_tables(package: Package, part: str, taken: set[str]) -> dict[str, str]:
    """Le pone a cada tabla de la copia un número y un nombre propios: Tabla1 pasa a Tabla13."""
    everywhere = [
        table
        for source in {
            relation.target for relation in read_relations(package, workbook_part(package)).values()
        }
        for table in table_parts(package, source)
    ]
    taken |= {table.name.casefold() for table in everywhere}
    own = table_parts(package, part)
    # Excel deja un número sin usar la primera vez que copia.
    number = max((int(table.root.get("id")) for table in everywhere), default=0) + 2
    found = {}
    for table in own:
        old = table.name
        new = f"{old}{number}"
        while new.casefold() in taken or _RX_CELL.fullmatch(new):
            new = f"{old}_{number}" if _RX_CELL.fullmatch(new) else f"{new}_1"
        taken.add(new.casefold())
        found[old] = new
        table.root.set("id", str(number))
        for attribute in ("name", "displayName"):
            table.root.set(attribute, new)
        put_tree(package, table.part, table.tree)
        number += 1
    return found


def _defined(root: Node) -> set[str]:
    names = root.find("definedNames")
    return {name.get("name").casefold() for name in names.children} if names else set()


def _clean(package: Package, part: str) -> None:
    tree = tree_of(package, part)
    unselect(tree.root)
    if (look := tree.root.find("sheetPr")) is not None:
        # El nombre con que la conocen las macros es de una sola hoja.
        look.set("codeName", None)
    put_tree(package, part, tree)


def _copy_names(
    root: Node, index: int, place: int, sheet: str, order: list[str], change: Change
) -> None:
    holder = root.find("definedNames")
    if holder is None:
        return
    # add_entry ya corrió los números: la copia es place, y la hoja, que va antes, sigue en index.
    own = {
        name.get("name").casefold()
        for name in holder.children
        if name.get("localSheetId") == str(index)
    }
    for name in holder.children:
        local = name.get("localSheetId")
        if local:
            is_copied = local == str(index)
        else:
            is_copied = name.get("name").casefold() not in own
            is_copied = is_copied and uses_sheet(name.text, sheet, order)
        if is_copied:
            new = name.copy()
            new.set("localSheetId", str(place))
            if (text := change(name.text)) != name.text:
                new.text = text
            holder.replace(name, [name, new])
