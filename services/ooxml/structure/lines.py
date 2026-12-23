"""Lleva un libro entero a otro con filas o columnas de más o de menos en una de sus hojas."""

from __future__ import annotations

from domain.formulas.moving import drop_table, shift_formula
from domain.sheets.editing import EditError
from domain.sheets.fonts import measure
from domain.sheets.references import Area
from domain.sheets.shifting import Shift
from services.ooxml.package import Package
from services.ooxml.recalculation import (
    drop_calculation_chain,
    has_formulas,
    request_recalculation,
)
from services.ooxml.relations import read_relations
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.structure.drawings import (
    Ruler,
    ruler_of,
    shift_boxes,
    shift_controls,
    shift_drawing,
)
from services.ooxml.structure.formulas import change_drawings, change_other_sheets
from services.ooxml.structure.parts import (
    check_parts,
    drop_unnamed,
    put_tree,
    related,
    remove_part,
    table_parts,
    tree_of,
)
from services.ooxml.structure.sheet_cells import (
    blocks_in,
    change_formulas,
    has_styled_columns,
    number_rows,
    shift_cells,
    shift_columns_look,
)
from services.ooxml.structure.sheet_parts import change_sheet_formulas, is_left_empty, shift_parts
from services.ooxml.structure.tables import (
    TablePart,
    check_tables,
    clear_first_row,
    fill_table,
    fitted_shift,
    keeps_first_row,
    shift_table,
)
from services.ooxml.workbook_reader import read_workbook_info, workbook_part
from services.ooxml.xml_tree import Node, Tree

_FILTER_NAME = "_xlnm._FilterDatabase"


def shift_package(package: Package, index: int, shift: Shift) -> Package:
    """
    El libro tras insertar o borrar esas filas o columnas en una hoja; el de entrada no cambia.

    EditError si Excel no lo deja, o si la hoja tiene algo que todavía no se sabe correr.
    """
    return _Shifting(Package(dict(package.parts)), index, shift).run()


class _Shifting:
    def __init__(self, package: Package, index: int, shift: Shift) -> None:
        self._package = package
        self._info = read_workbook_info(package)
        self._index = index
        self._sheet = self._info.sheets[index]
        check_parts(package, self._sheet)
        self._tree = tree_of(package, self._sheet.part)
        self._data = self._tree.root.find("sheetData")
        self._tables = table_parts(package, self._sheet.part)
        check_tables(self._tables, shift)
        self._shift, self._emptied = fitted_shift(self._tables, shift)
        for block in blocks_in(self._data):
            if self._shift.cuts(block):
                raise EditError(f"No se puede cambiar una parte de la matriz {block}.")
        # Las tablas que se borran y las columnas que pierden las que quedan.
        self._lost: dict[str, list[str] | None] = {}
        self._loses_filter = False

    def run(self) -> Package:
        package, root = self._package, self._tree.root
        ruler = self._ruler()
        if self._emptied is not None:
            clear_first_row(self._data, self._emptied)
        areas = [table.area for table in self._tables]
        self._shift_tables()
        self._shift_sheet(root)
        for table, area in zip(self._tables, areas, strict=True):
            if table.is_gone:
                self._forget_table(root, table)
            else:
                fill_table(self._data, table, area, self._shift)
        controls = shift_controls(root, ruler)
        self._shift_notes()
        put_tree(package, self._sheet.part, self._tree)
        for part in related(package, self._sheet.part, "vmlDrawing"):
            boxes = tree_of(package, part)
            shift_boxes(boxes.root, ruler, controls)
            put_tree(package, part, boxes)
            drop_unnamed(package, part, boxes)
        for part in related(package, self._sheet.part, "drawing"):
            drawing = tree_of(package, part)
            shift_drawing(drawing.root, ruler)
            put_tree(package, part, drawing)
            drop_unnamed(package, part, drawing)
        change_other_sheets(
            package, self._info, self._change, self._sheet.name, [*self._lost], skip=self._sheet
        )
        change_drawings(package, self._info, self._change)
        self._change_names()
        drop_calculation_chain(package)
        if has_formulas(package):
            request_recalculation(package)
        return package

    def _change(self, text: str, home: str | None, only_fixed: bool = False) -> str:
        """Una fórmula de la hoja home, o de fuera de las hojas si es None."""
        text = shift_formula(text, self._shift, self._sheet.name, home, only_fixed)
        for table, columns in self._lost.items():
            text = drop_table(text, table, columns)
        return text

    def _change_here(self, text: str) -> str:
        return self._change(text, self._sheet.name)

    def _ruler(self) -> Ruler:
        """Las medidas de antes: basta la hoja sin sus celdas."""
        number_rows(self._data)
        rows = [Node(row.name, row.tag, row.attributes) for row in self._data.children]
        for row in rows:
            row.tag = row.tag.rstrip(b"/>") + b"/>"
        frame = Node(self._tree.root.name, self._tree.root.tag, {}, [], self._tree.root.close)
        for item in self._tree.root.items:
            if item is self._data:
                item = Node(item.name, item.tag, item.attributes, rows, item.close)
            frame.items.append(item)
        found = read_sheet(Tree(b"", frame, b"").to_bytes(), [], {})
        return ruler_of(found, self._shift, measure(self._info.normal_font))

    def _shift_sheet(self, root: Node) -> None:
        columns, shift = root.find("cols"), self._shift
        styled = has_styled_columns(columns)
        change_formulas(self._data, self._change_here, shift)
        shift_cells(self._data, shift, styled)
        if shift.by_columns and columns is not None and shift_columns_look(columns, shift):
            root.remove(columns)
        had_filter = root.find("autoFilter") is not None
        shift_parts(root, shift, self._sheet.name)
        self._loses_filter = had_filter and root.find("autoFilter") is None
        for part in root.children:
            if part.local in ("controls", "AlternateContent"):
                change_sheet_formulas(part, self._change_here)

    def _shift_tables(self) -> None:
        fixed = [keeps_first_row(table, self._shift) for table in self._tables]
        for table in self._tables:
            shift_table(table, self._shift)
            if table.is_gone:
                self._lost[table.name] = None
            elif table.lost:
                self._lost[table.name] = table.lost
        for table, only_fixed in zip(self._tables, fixed, strict=True):
            if table.is_gone:
                continue
            for node in table.formulas():
                if (new := self._change(node.text, self._sheet.name, only_fixed)) != node.text:
                    node.text = new
            put_tree(self._package, table.part, table.tree)

    def _forget_table(self, root: Node, table: TablePart) -> None:
        """Quita la tabla del archivo y de la lista de la hoja."""
        relations = read_relations(self._package, self._sheet.part)
        name = next(key for key, item in relations.items() if item.target == table.part)
        holder = root.find("tableParts")
        for item in holder.children:
            if name in item.attributes.values():
                holder.remove(item)
        if is_left_empty(holder):
            root.remove(holder)
        remove_part(self._package, self._sheet.part, table.part)

    def _shift_notes(self) -> None:
        for part in related(self._package, self._sheet.part, "comments"):
            tree = tree_of(self._package, part)
            holder = tree.root.find("commentList")
            for note in holder.children:
                moved = self._shift.area(Area.parse(note.get("ref")))
                if moved is None:
                    holder.remove(note)
                else:
                    note.set("ref", str(moved))
            put_tree(self._package, part, tree)
            if not holder.children:
                remove_part(self._package, self._sheet.part, part)

    def _change_names(self) -> None:
        part = workbook_part(self._package)
        tree = tree_of(self._package, part)
        holder = tree.root.find("definedNames")
        if holder is None:
            return
        for name in holder.children:
            is_own = name.get("localSheetId") == str(self._index)
            if self._loses_filter and is_own and name.get("name") == _FILTER_NAME:
                holder.remove(name)
            elif (moved := self._change(name.text, None, only_fixed=True)) != name.text:
                name.text = moved
        if not holder.children:
            tree.root.remove(holder)
        put_tree(self._package, part, tree)
