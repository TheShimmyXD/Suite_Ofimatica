"""Casos de uso con libros. Las puertas de entrada solo conocen lo que hay aquí."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from app.calculation import Calculation, array_areas, load_calculation
from app.moved_cells import check_moves
from domain.formulas.inspection import linked_books_in
from domain.sheets.cells import Cell, Formula, RowFormat, Sheet, Value
from domain.sheets.display import default_row_pixels, height_pixels, pixels_height
from domain.sheets.drawings import Drawing
from domain.sheets.editing import (
    EditError,
    blocks_of,
    own_formula,
    rejoin_groups,
    set_cell,
    shared_group,
)
from domain.sheets.fonts import measure
from domain.sheets.formatting import (
    FormatChange,
    Styles,
    find_number_format,
    grown_over_merged,
    reformatted,
)
from domain.sheets.history import Cells, Change, Heights, Snapshot
from domain.sheets.merging import Merge, planned_merge
from domain.sheets.references import Area
from domain.sheets.row_height import border_pixels, fits_itself, fitted_height, refits_row
from domain.sheets.styles import CellStyle
from domain.sheets.workbook import WorkbookInfo
from services.files.workbook_files import (
    WorkbookFileError,
    read_workbook,
    replace_workbook,
    write_new_workbook,
)
from services.formulas.engine import FormulaEngineError
from services.formulas.syntax import FormulaSyntaxError, check_syntax
from services.ooxml.core_properties import write_saved_at
from services.ooxml.drawing_reader import read_drawings
from services.ooxml.package import Package, PackageError
from services.ooxml.recalculation import (
    drop_calculation_chain,
    has_formulas,
    request_recalculation,
)
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.sheet_writer import patch_sheet
from services.ooxml.styles_reader import BUILTIN_FORMATS
from services.ooxml.styles_writer import AddedFormat, add_cell_formats
from services.ooxml.workbook_reader import (
    read_shared_strings,
    read_tables,
    read_workbook_info,
    styles_part,
)

__all__ = ["EditError", "OpenWorkbook", "WorkbookFileError", "copy_workbook", "open_workbook"]


class OpenWorkbook:
    """Un libro abierto. Cada hoja se lee la primera vez que se pide."""

    def __init__(self, package: Package, path: Path) -> None:
        self._package = package
        self.path = path
        # El respaldo guarda el libro como estaba al abrirlo, no como quedó en cada guardado.
        self._backed_up = False
        self._strings: list[str] | None = None
        self._sheets: dict[int, Sheet] = {}
        self._drawings: dict[int, tuple[Drawing, ...]] = {}
        # Por hoja, las celdas que ya no están como en el paquete, con lo que él tiene.
        self._saved: dict[int, Cells] = {}
        # Lo mismo con las filas que cambiaron de alto.
        self._saved_heights: dict[int, dict[int, float | None]] = {}
        # Y con las hojas que cambiaron de combinadas.
        self._saved_merged: dict[int, tuple[Area, ...]] = {}
        # Estilos agregados: su posición, por el que los originó y cómo se ven; y al revés.
        self._styles: dict[tuple[int, CellStyle], int] = {}
        self._origins: dict[int, int] = {}
        self._unsaved_styles: list[AddedFormat] = []
        # El motor carga el libro como se abrió, y después recibe las celdas editadas.
        self._opened = package
        self._calculation: Calculation | None = None
        self._unsent: set[tuple[int, int, int]] = set()
        # Por hoja, las fórmulas recalculadas desde que se guardó, y con qué fecha.
        self._recalculated: dict[int, set[tuple[int, int]]] = {}
        self._calculated_at: datetime | None = None
        self.info: WorkbookInfo = read_workbook_info(package)

    def sheet(self, index: int) -> Sheet:
        """Hoja por su posición entre las pestañas, desde 0. Una de gráfico sale vacía."""
        if index not in self._sheets:
            self._sheets[index] = self._read(index, self._package)
        return self._sheets[index]

    def _read(self, index: int, package: Package) -> Sheet:
        info = self.info.sheets[index]
        if not info.has_cells:
            return Sheet()
        part = package.parts.get(info.part)
        try:
            if part is None:
                raise PackageError("falta el contenido de una hoja")
            if self._strings is None:
                self._strings = read_shared_strings(package)
            sheet = read_sheet(part.data, self._strings)
            sheet.tables = read_tables(package, info.part)
            return sheet
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc

    def drawings(self, index: int) -> tuple[Drawing, ...]:
        """Lo que va encima de las celdas de una hoja. Solo se ve: editar no lo cambia."""
        info = self.info.sheets[index]
        if index not in self._drawings:
            try:
                found = read_drawings(self._package, info.part) if info.has_cells else ()
            except PackageError as exc:
                raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc
            self._drawings[index] = found
        return self._drawings[index]

    def part(self, name: str) -> bytes | None:
        """El contenido de una parte del archivo, como está guardada."""
        part = self._package.parts.get(name)
        return part.data if part else None

    def set_cell(self, index: int, row: int, column: int, content: Value | Formula) -> None:
        """Edita una celda en memoria; EditError si no se puede. None borra su contenido."""
        self.change_cells(index, {(row, column): (content, None)})

    def change_cells(
        self, index: int, contents: Mapping[tuple[int, int], tuple[Value | Formula, int | None]]
    ) -> Change:
        """
        Edita varias celdas de una hoja, todas o ninguna. Cada una con su estilo; None conserva
        el que tenía.
        """
        before = self._write_cells(index, contents)
        after = {spot: self.sheet(index).cell(*spot) for spot in before}
        return self._made(index, before, after, self._fit_rows(index, before))

    def _write_cells(
        self, index: int, contents: Mapping[tuple[int, int], tuple[Value | Formula, int | None]]
    ) -> Cells:
        """Escribe las celdas, todas o ninguna, y devuelve cómo estaban las que cambiaron."""
        self._check_has_cells(index)
        sheet, before = self.sheet(index), {}
        blocks = blocks_of(sheet)
        try:
            for (row, column), (content, style) in contents.items():
                if isinstance(content, Formula) and content.text.strip():
                    self._check_formula(content.text)
                old = sheet.cell(row, column)
                independent = _independent(sheet, row, column)
                olds = {**shared_group(sheet, row, column), (row, column): old}
                if set_cell(sheet, row, column, content, style, blocks):
                    before[row, column] = independent
                    self._track(index, olds)
                    self._unsent.add((index, row, column))
        except EditError:
            self.put_back(index, Snapshot(before))
            raise
        return before

    def _made(self, index: int, before: Cells, after: Cells, heights: Heights) -> Change:
        """El cambio, con los altos que tenían las filas que cambiaron."""
        new = {row: _height(self.sheet(index), row) for row in heights}
        return Change(index, Snapshot(before, heights), Snapshot(after, new))

    def _check_has_cells(self, index: int) -> None:
        if not self.info.sheets[index].has_cells:
            raise EditError("Una hoja de gráfico no tiene celdas.")

    def format_cells(self, index: int, area: Area, change: FormatChange) -> Change:
        """
        Cambia el formato de un rango, con las combinadas que toque enteras. EditError si algo
        del cambio no es válido. El contenido no se toca.
        """
        self._check_has_cells(index)
        change.check()
        if styles_part(self._package) is None:
            raise EditError("El libro no guarda formatos y no se le pueden poner.")
        sheet, old_styles, number = self.sheet(index), self.info.styles, None
        if change.number_format is not None:
            own = self.info.number_formats
            number = find_number_format(change.number_format, own, BUILTIN_FORMATS)
            if not number.is_builtin:
                formats = {**own, number.number: number.code}
                self.info = replace(self.info, number_formats=formats)

        def style_at(row: int, column: int) -> CellStyle:
            return old_styles[sheet.style_at(row, column)]

        found = reformatted(grown_over_merged(sheet, area), style_at, change, number)
        rows = {row + step for row, _ in found for step in (-1, 0, 1)} - {0}
        borders = {row: border_pixels(sheet, row, old_styles) for row in rows}
        before, after = self._restyle(index, found)
        heights = {}
        if change.font is not None or change.size is not None or change.wrap is not None:
            heights = self._refit(index, sorted({row for row, _ in found}))
        elif change.borders is not None:
            heights = self._shift_rows(index, borders)
        return self._made(index, before, after, heights)

    def merge_cells(self, index: int, area: Area, kind: Merge) -> Change:
        """
        Combina o separa un rango como los botones de Excel. EditError si toca una tabla o una
        matriz, o si una fórmula usa la celda cuyo contenido pasa a la esquina.
        """
        self._check_has_cells(index)
        sheet, styles = self.sheet(index), self.info.styles

        def style_at(row: int, column: int) -> CellStyle:
            return styles[sheet.style_at(row, column)]

        plan = planned_merge(sheet, area, kind, style_at)
        if plan.moves:
            names = {i: info.name for i, info in enumerate(self.info.sheets) if info.has_cells}
            check_moves({i: self.sheet(i) for i in names}, names, index, plan.moves)
        area, old_merged = plan.area, tuple(sheet.merged)
        rows = {*range(max(area.top - 1, 1), area.bottom + 2)} - plan.refit
        borders = {row: border_pixels(sheet, row, styles) for row in rows if plan.styles}
        contents = {spot: (None, None) for spot in [*plan.cleared, *plan.moves]}
        for old, new in plan.moves.items():
            contents[new] = (own_formula(sheet, *old) or sheet.cell(*old).value, None)
        # Sin combinadas mientras se escribe: dentro de una no se puede.
        self._set_merged(index, plan.merged[: len(plan.merged) - len(plan.new)])
        try:
            before = self._write_cells(index, contents)
        except EditError:
            self._set_merged(index, old_merged)
            raise
        for old, new in plan.moves.items():
            # Una fórmula que la suite no calcula sigue con el último resultado de Excel.
            value = before[old].value
            sheet.rows[new[0]][new[1]] = replace(sheet.cell(*new), value=value)
        old_cells, _ = self._restyle(index, plan.styles)
        before = {**old_cells, **before}
        self._set_merged(index, plan.merged)
        after = {spot: _independent(sheet, *spot) for spot in before}
        heights = self._refit(index, sorted(plan.refit), plan.new)
        heights = {**heights, **self._shift_rows(index, borders)}
        made = self._made(index, before, after, heights)
        return replace(
            made,
            before=replace(made.before, merged=old_merged),
            after=replace(made.after, merged=tuple(plan.merged)),
            area=area,
        )

    def _set_merged(self, index: int, merged: Sequence[Area]) -> None:
        sheet = self.sheet(index)
        saved = self._saved_merged.setdefault(index, tuple(sheet.merged))
        sheet.merged = list(merged)
        if set(saved) == set(merged):
            del self._saved_merged[index]

    def _restyle(self, index: int, found: Styles) -> tuple[Cells, Cells]:
        """Pone esos estilos sin tocar el contenido. Devuelve las celdas de antes y de ahora."""
        sheet, before, after = self.sheet(index), {}, {}
        for (row, column), style in found.items():
            spot, old = (row, column), sheet.cell(row, column)
            before[spot] = _independent(sheet, row, column)
            position = self._add_style(sheet.style_at(row, column), style)
            new = replace(old or Cell(), style=position)
            sheet.rows.setdefault(row, {})[column] = new
            after[spot] = replace(before[spot] or Cell(), style=position)
            self._track(index, {spot: old})
        return before, after

    def _shift_rows(self, index: int, borders: Mapping[int, int]) -> Heights:
        """Suma o quita a cada fila lo que cambiaron sus bordes gruesos. borders es lo de antes."""
        sheet, old = self.sheet(index), {}
        default = default_row_pixels(sheet, measure(self.info.normal_font))
        for row, pixels in borders.items():
            step = border_pixels(sheet, row, self.info.styles) - pixels
            if step and fits_itself(sheet.row_formats.get(row)):
                old[row] = now = _height(sheet, row)
                new = (default if now is None else height_pixels(now)) + step
                self._set_height(index, row, None if new == default else pixels_height(new))
        return old

    def _fit_rows(self, index: int, cells: Cells) -> Heights:
        """
        Ajusta a su texto las filas de las celdas editadas, como Excel. Devuelve el alto que
        tenían las que cambiaron.
        """
        return self._refit(index, self._fitting_rows(self.sheet(index), cells))

    def _refit(self, index: int, rows: list[int], skipped: Sequence[Area] = ()) -> Heights:
        sheet, styles, old = self.sheet(index), self.info.styles, {}
        for row in rows:
            if not fits_itself(sheet.row_formats.get(row)):
                continue
            height = fitted_height(sheet, row, styles, measure(self.info.normal_font), skipped)
            if height != _height(sheet, row):
                old[row] = _height(sheet, row)
                self._set_height(index, row, height)
        return old

    def _fitting_rows(self, sheet: Sheet, cells: Cells) -> list[int]:
        """Las filas de esas celdas a las que Excel les mediría el alto otra vez."""
        styles = self.info.styles
        rows = {
            row
            for row, column in cells
            if refits_row(sheet.cell(row, column), styles[sheet.style_at(row, column)])
        }
        return sorted(row for row in rows if fits_itself(sheet.row_formats.get(row)))

    def _set_height(self, index: int, row: int, height: float | None) -> None:
        sheet, saved = self.sheet(index), self._saved_heights.setdefault(index, {})
        saved.setdefault(row, _height(sheet, row))
        new = replace(sheet.row_formats.pop(row, RowFormat()), height=height)
        if new != RowFormat():
            sheet.row_formats[row] = new
        if saved[row] == height:
            del saved[row]
        if not saved:
            del self._saved_heights[index]

    def put_back(self, index: int, snapshot: Snapshot) -> None:
        """Deja esas celdas y esas filas tal cual, para deshacer o rehacer. None quita la celda."""
        sheet, cells = self.sheet(index), snapshot.cells
        if snapshot.merged is not None:
            self._set_merged(index, snapshot.merged)
        for row, height in snapshot.heights.items():
            self._set_height(index, row, height)
        olds = {spot: sheet.cell(*spot) for spot in cells}
        for (row, column), cell in cells.items():
            now = _independent(sheet, row, column)
            if _has_same_content(now, cell):
                # Solo cambió el formato: la fórmula sigue en su grupo y con su resultado de hoy.
                cell = cell and replace(sheet.cell(row, column) or cell, style=cell.style)
            else:
                self._unsent.add((index, row, column))
            if cell is None:
                sheet.rows.get(row, {}).pop(column, None)
            else:
                sheet.rows.setdefault(row, {})[column] = cell
        self._track(index, olds)
        if index in self._saved:
            rejoin_groups(sheet, self._saved[index])
            self._track(index, {})

    def _track(self, index: int, olds: Cells) -> None:
        """
        Anota lo que ya no está como en el paquete, y olvida lo que volvió a estarlo. Sin olds
        revisa todo lo anotado.
        """
        saved, sheet = self._saved.setdefault(index, {}), self.sheet(index)
        for spot, old in olds.items():
            saved.setdefault(spot, old)
        for spot in list(olds or saved):
            if _is_same(saved[spot], sheet.cell(*spot)):
                del saved[spot]
        if not saved:
            del self._saved[index]

    def style_with_format(self, style: int, number_format: int) -> int:
        """Posición de un estilo igual a ese, con otro formato de número de fábrica."""
        # El libro puede haber redefinido ese número.
        own = self.info.number_formats.get(number_format)
        new = replace(
            self.info.styles[style],
            number_format_id=number_format,
            number_format=own or BUILTIN_FORMATS.get(number_format, "General"),
            number_format_is_builtin=own is None,
        )
        return self._add_style(style, new)

    def style_with_wrap(self, style: int) -> int:
        """Posición de un estilo igual a ese, con ajuste de texto."""
        old = self.info.styles[style]
        return self._add_style(style, replace(old, alignment=replace(old.alignment, wrap=True)))

    def _add_style(self, base: int, style: CellStyle) -> int:
        """
        El que ya se ve así, o uno nuevo. Sin parte de estilos queda el que había. Se cuenta
        desde el que traía el libro: poner y quitar negrita vuelve a él.
        """
        base = self._origins.get(base, base)
        if style == self.info.styles[base] or styles_part(self._package) is None:
            return base
        if (base, style) in self._styles:
            return self._styles[base, style]
        position = len(self.info.styles)
        self._unsaved_styles.append(AddedFormat(base, self.info.styles[base], style))
        self.info = replace(self.info, styles=(*self.info.styles, style))
        self._styles[base, style] = position
        self._origins[position] = base
        return position

    def _check_formula(self, text: str) -> None:
        """EditError si, con esa fórmula guardada, Excel no abriría el libro."""
        try:
            check_syntax(text)
        except FormulaSyntaxError as exc:
            raise EditError(str(exc)) from exc
        if any(not 1 <= number <= self.info.linked_books for number in linked_books_in(text)):
            raise EditError("La fórmula usa un libro enlazado que este libro no tiene.")

    def load_formulas(self) -> Calculation:
        """El motor de fórmulas con las ediciones puestas. La primera vez lee todas las hojas."""
        try:
            if self._calculation is None:
                self._calculation = self._start_calculation()
            for index, row, column in self._unsent:
                cell = self._sheets[index].cell(row, column) or Cell()
                self._calculation.edit(index, row, column, cell)
        except (FormulaEngineError, PackageError) as exc:
            raise WorkbookFileError(f"No se pudo calcular {self.path.name}: {exc}.") from exc
        self._unsent.clear()
        return self._calculation

    def recalculate(self, now: datetime | None = None) -> dict[int, set[tuple[int, int]]]:
        """
        Recalcula lo que depende de las celdas editadas y de la fecha, que si no se da es la de
        ahora. Devuelve qué fórmulas cambiaron. Al abrir, pone al día las de TODAY.
        """
        calculation, now = self.load_formulas(), now or datetime.now()
        try:
            changed = calculation.recalculate(self._sheets, now)
        except FormulaEngineError as exc:
            raise WorkbookFileError(f"No se pudo calcular {self.path.name}: {exc}.") from exc
        self._calculated_at = now
        for index, spots in changed.items():
            self._recalculated.setdefault(index, set()).update(spots)
        return changed

    def why_not_calculated(self, index: int, row: int, column: int) -> str | None:
        """Por qué el resultado de una fórmula no es de la suite; None si lo es."""
        if self._calculation is None:
            return None
        if (index, (row, column)) in self._calculation.circular:
            return "La fórmula depende de sí misma: conserva el valor que tenía."
        reason = self._calculation.kept.get(index, {}).get((row, column))
        return reason and f"La suite no la calcula ({reason}): muestra el último valor guardado."

    def _start_calculation(self) -> Calculation:
        edited = {index for index, _, _ in self._unsent}
        sheets = {
            i: self._read(i, self._opened) if i in edited else self.sheet(i)
            for i, info in enumerate(self.info.sheets)
            if info.has_cells
        }
        return load_calculation(self._opened, self.info.sheets, sheets, self.info.saved_at)

    @property
    def has_changes(self) -> bool:
        return bool(self._saved or self._saved_heights or self._saved_merged)

    def save(self) -> None:
        """Guarda sobre el mismo archivo, con respaldo. Sin ediciones no toca el disco."""
        if not self.has_changes:
            return
        package = self._patched(self.path)
        replace_workbook(self.path, self._package, package, backup=not self._backed_up)
        self._backed_up = True
        self._mark_saved(package)

    def save_as(self, target: Path) -> None:
        """Guarda en un archivo nuevo, y el libro abierto pasa a ser ese."""
        package = self._patched(target)
        write_new_workbook(package, target)
        self.path = target
        self._backed_up = False
        self._mark_saved(package)

    def _mark_saved(self, package: Package) -> None:
        self._package = package
        self._saved.clear()
        self._saved_heights.clear()
        self._saved_merged.clear()
        self._unsaved_styles.clear()
        self._recalculated.clear()

    def _patched(self, target: Path) -> Package:
        """El paquete con las ediciones puestas. El que está abierto no cambia."""
        try:
            return self._apply_changes()
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo guardar {target.name}: {exc}.") from exc

    def _apply_changes(self) -> Package:
        package = Package(dict(self._package.parts))
        moved = edited = False
        touched = {*self._saved, *self._saved_heights, *self._saved_merged, *self._recalculated}
        for index in sorted(touched):
            saved = self._saved.get(index, {})
            name, sheet = self.info.sheets[index].part, self._sheets[index]
            part = package.parts[name]
            # Una celda que se quitó queda vacía: el archivo aún la tiene.
            cells = {spot: sheet.cell(*spot) or Cell(style=sheet.style_at(*spot)) for spot in saved}
            restyled = {
                s: cells.pop(s) for s, old in saved.items() if _has_same_content(old, cells[s])
            }
            # También las que siguen igual de altas: Excel puede medir el texto nuevo distinto.
            rows = {*self._fitting_rows(sheet, cells), *self._saved_heights.get(index, {})}
            heights = {row: _height(sheet, row) for row in sorted(rows)}
            merged = sheet.merged if index in self._saved_merged else None
            data = patch_sheet(part.data, cells, heights, self._results(index), restyled, merged)
            package.parts[name] = replace(part, data=data)
            edited |= bool(cells)
            moved |= any(_has_formula(saved[spot]) != _has_formula(cells[spot]) for spot in cells)
        if self._unsaved_styles and (name := styles_part(package)):
            part = package.parts[name]
            data = add_cell_formats(part.data, self._unsaved_styles)
            package.parts[name] = replace(part, data=data)
        if moved:
            drop_calculation_chain(package)
        if edited and has_formulas(package):
            request_recalculation(package)
        if self._calculated_at is not None:
            write_saved_at(package, self._calculated_at)
        return package

    def _results(self, index: int) -> Cells:
        """
        Las celdas recalculadas de una hoja que aún tienen un resultado: al deshacer, donde hubo
        una fórmula vuelve a haber lo que alguien escribió.
        """
        spots = self._recalculated.get(index)
        if not spots:
            return {}
        sheet, found = self._sheets[index], {}
        arrays = array_areas(sheet)
        for spot in spots:
            cell = sheet.cell(*spot)
            if cell is None:
                continue
            if cell.formula or any(area.overlaps(Area(*spot, *spot)) for area in arrays):
                found[spot] = cell
        return found


def _height(sheet: Sheet, row: int) -> float | None:
    return sheet.row_formats.get(row, RowFormat()).height


def _has_formula(cell: Cell | None) -> bool:
    return cell is not None and cell.formula is not None


def _independent(sheet: Sheet, row: int, column: int) -> Cell | None:
    """La celda con su propia fórmula: deshacer no puede contar con que su grupo siga ahí."""
    cell = sheet.cell(row, column)
    return cell and replace(cell, formula=own_formula(sheet, row, column))


def _has_same_content(old: Cell | None, new: Cell | None) -> bool:
    """Si solo pueden diferir en el estilo. El resultado de una fórmula no cuenta."""
    return _is_same(replace(old or Cell(), style=0), replace(new or Cell(), style=0))


def _is_same(old: Cell | None, new: Cell | None) -> bool:
    """Si no hay nada editado entre las dos. El resultado de una fórmula no es una edición."""
    if old is None or new is None:
        return old is new
    if old.formula is not None:
        return (old.formula, old.style) == (new.formula, new.style)
    return old == new and type(old.value) is type(new.value)


def open_workbook(path: Path) -> OpenWorkbook:
    package = read_workbook(path)
    try:
        return OpenWorkbook(package, path)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc


def copy_workbook(source: Path, target: Path) -> int:
    """Abre un libro y lo guarda sin cambios en un archivo nuevo. Devuelve cuántas partes tiene."""
    package = read_workbook(source)
    write_new_workbook(package, target)
    return len(package.parts)
