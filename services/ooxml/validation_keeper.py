"""Deja una hoja con las validaciones que tenía, y lo demás de su cola como está ahora."""

from __future__ import annotations

from dataclasses import replace

from domain.sheets.history import SheetExtras
from services.ooxml.sheet_tail import put_tail, read_tail
from services.ooxml.structure.sheet_order import insert_in_order
from services.ooxml.xml_tree import Node

_NAME = "dataValidations"


def with_old_validations(data: bytes, now: SheetExtras, old: SheetExtras) -> SheetExtras:
    """data es la parte de la hoja, que termina en la cola now; old es la de antes."""
    start = data[: len(data) - len(now.tail)]
    tree, then = read_tail(data), read_tail(start + old.tail)
    _swap(tree.root, tree.root.find(_NAME), then.root.find(_NAME))
    _swap_extension(tree.root, then.root)
    return replace(now, tail=put_tail(data, tree)[len(start) :])


def _swap(parent: Node, now: Node | None, old: Node | None) -> None:
    if now is not None:
        parent.remove(now)
    if old is not None:
        insert_in_order(parent, old)


def _swap_extension(now: Node, old: Node) -> None:
    """Las que miran otra hoja van en <extLst>, cada clase de cosa en su <ext>."""
    mine, its = now.find("extLst"), old.find("extLst")
    current = _extension(mine)
    wanted = _extension(its)
    if current is not None and wanted is not None:
        mine.replace(current, [wanted])
    elif current is not None:
        mine.remove(current)
        if not mine.children:
            now.remove(mine)
    elif wanted is not None and mine is not None:
        mine.append(wanted)
    elif wanted is not None:
        # Lo demás que hubiera en la lista de antes no vuelve: solo sus validaciones.
        for item in its.children:
            if item is not wanted:
                its.remove(item)
        now.append(its)


def _extension(items: Node | None) -> Node | None:
    if items is None:
        return None
    return next((item for item in items.children if item.find(_NAME) is not None), None)
