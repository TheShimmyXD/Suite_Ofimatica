"""Cambia el nombre, el orden, la visibilidad y el color de las hojas de un libro."""

from __future__ import annotations

from collections.abc import Callable

from domain.formulas.moving import rename_sheet, reorder_sheets
from domain.sheets.editing import EditError
from domain.sheets.formatting import is_color
from domain.sheets.sheet_names import check_sheet_name
from domain.sheets.workbook import Visibility, WorkbookInfo
from services.ooxml.package import Package
from services.ooxml.recalculation import ask_to_recalculate
from services.ooxml.structure.formulas import change_drawings, change_other_sheets
from services.ooxml.structure.parts import check_pivot_source, put_tree, tree_of
from services.ooxml.structure.sheets import check_structure, renumber
from services.ooxml.workbook_reader import read_workbook_info, workbook_part
from services.ooxml.xml_names import MAIN
from services.ooxml.xml_tree import Node, Tree, new_node


def rename(package: Package, index: int, name: str) -> Package:
    """El libro con otro nombre para esa hoja, también en lo que la nombra."""
    package, info, tree = _opened(package)
    old = info.sheets[index].name
    check_sheet_name(name, [sheet.name for i, sheet in enumerate(info.sheets) if i != index])
    check_pivot_source(package, info.sheets[index])

    def change(text: str, _home: str | None = None) -> str:
        return rename_sheet(text, old, name)

    _change_formulas(package, info, tree, change, old)
    tree.root.find("sheets").children[index].set("name", name)
    put_tree(package, workbook_part(package), tree)
    ask_to_recalculate(package)
    return package


def move(package: Package, index: int, place: int) -> Package:
    """El libro con esa hoja en el puesto place, contado sin ella."""
    package, info, tree = _opened(package)
    before = [sheet.name for sheet in info.sheets]
    after = [name for i, name in enumerate(before) if i != index]
    after.insert(place, before[index])

    def change(text: str, _home: str | None = None) -> str:
        return reorder_sheets(text, before[index], before, after)

    _change_formulas(package, info, tree, change, before[index])
    holder = tree.root.find("sheets")
    nodes = holder.children
    ordered = iter(sorted(nodes, key=lambda node: after.index(node.get("name"))))
    holder.items = [item if isinstance(item, bytes) else next(ordered) for item in holder.items]
    # Una vista puede nombrar una hoja que no existe: esa se deja como está.
    renumber(tree.root, lambda n: after.index(before[n]) if n < len(before) else n)
    put_tree(package, workbook_part(package), tree)
    ask_to_recalculate(package)
    return package


def show(package: Package, index: int, visible: bool) -> Package:
    """El libro con esa hoja a la vista u oculta. EditError si no quedaría ninguna."""
    package, info, tree = _opened(package)
    seen = [i for i, sheet in enumerate(info.sheets) if sheet.visibility is Visibility.VISIBLE]
    others = [i for i in seen if i != index]
    if not visible and not others:
        raise EditError("Un libro necesita al menos una hoja visible.")
    tree.root.find("sheets").children[index].set("state", None if visible else "hidden")
    if not visible:
        near = next((i for i in others if i > index), others[-1])
        _look_at_another(tree.root, index, near)
        sheet = tree_of(package, info.sheets[index].part)
        unselect(sheet.root)
        put_tree(package, info.sheets[index].part, sheet)
    put_tree(package, workbook_part(package), tree)
    return package


def paint_tab(package: Package, index: int, color: str | None) -> Package:
    """El libro con esa pestaña de un color, RRGGBB, o sin él si es None."""
    if color is not None and not is_color(color):
        raise EditError("El color no es válido.")
    package, info, _ = _opened(package)
    part = info.sheets[index].part
    tree = tree_of(package, part)
    root = tree.root
    look = root.find("sheetPr")
    if look is None:
        look = new_node(f"{MAIN}sheetPr", f"{root.prefix}sheetPr")
        # La norma la pone de primera.
        root.items.insert(0, look)
    if (old := look.find("tabColor")) is not None:
        look.remove(old)
    if color is not None:
        rest, look.items = look.items, []
        rgb = f"FF{color.upper()}"
        look.append(new_node(f"{MAIN}tabColor", f"{root.prefix}tabColor", rgb=rgb))
        look.items += rest
    put_tree(package, part, tree)
    return package


def unselect(root: Node) -> None:
    """Quita la hoja de las elegidas: Excel escribe a la vez en todas las que lo están."""
    views = root.find("sheetViews")
    for view in views.children if views else []:
        view.set("tabSelected", None)


def _opened(package: Package) -> tuple[Package, WorkbookInfo, Tree]:
    """Un paquete aparte para cambiarlo, con lo que dice de sus hojas."""
    package = Package(dict(package.parts))
    tree = tree_of(package, workbook_part(package))
    check_structure(tree.root)
    return package, read_workbook_info(package), tree


def _change_formulas(
    package: Package, info: WorkbookInfo, book: Tree, change: Callable[..., str], sheet: str
) -> None:
    """Todas las del libro: celdas, reglas, tablas, dibujos y nombres."""
    change_other_sheets(package, info, change, sheet, [])
    change_drawings(package, info, change)
    names = book.root.find("definedNames")
    for name in names.children if names else []:
        if (new := change(name.text)) != name.text:
            name.text = new


def _look_at_another(root: Node, index: int, near: int) -> None:
    """Si el libro se abría en la hoja index, se abre en near."""
    views = root.find("bookViews")
    if views is None:
        if index:
            # Sin vistas se abre en la primera.
            return
        views = new_node(f"{MAIN}bookViews", f"{root.prefix}bookViews")
        views.append(new_node(f"{MAIN}workbookView", f"{root.prefix}workbookView"))
        sheets = root.find("sheets")
        root.replace(sheets, [views, sheets])
    for view in views.children:
        for attribute in ("activeTab", "firstSheet"):
            if int(view.get(attribute, "0")) == index:
                view.set(attribute, str(near))
