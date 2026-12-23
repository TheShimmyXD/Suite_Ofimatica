"""Lleva un libro entero a otro con unas celdas cortadas de un sitio y pegadas en otro."""

from __future__ import annotations

from domain.formulas.cutting import Cut, cut_formula
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from services.ooxml.package import Package
from services.ooxml.recalculation import ask_to_recalculate
from services.ooxml.structure.cut_cells import (
    Bands,
    blank_cell,
    has_whole_columns,
    has_whole_rows,
    number_cells,
    put_cells,
    put_rows,
    split_shared,
    take_cells,
    take_rows,
)
from services.ooxml.structure.cut_parts import Carried, areas_with, cut_sheet_parts, put_parts
from services.ooxml.structure.drawings import move_notes
from services.ooxml.structure.formulas import change_drawings, mentions
from services.ooxml.structure.parts import (
    check_parts,
    put_tree,
    related,
    remove_part,
    table_parts,
    tree_of,
)
from services.ooxml.structure.sheet_cells import Spot, blocks_in, change_formulas
from services.ooxml.structure.tables import TablePart, change_table_formulas
from services.ooxml.workbook_reader import read_workbook_info, workbook_part
from services.ooxml.xml_tree import Node


def cut_package(package: Package, index: int, source: Area, to: int, corner: Spot) -> Package:
    """
    El libro con las celdas de source, de la hoja index, en la hoja to desde corner. El de entrada
    no cambia. EditError si Excel no lo deja, o si va con algo que todavía no se sabe mover.
    """
    return _Cutting(Package(dict(package.parts)), index, source, to, corner).run()


class _Cutting:
    def __init__(self, package: Package, index: int, source: Area, to: int, corner: Spot) -> None:
        self._package = package
        self._info = read_workbook_info(package)
        self._from, self._to = self._info.sheets[index], self._info.sheets[to]
        for sheet in {index: self._from, to: self._to}.values():
            check_parts(package, sheet)
        self._cut = Cut(source, self._from.name, *corner, self._to.name)
        self._trees = {sheet.part: tree_of(package, sheet.part) for sheet in (self._from, self._to)}
        self._source = self._trees[self._from.part].root
        self._target = self._trees[self._to.part].root
        if self._source.prefix != self._target.prefix:
            raise EditError("Las dos hojas están escritas de otra manera: no se puede cortar.")

    def run(self) -> Package:
        package, cut = self._package, self._cut
        sources, targets = self._source.find("sheetData"), self._target.find("sheetData")
        self._check_arrays(sources, targets)
        self._move_tables()
        for data in {id(sources): sources, id(targets): targets}.values():
            number_cells(data)
        split_shared(sources, cut.source)
        split_shared(targets, cut.target)
        cells = self._taken_cells(sources, targets)
        carried = self._change_sheets()
        if has_whole_rows(cut.source):
            rows = take_rows(sources, cut.source.top, cut.source.bottom)
            take_rows(targets, cut.target.top, cut.target.bottom)
            put_rows(targets, {number + cut.rows: row for number, row in rows.items()})
        put_cells(targets, cells)
        if not cut.is_same_sheet:
            put_parts(self._target, carried, cut.columns)
        self._move_notes()
        for part, tree in self._trees.items():
            put_tree(package, part, tree)
        change_drawings(package, self._info, self._change)
        self._change_names()
        ask_to_recalculate(package)
        return package

    def _change(self, text: str, home: str | None) -> str:
        return cut_formula(text, self._cut, home)

    def _check_arrays(self, sources: Node, targets: Node) -> None:
        for data, box in ((sources, self._cut.source), (targets, self._cut.target)):
            for block in blocks_in(data):
                if block.overlaps(box) and not box.contains(block):
                    raise EditError(f"No se puede cambiar una parte de la matriz {block}.")

    def _taken_cells(self, sources: Node, targets: Node) -> dict[Spot, Node]:
        """Saca lo cortado y lo tapado, y da lo cortado ya con su fórmula y su sitio nuevo."""
        cut = self._cut
        old, new = Bands(self._source), Bands(self._target)
        taken = take_cells(sources, cut.source)
        take_cells(targets, cut.target)
        found = {}
        for (row, column), cell in taken.items():
            formula = cell.find("f")
            if formula is not None:
                text = cut_formula(formula.text, cut, cut.sheet, is_cut=True)
                if text != formula.text:
                    formula.text = text
                if reference := formula.get("ref"):
                    formula.set("ref", str(cut.moved(Area.parse(reference))))
            found[row + cut.rows, column + cut.columns] = cell
        if has_whole_rows(cut.source) or has_whole_columns(cut.source):
            return found
        # Una celda vacía también lleva el estilo que le daban su fila o su columna.
        last = max(old.last_row, new.last_row - cut.rows)
        box = Area(cut.source.top, cut.source.left, min(cut.source.bottom, last), cut.source.right)
        spots = {(row + cut.rows, column + cut.columns) for row, column in old.spots(box)}
        for spot in (spots | {*new.spots(cut.moved(box))}) - found.keys():
            style = old.style(spot[0] - cut.rows, spot[1] - cut.columns)
            if style != new.style(*spot):
                found[spot] = blank_cell(targets.prefix, spot, style)
        return found

    def _change_sheets(self) -> Carried:
        """Las fórmulas de todas las hojas y lo que va con las celdas."""
        cut, carried = self._cut, Carried()
        rules = areas_with(self._source, "conditionalFormatting")
        checked = areas_with(self._source, "dataValidation")
        for sheet in self._info.sheets:
            if not sheet.has_cells:
                continue

            def change(text: str, home: str = sheet.name) -> str:
                return self._change(text, home)

            tree = self._trees.get(sheet.part)
            data = self._package.parts[sheet.part].data
            if tree is None and mentions(data, cut.sheet, [cut.target_sheet]):
                tree = self._trees[sheet.part] = tree_of(self._package, sheet.part)
            if tree is not None:
                cells = tree.root.find("sheetData")
                if cells is not None:
                    change_formulas(cells, change)
                found = cut_sheet_parts(tree.root, cut, sheet.name, change, rules, checked)
                if sheet is self._from:
                    carried = found
            for table in table_parts(self._package, sheet.part):
                change_table_formulas(table, change)
                put_tree(self._package, table.part, table.tree)
        return carried

    def _move_tables(self) -> None:
        """Una tabla cortada entera va con sus celdas; su encabezado y sus totales no se parten."""
        cut, package = self._cut, self._package
        for table in table_parts(package, self._from.part):
            if not cut.source.contains(table.area):
                _check_table(table, cut.source)
            elif not cut.is_same_sheet:
                raise EditError("Una tabla entera todavía no se puede cortar a otra hoja.")
        for table in table_parts(package, self._to.part):
            if not (cut.is_same_sheet and cut.source.contains(table.area)):
                _check_table(table, cut.target)
                continue
            for node in table.root.walk():
                if node.get("ref"):
                    node.set("ref", str(cut.moved(Area.parse(node.get("ref")))))
            put_tree(package, table.part, table.tree)

    def _move_notes(self) -> None:
        cut, package = self._cut, self._package
        for sheet in {self._from.part: self._from, self._to.part: self._to}.values():
            on_source, on_target = sheet is self._from, sheet is self._to

            def place(
                row: int, column: int, on_source: bool = on_source, on_target: bool = on_target
            ) -> Spot | None:
                here = Area(row, column, row, column)
                if on_source and cut.source.contains(here):
                    if not cut.is_same_sheet:
                        raise EditError("Una nota todavía no se puede cortar a otra hoja.")
                    return row + cut.rows, column + cut.columns
                return None if on_target and cut.target.contains(here) else (row, column)

            for part in related(package, sheet.part, "comments"):
                tree = tree_of(package, part)
                holder = tree.root.find("commentList")
                for note in holder.children:
                    area = Area.parse(note.get("ref"))
                    new = place(area.top, area.left)
                    if new is None:
                        holder.remove(note)
                    else:
                        note.set("ref", str(Area(*new, *new)))
                put_tree(package, part, tree)
                if not holder.children:
                    remove_part(package, sheet.part, part)
            for part in related(package, sheet.part, "vmlDrawing"):
                tree = tree_of(package, part)
                move_notes(tree.root, place)
                put_tree(package, part, tree)

    def _change_names(self) -> None:
        part = workbook_part(self._package)
        tree = tree_of(self._package, part)
        holder = tree.root.find("definedNames")
        for name in holder.children if holder is not None else ():
            if (new := self._change(name.text, None)) != name.text:
                name.text = new
        put_tree(self._package, part, tree)


def _check_table(table: TablePart, box: Area) -> None:
    area, body = table.area, table.body
    if area.overlaps(box) and not (
        body.contains(meeting := _meeting(area, box)) and meeting != area
    ):
        raise EditError(
            f"Ahí está el encabezado o la fila de totales de {table.name}: para moverla, corta la "
            "tabla entera."
        )


def _meeting(first: Area, second: Area) -> Area:
    return Area(
        max(first.top, second.top),
        max(first.left, second.left),
        min(first.bottom, second.bottom),
        min(first.right, second.right),
    )
