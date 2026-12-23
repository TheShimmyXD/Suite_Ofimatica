"""Lo que una hoja guarda fuera de sus celdas y va con ellas al cortarlas y pegarlas."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from domain.formulas.cutting import Cut
from domain.formulas.cutting_rules import clears_target, cut_rule
from domain.formulas.moving_rules import RulePart
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from services.ooxml.structure.cut_cells import (
    has_whole_columns,
    has_whole_rows,
    put_columns,
    take_columns,
)
from services.ooxml.structure.sheet_cells import Change
from services.ooxml.structure.sheet_parts import (
    SHIFTERS,
    WITHOUT_PLACES,
    areas_of,
    change_sheet_formulas,
    is_formula,
    is_left_empty,
    not_yet,
    split_block,
    write_part,
)
from services.ooxml.xml_names import MAIN
from services.ooxml.xml_tree import Node, new_node

_MERGED = "Para cortar o pegar ahí, las celdas combinadas tienen que ir enteras."
# El orden en que la norma pide los hijos de una hoja, hasta donde se agrega algo.
_ORDER = (
    ("sheetPr", "dimension", "sheetViews", "sheetFormatPr", "cols", "sheetData", "sheetCalcPr")
    + ("sheetProtection", "protectedRanges", "scenarios", "autoFilter", "sortState")
    + ("dataConsolidate", "customSheetViews", "mergeCells", "phoneticPr", "conditionalFormatting")
    + ("dataValidations", "hyperlinks")
)
# Los atributos con prefijo de una revisión: en otra hoja, su prefijo puede no estar declarado.
_RX_PREFIXED = re.compile(rb"""\s(?!xml:|r:)[\w.-]+:[\w.-]+\s*=\s*("[^"]*"|'[^']*')""")


@dataclass(slots=True)
class Carried:
    """Lo que sale de una hoja y va a otra."""

    merged: list[Node] = field(default_factory=list)
    links: list[Node] = field(default_factory=list)
    rules: list[Node] = field(default_factory=list)
    validations: list[Node] = field(default_factory=list)
    columns: list[Node] = field(default_factory=list)


def cut_sheet_parts(
    root: Node, cut: Cut, sheet: str, change: Change, rules: Sequence[Area], checked: Sequence[Area]
) -> Carried:
    """
    Pone al día todo lo de una hoja menos sus celdas, y da lo que va a otra. change es para las
    fórmulas que no se parten; rules y checked, dónde hay reglas y validaciones en la hoja de donde
    se corta.
    """
    found = Carried()
    if cut.is_on_source(sheet) or cut.is_on_target(sheet):
        _check_known(root)
        _cut_columns(root, cut, sheet, found)
        _cut_places(root, cut, sheet, found)
    clears = clears_target(cut, rules), clears_target(cut, checked)
    for part in root.children:
        if part.local == "conditionalFormatting":
            blocks, moved = _cut_block(part, cut, sheet, change, clears[0])
            root.replace(part, blocks)
            found.rules += moved
        elif part.local == "dataValidations":
            found.validations += _cut_validations(part, cut, sheet, clears[1])
            if is_left_empty(part):
                root.remove(part)
        elif part.local == "extLst":
            _cut_extensions(part, cut, sheet, change, clears)
            if not part.children:
                root.remove(part)
        elif part.local in ("controls", "AlternateContent"):
            change_sheet_formulas(part, change)
    return found


def put_parts(root: Node, carried: Carried, step: int) -> None:
    """Pone en la hoja lo que llega de otra. step es cuántas columnas se corrió."""
    for kind, items in (("mergeCells", carried.merged), ("hyperlinks", carried.links)):
        _add_all(root, kind, items)
    _add_all(root, "dataValidations", carried.validations)
    last = max(
        (int(rule.get("priority", "0")) for rule in root.walk() if rule.local == "cfRule"),
        default=0,
    )
    for block in carried.rules:
        for rule in block.children:
            if rule.local == "cfRule":
                # Excel no admite dos con la misma prioridad: las que llegan van después.
                rule.set("priority", str(last + int(rule.get("priority", "0"))))
        _insert(root, _portable(block))
    if carried.columns:
        put_columns(_holder(root, "cols"), carried.columns, step)


def areas_with(root: Node, kind: str) -> list[Area]:
    """Los rangos con reglas (conditionalFormatting) o validaciones (dataValidation)."""
    return [area for node in root.walk() if node.local == kind for area in areas_of(node)]


def _check_known(root: Node) -> None:
    for part in root.children:
        if part.local in WITHOUT_PLACES or part.local in SHIFTERS:
            continue
        if part.local not in ("conditionalFormatting", "extLst"):
            raise EditError(not_yet(part.local))


def _cut_columns(root: Node, cut: Cut, sheet: str, found: Carried) -> None:
    """Una columna entera lleva su ancho y su estilo."""
    columns = root.find("cols")
    if columns is None or not has_whole_columns(cut.source):
        return
    taken = []
    if cut.is_on_source(sheet):
        taken = take_columns(columns, cut.source.left, cut.source.right)
    if cut.is_on_target(sheet):
        take_columns(columns, cut.target.left, cut.target.right)
    if cut.is_same_sheet:
        put_columns(columns, taken, cut.columns)
    else:
        found.columns = taken
    if not columns.children:
        root.remove(columns)


def _cut_places(root: Node, cut: Cut, sheet: str, found: Carried) -> None:
    """Combinadas, enlaces, filtro, orden, rangos sueltos y saltos de página."""
    source = cut.source if cut.is_on_source(sheet) else None
    target = cut.target if cut.is_on_target(sheet) else None
    for part in root.children:
        kind = part.local
        if kind == "mergeCells":
            merged = [Area.parse(item.get("ref")) for item in part.children]
            if source and any(a.overlaps(source) and not source.contains(a) for a in merged):
                raise EditError(_MERGED)
            found.merged += _carry(part, cut, source, target, lambda area, box: area.overlaps(box))
        elif kind == "hyperlinks":
            found.links += _carry(part, cut, source, target, lambda area, box: box.contains(area))
        elif kind == "autoFilter" and source and source.contains(Area.parse(part.get("ref"))):
            _move_filter(root, part, cut)
        elif kind == "sortState" and source and source.contains(Area.parse(part.get("ref"))):
            _move_references(part, cut)
        elif kind in ("protectedRanges", "ignoredErrors") and source and cut.is_same_sheet:
            for item in part.children:
                areas = [cut.moved(a) if source.contains(a) else a for a in areas_of(item)]
                item.set("sqref", " ".join(map(str, areas)))
        elif kind in ("rowBreaks", "colBreaks") and source and cut.is_same_sheet:
            _move_breaks(part, cut)
        elif kind == "dimension" and target:
            old = Area.parse(part.get("ref"))
            part.set("ref", str(_around(old, target)))
        if kind in ("mergeCells", "hyperlinks") and is_left_empty(part):
            root.remove(part)


def _carry(
    part: Node,
    cut: Cut,
    source: Area | None,
    target: Area | None,
    is_covered: Callable[[Area, Area], bool],
) -> list[Node]:
    """
    Mueve lo que está entero entre lo cortado y quita lo que queda tapado. Devuelve lo que va a
    otra hoja.
    """
    moved = []
    for item in part.children:
        area = Area.parse(item.get("ref"))
        if source and source.contains(area):
            item.set("ref", str(cut.moved(area)))
            if not cut.is_same_sheet:
                part.remove(item)
                moved.append(item)
        elif target and is_covered(area, target):
            part.remove(item)
    return moved


def _move_filter(root: Node, part: Node, cut: Cut) -> None:
    """El filtro va con sus celdas y, como en Excel, muestra otra vez las filas que escondía."""
    if not cut.is_same_sheet:
        raise EditError("Un rango con filtro todavía no se puede cortar a otra hoja.")
    old, columns = Area.parse(part.get("ref")), []
    for item in part.children:
        if item.local == "filterColumn":
            part.remove(item)
            columns.append(item)
    _move_references(part, cut)
    if not columns:
        return
    for row in root.find("sheetData").children:
        if old.top <= int(row.get("r")) <= old.bottom:
            row.set("hidden", None)


def _move_references(part: Node, cut: Cut) -> None:
    if not cut.is_same_sheet:
        # El orden guardado solo sirve para volver a aplicarlo donde estaba.
        return
    for node in part.walk():
        if node.get("ref") and cut.source.contains(area := Area.parse(node.get("ref"))):
            node.set("ref", str(cut.moved(area)))


def _move_breaks(part: Node, cut: Cut) -> None:
    """Un salto va con su fila o su columna si se corta entera."""
    if part.local == "colBreaks":
        is_whole, first, last = has_whole_columns(cut.source), cut.source.left, cut.source.right
        step = cut.columns
    else:
        is_whole, first, last = has_whole_rows(cut.source), cut.source.top, cut.source.bottom
        step = cut.rows
    if not is_whole:
        return
    lines = {int(item.get("id")): item for item in part.children}
    moved = {}
    for line, item in lines.items():
        # El número es el de la línea de antes del salto.
        new = line + step if first <= line + 1 <= last else line
        if new > 0:
            item.set("id", str(new))
            moved.setdefault(new, item)
    part.items = []
    for _, item in sorted(moved.items()):
        part.append(item)
    if part.get("manualBreakCount"):
        part.set("manualBreakCount", str(sum(1 for item in part.children if item.get("man"))))
    is_left_empty(part)


def _cut_block(
    block: Node, cut: Cut, sheet: str, change: Change, clears: bool
) -> tuple[list[Node], list[Node]]:
    """Los bloques de reglas que quedan en su hoja y los que van a otra."""

    def kept(areas: Sequence[Area], texts: Sequence[str]) -> list[RulePart]:
        return cut_rule(areas, texts, cut, sheet, clears=clears).kept

    def moved(areas: Sequence[Area], texts: Sequence[str]) -> list[RulePart]:
        return cut_rule(areas, texts, cut, sheet, clears=clears).moved

    gone = []
    if cut.is_on_source(sheet) and not cut.is_same_sheet:
        gone = split_block(block, moved, lambda text: text)
        if any(node.local == "extLst" or node.prefix == "x14:" for b in gone for node in b.walk()):
            raise EditError("Una barra de datos todavía no se puede cortar a otra hoja.")
    return split_block(block, kept, change), gone


def _cut_validations(part: Node, cut: Cut, sheet: str, clears: bool) -> list[Node]:
    """Deja las que quedan en su hoja y devuelve las que van a otra."""
    gone = []
    for item in part.children:
        texts = [node.text for node in item.walk() if is_formula(node)]
        found = cut_rule(areas_of(item), texts, cut, sheet, clears=clears, splits=False)
        news = []
        for parts, into in ((found.kept, news), (found.moved, gone)):
            for piece in parts:
                new = item.copy()
                write_part(new, [node for node in new.walk() if is_formula(node)], piece)
                into.append(new)
        part.replace(item, news)
    return gone


def _cut_extensions(
    part: Node, cut: Cut, sheet: str, change: Change, clears: tuple[bool, bool]
) -> None:
    for extension in part.children:
        for content in extension.children:
            moved = []
            if content.local == "conditionalFormattings":
                for block in content.children:
                    blocks, _ = _cut_block(block, cut, sheet, change, clears[0])
                    content.replace(block, blocks)
            elif content.local == "dataValidations":
                moved = _cut_validations(content, cut, sheet, clears[1])
                is_left_empty(content)
            elif any(n.local in ("f", "sqref") or n.get("ref") for n in content.walk()):
                if cut.is_on_source(sheet) or cut.is_on_target(sheet):
                    raise EditError(not_yet(content.local))
                continue
            else:
                continue
            if moved:
                raise EditError(
                    "Una validación que usa otra hoja todavía no se puede cortar a otra hoja."
                )
            if not content.children:
                extension.remove(content)
        if not extension.children:
            part.remove(extension)


def _add_all(root: Node, kind: str, items: list[Node]) -> None:
    if not items:
        return
    holder = _holder(root, kind)
    for item in items:
        if any(name.rpartition("}")[2] == "id" and "}" in name for name in item.attributes):
            raise EditError("Un enlace a una página todavía no se puede cortar a otra hoja.")
        holder.append(_portable(item))
    if kind != "hyperlinks":
        holder.set("count", str(len(holder.children)))


def _holder(root: Node, kind: str) -> Node:
    found = root.find(kind)
    if found is None:
        found = new_node(f"{MAIN}{kind}", f"{root.prefix}{kind}")
        _insert(root, found)
    return found


def _insert(root: Node, node: Node) -> None:
    """Pone un elemento en el sitio que le toca entre los de la hoja."""
    place = _ORDER.index(node.local)
    after = next(
        (c for c in root.children if c.local not in _ORDER or _ORDER.index(c.local) > place), None
    )
    if after is None:
        root.append(node)
    else:
        root.replace(after, [node, after])


def _portable(node: Node) -> Node:
    for item in node.walk():
        item.tag = _RX_PREFIXED.sub(b"", item.tag)
    return node


def _around(first: Area, second: Area) -> Area:
    return Area(
        min(first.top, second.top),
        min(first.left, second.left),
        max(first.bottom, second.bottom),
        max(first.right, second.right),
    )
