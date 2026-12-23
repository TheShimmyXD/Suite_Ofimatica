"""Lo que una hoja guarda fuera de sus celdas y nombra posiciones: vista, filtro, reglas, saltos."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from uuid import NAMESPACE_OID, uuid5

from domain.formulas.moving import shift_formula
from domain.formulas.moving_rules import RulePart, shift_rule, shift_validation
from domain.sheets.editing import EditError
from domain.sheets.references import Area, column_letters, parse_cell
from domain.sheets.shifting import Shift
from services.ooxml.structure.sheet_cells import Change
from services.ooxml.xml_tree import Node

# Los hijos de la hoja que no nombran celdas, o que se corren en otro archivo de esta carpeta.
WITHOUT_PLACES = frozenset(
    ("sheetPr", "sheetFormatPr", "cols", "sheetData", "sheetCalcPr", "sheetProtection")
    + ("phoneticPr", "printOptions", "pageMargins", "pageSetup", "headerFooter")
    + ("customProperties", "drawing", "legacyDrawing", "legacyDrawingHF", "picture")
    + ("controls", "AlternateContent", "tableParts")
)
_UNKNOWN = {
    "oleObjects": "objetos incrustados",
    "scenarios": "escenarios",
    "dataConsolidate": "una consolidación de datos",
    "customSheetViews": "vistas personalizadas",
    "cellWatches": "celdas en la ventana Inspección",
    "sparklineGroups": "minigráficos",
}
_FORMULA_TAGS = frozenset(("formula", "formula1", "formula2"))

# En qué trozos queda una regla, de dónde se aplica y sus fórmulas.
Split = Callable[[Sequence[Area], Sequence[str]], list[RulePart]]


def shift_parts(root: Node, shift: Shift, sheet: str) -> None:
    """Corre todo lo de la hoja menos celdas, columnas, controles y tablas."""
    for part in root.children:
        name = part.local
        if name in WITHOUT_PLACES:
            continue
        if name == "conditionalFormatting":
            root.replace(part, _shift_rules(part, shift, sheet))
        elif name == "extLst":
            _shift_extensions(root, part, shift, sheet)
        elif name in SHIFTERS:
            if SHIFTERS[name](part, shift, sheet):
                root.remove(part)
        else:
            raise EditError(not_yet(name))


def change_sheet_formulas(root: Node, change: Change) -> None:
    """Pasa por change las fórmulas de reglas, validaciones y controles; no las de las celdas."""
    for part in root.children:
        if part.local != "sheetData":
            for node in part.walk():
                change_node(node, change)


def change_node(node: Node, change: Change) -> None:
    if is_formula(node):
        if (new := change(node.text)) != node.text:
            node.text = new
    elif node.local == "cfvo" and node.get("val"):
        node.set("val", change(node.get("val")))
    elif node.local == "controlPr":
        for name in ("linkedCell", "listFillRange"):
            if node.get(name):
                node.set(name, change(node.get(name)))


def is_formula(node: Node) -> bool:
    """En la extensión x14, la fórmula de formula1 va en un <xm:f> de dentro."""
    return node.local == "f" or (node.local in _FORMULA_TAGS and not node.children)


def not_yet(name: str) -> str:
    """Por qué no se puede cambiar una hoja que tiene ese elemento."""
    what = _UNKNOWN.get(name, f"algo que la suite no conoce ({name})")
    return f"La hoja tiene {what}, que todavía no se puede correr."


def _shift_dimension(part: Node, shift: Shift, _: str) -> bool:
    part.set("ref", str(shift.formatted_area(Area.parse(part.get("ref"))) or "A1"))
    return False


def _shift_views(part: Node, shift: Shift, _: str) -> bool:
    axis = "xSplit" if shift.by_columns else "ySplit"
    for view in part.children:
        pane = view.find("pane")
        if pane is None or not pane.get("state").startswith("frozen") or not pane.get(axis):
            continue
        top, left = parse_cell(view.get("topLeftCell", "A1"))
        start = left if shift.by_columns else top
        old = int(float(pane.get(axis)))
        new = _frozen_count(shift, start, old)
        pane.set(axis, str(new))
        row, column = parse_cell(pane.get("topLeftCell", "A1"))
        line = max((column if shift.by_columns else row) + new - old, start + new)
        place = f"{column_letters(line)}{row}" if shift.by_columns else None
        pane.set("topLeftCell", place or f"{column_letters(column)}{line}")
    return False


def _frozen_count(shift: Shift, start: int, count: int) -> int:
    """Cuántas líneas quedan fijas: siempre al menos una."""
    last = start + count - 1
    if not shift.deletes:
        return count + (shift.count if shift.first <= last else 0)
    gone = max(0, min(last, shift.last) - max(start, shift.first) + 1)
    return max(1, count - gone)


def _shift_filter(part: Node, shift: Shift, _: str) -> bool:
    old = Area.parse(part.get("ref"))
    header = shift.area(Area(old.top, old.left, old.top, old.right))
    new = shift.area(old)
    if header is None or new is None:
        return True
    part.set("ref", str(new))
    for node in part.children:
        if node.local == "filterColumn" and shift.by_columns:
            column = shift.line(old.left + int(node.get("colId")))
            if column is None:
                part.remove(node)
            else:
                node.set("colId", str(column - new.left))
        elif node.local == "sortState" and shift_sort(node, shift, ""):
            part.remove(node)
    return False


def shift_sort(part: Node, shift: Shift, _: str) -> bool:
    if _shift_reference(part, shift):
        return True
    for node in part.children:
        if node.local == "sortCondition" and _shift_reference(node, shift):
            part.remove(node)
    return not part.children


def _shift_reference(node: Node, shift: Shift) -> bool:
    """True si no queda nada del rango."""
    moved = shift.area(Area.parse(node.get("ref")))
    if moved is not None:
        node.set("ref", str(moved))
    return moved is None


def _shift_merged(part: Node, shift: Shift, _: str) -> bool:
    for item in part.children:
        gone = _shift_reference(item, shift)
        # De una sola celda ya no es una combinada.
        if gone or ":" not in item.get("ref"):
            part.remove(item)
    return is_left_empty(part)


def _shift_links(part: Node, shift: Shift, _: str) -> bool:
    for item in part.children:
        if _shift_reference(item, shift):
            part.remove(item)
    return not part.children


def _shift_ranges(part: Node, shift: Shift, _: str) -> bool:
    for item in part.children:
        moved = [shift.area(area) for area in _areas(item.get("sqref"))]
        if any(moved):
            item.set("sqref", _written([area for area in moved if area]))
        else:
            part.remove(item)
    return not part.children


def _shift_breaks(part: Node, shift: Shift, _: str) -> bool:
    if shift.by_columns != (part.local == "colBreaks"):
        return False
    for item in part.children:
        # El número es el de la línea de antes del salto; se corre con la de después.
        after = shift.line(int(item.get("id")) + 1)
        if after is None or after == 1:
            part.remove(item)
        else:
            item.set("id", str(after - 1))
    if part.get("manualBreakCount"):
        manual = sum(1 for item in part.children if item.get("man"))
        part.set("manualBreakCount", str(manual))
    return is_left_empty(part)


def _shift_validations(part: Node, shift: Shift, sheet: str) -> bool:
    for item in part.children:
        areas, formulas = areas_of(item), [n for n in item.walk() if is_formula(n)]
        moved = shift_validation(areas, [node.text for node in formulas], shift, sheet)
        if moved is None:
            part.remove(item)
        else:
            write_part(item, formulas, moved)
    return is_left_empty(part)


def _shift_rules(block: Node, shift: Shift, sheet: str) -> list[Node]:
    return split_block(
        block,
        lambda areas, texts: shift_rule(areas, texts, shift, sheet),
        lambda text: shift_formula(text, shift, sheet, sheet),
    )


def split_block(block: Node, split: Split, change: Change) -> list[Node]:
    """
    Los bloques que quedan de uno: las reglas que siguen cubriendo lo mismo van juntas. split dice
    en qué trozos queda cada regla; change es para las demás fórmulas, como el límite de una barra.
    """
    areas = areas_of(block)
    blocks: dict[tuple[Area, ...], list[Node]] = {}
    for rule in [child for child in block.children if child.local == "cfRule"]:
        texts = [node.text for node in rule.children if is_formula(node)]
        for number, part in enumerate(split(areas, texts)):
            new = rule.copy()
            own = [node for node in new.children if is_formula(node)]
            for node in new.walk():
                if not any(node is one for one in own):
                    change_node(node, change)
            for node, text in zip(own, part.formulas, strict=True):
                if node.text != text:
                    node.text = text
            if number and new.get("id"):
                new.set("id", f"{{{uuid5(NAMESPACE_OID, f'{new.get("id")}{number}')}}}".upper())
            blocks.setdefault(tuple(part.areas), []).append(new)
    found = []
    for places, rules in blocks.items():
        new = block.copy()
        first, *others = [child for child in new.children if child.local == "cfRule"]
        for other in others:
            new.remove(other)
        new.replace(first, rules)
        _set_place(new, places)
        found.append(new)
    return found


def write_part(node: Node, formulas: list[Node], part: RulePart) -> None:
    """Pone en una validación sus fórmulas y dónde se aplica."""
    for formula, text in zip(formulas, part.formulas, strict=True):
        if formula.text != text:
            formula.text = text
    _set_place(node, part.areas)


def _shift_extensions(root: Node, part: Node, shift: Shift, sheet: str) -> None:
    for extension in part.children:
        for content in extension.children:
            if content.local == "conditionalFormattings":
                for block in content.children:
                    content.replace(block, _shift_rules(block, shift, sheet))
            elif content.local == "dataValidations":
                _shift_validations(content, shift, sheet)
            elif any(n.local in ("f", "sqref") or n.get("ref") for n in content.walk()):
                raise EditError(not_yet(content.local))
            else:
                continue
            if not content.children:
                extension.remove(content)
        if not extension.children:
            part.remove(extension)
    if not part.children:
        root.remove(part)


def areas_of(node: Node) -> list[Area]:
    """Dónde se aplica: en un atributo o, en x14, en un elemento de dentro."""
    inside = node.find("sqref")
    return _areas(node.get("sqref") if inside is None else inside.text)


def _set_place(node: Node, areas: list[Area] | tuple[Area, ...]) -> None:
    inside, text = node.find("sqref"), _written(areas)
    if inside is None:
        node.set("sqref", text)
    elif inside.text != text:
        inside.text = text


def _areas(text: str) -> list[Area]:
    return [Area.parse(one) for one in text.split()]


def _written(areas: list[Area] | tuple[Area, ...]) -> str:
    return " ".join(map(str, areas))


def is_left_empty(part: Node) -> bool:
    """Excel no abre una lista sin nada. Si queda algo, pone al día la cuenta."""
    if part.get("count"):
        part.set("count", str(len(part.children)))
    return not part.children


SHIFTERS = {
    "dimension": _shift_dimension,
    "sheetViews": _shift_views,
    "autoFilter": _shift_filter,
    "sortState": shift_sort,
    "mergeCells": _shift_merged,
    "dataValidations": _shift_validations,
    "hyperlinks": _shift_links,
    "protectedRanges": _shift_ranges,
    "ignoredErrors": _shift_ranges,
    "rowBreaks": _shift_breaks,
    "colBreaks": _shift_breaks,
}
