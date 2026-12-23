"""Agrega y quita hojas de un libro."""

from __future__ import annotations

import re
from collections.abc import Callable

from domain.formulas.moving import drop_sheet, drop_table
from domain.sheets.editing import EditError
from domain.sheets.workbook import Visibility, WorkbookInfo
from services.ooxml.package import Package, Part
from services.ooxml.recalculation import ask_to_recalculate
from services.ooxml.structure.formulas import change_drawings, change_other_sheets
from services.ooxml.structure.parts import (
    check_parts,
    declare_part,
    free_part_name,
    put_tree,
    relate,
    remove_part,
    table_parts,
    tree_of,
)
from services.ooxml.structure.sheet_cells import Change
from services.ooxml.workbook_reader import read_workbook_info, workbook_part
from services.ooxml.xml_names import MAIN, is_true
from services.ooxml.xml_splice import set_attribute
from services.ooxml.xml_tree import Node

_SHEET_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
_NEW_NAME = "Hoja"
# Como la hoja nueva del Excel en español: columnas de 10 caracteres y filas de una línea.
_EMPTY = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    f'<worksheet xmlns="{MAIN[1:-1]}"><sheetViews><sheetView workbookViewId="0"/></sheetViews>'
    '<sheetFormatPr baseColWidth="10" defaultRowHeight="15"/><sheetData/></worksheet>'
)
_RX_ID = re.compile(rb"\s([\w.-]+:id)\s*=")


def insert_sheet(package: Package, index: int) -> Package:
    """El libro con una hoja vacía antes de la que está en index; el de entrada no cambia."""
    package = Package(dict(package.parts))
    info = read_workbook_info(package)
    book = workbook_part(package)
    tree = tree_of(package, book)
    check_structure(tree.root)
    folder = book.rpartition("/")[0]
    model = package.parts[book]
    name = free_part_name(package, f"{folder}/worksheets/sheet.xml".lstrip("/"))
    package.parts[name] = Part(_EMPTY.encode(), model.date_time, model.compress_type)
    declare_part(package, name, _SHEET_TYPE)
    add_entry(tree.root, index, _free_name(info), relate(package, book, "worksheet", name))
    put_tree(package, book, tree)
    return package


def add_entry(root: Node, index: int, name: str, relation: str) -> None:
    """Pone una hoja en la lista del libro y corre el número de las que siguen."""
    holder = root.find("sheets")
    model = holder.children[0]
    new = model.copy()
    new.set("name", name)
    new.set("sheetId", str(max(int(node.get("sheetId")) for node in holder.children) + 1))
    new.set("state", None)
    # El prefijo de r:id lo pone cada libro.
    new.tag = set_attribute(new.tag, _RX_ID.search(model.tag)[1].decode(), relation)
    if index < len(holder.children):
        after = holder.children[index]
        holder.replace(after, [new, after])
    else:
        holder.append(new)
    renumber(root, lambda number: number + (number >= index))


def delete_sheet(package: Package, index: int) -> Package:
    """El libro sin esa hoja: lo que la usaba queda en #REF!. El de entrada no cambia."""
    package = Package(dict(package.parts))
    info = read_workbook_info(package)
    sheet = info.sheets[index]
    book = workbook_part(package)
    tree = tree_of(package, book)
    check_structure(tree.root)
    others = [item for item in info.sheets if item is not sheet]
    if all(item.visibility is not Visibility.VISIBLE for item in others):
        raise EditError("Un libro necesita al menos una hoja visible.")
    if sheet.has_cells:
        check_parts(package, sheet)
    tables = [table.name for table in table_parts(package, sheet.part)]
    order = [item.name for item in info.sheets]

    def change(text: str, _home: str | None = None) -> str:
        text = drop_sheet(text, sheet.name, order)
        for table in tables:
            text = drop_table(text, table)
        return text

    change_other_sheets(package, info, change, sheet.name, tables, skip=sheet)
    holder = tree.root.find("sheets")
    holder.remove(holder.children[index])
    _drop_names(tree.root, index, change)
    renumber(tree.root, lambda number: number - (number > index))
    put_tree(package, book, tree)
    remove_part(package, book, sheet.part)
    change_drawings(package, read_workbook_info(package), change)
    ask_to_recalculate(package)
    return package


def check_structure(root: Node) -> None:
    """EditError si el libro está protegido contra cambios en sus hojas."""
    protection = root.find("workbookProtection")
    if protection is not None and is_true(protection.get("lockStructure") or None):
        raise EditError("El libro está protegido: no deja cambiar sus hojas.")


def _free_name(info: WorkbookInfo) -> str:
    taken = {sheet.name.casefold() for sheet in info.sheets}
    number = len(info.sheets) + 1
    while f"{_NEW_NAME}{number}".casefold() in taken:
        number += 1
    return f"{_NEW_NAME}{number}"


def _drop_names(root: Node, index: int, change: Change) -> None:
    holder = root.find("definedNames")
    if holder is None:
        return
    for name in holder.children:
        if name.get("localSheetId") == str(index):
            holder.remove(name)
        elif (moved := change(name.text)) != name.text:
            name.text = moved
    if not holder.children:
        root.remove(holder)


def renumber(root: Node, moved: Callable[[int], int]) -> None:
    """Las hojas se nombran por su número de orden en los nombres propios y en las vistas."""
    names, views = root.find("definedNames"), root.find("bookViews")
    for name in names.children if names else []:
        if name.get("localSheetId"):
            name.set("localSheetId", str(moved(int(name.get("localSheetId")))))
    last = len(root.find("sheets").children) - 1
    for view in views.children if views else []:
        for attribute in ("activeTab", "firstSheet"):
            if view.get(attribute):
                view.set(attribute, str(min(moved(int(view.get(attribute))), last)))
