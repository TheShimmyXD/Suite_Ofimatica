"""El contenido de un libro abierto: lo que trae su archivo y lo que se ha editado encima."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace

from domain.conditional.rules import LookChange, SheetRules
from domain.formulas.inspection import linked_books_in
from domain.sheets.cells import (
    Cell,
    ColumnFormat,
    Formula,
    RowFormat,
    Sheet,
    Table,
    TextRun,
    Value,
)
from domain.sheets.display import (
    default_column_pixels,
    default_row_pixels,
    height_pixels,
    pixels_height,
)
from domain.sheets.drawings import Drawing
from domain.sheets.editing import (
    EditError,
    blocks_of,
    own_formula,
    rejoin_groups,
    set_cell,
    shared_group,
    split_group,
)
from domain.sheets.fonts import measure
from domain.sheets.formatting import Styles
from domain.sheets.history import Cells, Change, Heights, Snapshot
from domain.sheets.lines import LineDefaults, LineState, defaults_of, pixels_width
from domain.sheets.references import Area
from domain.sheets.row_height import border_pixels, fits_itself, fitted_height, refits_row
from domain.sheets.styles import CellStyle
from domain.sheets.workbook import WorkbookInfo
from services.files.workbook_files import WorkbookFileError
from services.formulas.syntax import FormulaSyntaxError, check_syntax
from services.ooxml.conditional_reader import read_looks, read_rules
from services.ooxml.drawing_reader import read_drawings
from services.ooxml.line_writer import NewLines
from services.ooxml.package import Package, PackageError
from services.ooxml.relations import parse_part
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.sheet_tail import put_extras
from services.ooxml.styles_reader import BUILTIN_FORMATS
from services.ooxml.styles_writer import AddedFormat
from services.ooxml.workbook_reader import (
    read_shared_strings,
    read_tab_color,
    read_tables,
    read_workbook_info,
    styles_part,
)


class BookContent:
    """Un paquete y sus ediciones pendientes. Cada hoja se lee la primera vez que se pide."""

    def __init__(self, package: Package) -> None:
        self.package = package
        self._strings: tuple[list[str], dict[int, tuple[TextRun, ...]]] | None = None
        self.sheets: dict[int, Sheet] = {}
        self._drawings: dict[int, tuple[Drawing, ...]] = {}
        self._rules: dict[int, SheetRules] = {}
        self._rule_looks: tuple[LookChange, ...] | None = None
        # Por hoja, las celdas que ya no están como en el paquete, con lo que él tiene.
        self.saved: dict[int, Cells] = {}
        # Lo mismo con las filas que cambiaron de alto, de estilo o de estar ocultas.
        self.saved_rows: dict[int, dict[int, RowFormat]] = {}
        # Con las columnas enteras, y con lo que la hoja dice de las que no nombra.
        self.saved_lines: dict[int, tuple[tuple[ColumnFormat, ...], LineDefaults]] = {}
        # Y con las hojas que cambiaron de combinadas.
        self.saved_merged: dict[int, tuple[Area, ...]] = {}
        # Estilos agregados: su posición, por el que los originó y cómo se ven; y al revés.
        self._styles: dict[tuple[int, CellStyle], int] = {}
        self._origins: dict[int, int] = {}
        self.unsaved_styles: list[AddedFormat] = []
        # Las celdas editadas que el motor de fórmulas no ha recibido.
        self.unsent: set[tuple[int, int, int]] = set()
        # Las hojas en las que se cambiaron filas o columnas enteras desde que se abrió el libro.
        self.changed_lines: set[int] = set()
        self.info: WorkbookInfo = read_workbook_info(package)

    @property
    def has_changes(self) -> bool:
        return bool(self.saved or self.saved_rows or self.saved_merged or self.saved_lines)

    def mark_saved(self, package: Package) -> None:
        """El paquete ya trae las ediciones."""
        self.package = package
        self.saved.clear()
        self.saved_rows.clear()
        self.saved_lines.clear()
        self.saved_merged.clear()
        self.unsaved_styles.clear()

    def sheet(self, index: int) -> Sheet:
        """Hoja por su posición entre las pestañas, desde 0. Una de gráfico sale vacía."""
        if index not in self.sheets:
            self.sheets[index] = self.read(index, self.package)
        return self.sheets[index]

    def read(self, index: int, package: Package) -> Sheet:
        info = self.info.sheets[index]
        if not info.has_cells:
            return Sheet()
        part = package.parts.get(info.part)
        try:
            if part is None:
                raise PackageError("falta el contenido de una hoja")
            if self._strings is None:
                self._strings = read_shared_strings(package)
            sheet = read_sheet(part.data, *self._strings)
            sheet.tables = read_tables(package, info.part)
            self._measure_columns(sheet)
            return sheet
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc

    def _measure_columns(self, sheet: Sheet) -> None:
        """Una columna con una letra más grande agranda todas las filas de la hoja."""
        fonts = {self.info.styles[number].font for _, _, number in sheet.column_styles()}
        sheet.column_line = max((measure(font).line for font in fonts), default=0)

    def tables(self) -> list[tuple[int, Table]]:
        """Las tablas del libro, cada una con la posición de su hoja."""
        return [
            (index, table)
            for index, info in enumerate(self.info.sheets)
            if info.has_cells
            for table in read_tables(self.package, info.part)
        ]

    def drawings(self, index: int) -> tuple[Drawing, ...]:
        """Lo que va encima de las celdas de una hoja. Solo se ve: editar no lo cambia."""
        info = self.info.sheets[index]
        if index not in self._drawings:
            try:
                found = read_drawings(self.package, info.part) if info.has_cells else ()
            except PackageError as exc:
                raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc
            self._drawings[index] = found
        return self._drawings[index]

    def tab_color(self, index: int) -> str | None:
        """El color de la pestaña de una hoja, en #rrggbb."""
        return self.info.palette.css(read_tab_color(self.package, self.info.sheets[index].part))

    def rules(self, index: int) -> SheetRules:
        """El formato condicional de una hoja. Editar celdas no lo cambia."""
        info = self.info.sheets[index]
        if index not in self._rules:
            try:
                if self._rule_looks is None:
                    styles = styles_part(self.package)
                    self._rule_looks = (
                        read_looks(parse_part(self.package, styles)) if styles else ()
                    )
                self._rules[index] = read_rules(self.package, info.part, self._rule_looks)
            except PackageError as exc:
                raise WorkbookFileError(f"No se pudo leer la hoja {info.name}: {exc}.") from exc
        return self._rules[index]

    def part(self, name: str) -> bytes | None:
        """El contenido de una parte del archivo, como está guardada."""
        part = self.package.parts.get(name)
        return part.data if part else None

    def change_cells(
        self, index: int, contents: Mapping[tuple[int, int], tuple[Value | Formula, int | None]]
    ) -> Change:
        """
        Edita varias celdas de una hoja, todas o ninguna. Cada una con su estilo; None conserva
        el que tenía.
        """
        before = self.write_cells(index, contents)
        after = {spot: self.sheet(index).cell(*spot) for spot in before}
        return self.made(index, before, after, self._fit_rows(index, before))

    def write_cells(
        self, index: int, contents: Mapping[tuple[int, int], tuple[Value | Formula, int | None]]
    ) -> Cells:
        """Escribe las celdas, todas o ninguna, y devuelve cómo estaban las que cambiaron."""
        self.check_has_cells(index)
        sheet, before = self.sheet(index), {}
        blocks = blocks_of(sheet)
        try:
            for (row, column), (content, style) in contents.items():
                if isinstance(content, Formula) and content.text.strip():
                    self.check_formula(content.text)
                old = sheet.cell(row, column)
                own = independent(sheet, row, column)
                olds = {**shared_group(sheet, row, column), (row, column): old}
                if set_cell(sheet, row, column, content, style, blocks):
                    before[row, column] = own
                    self.track(index, olds)
                    self.unsent.add((index, row, column))
        except EditError:
            self.put_back(index, Snapshot(before))
            raise
        return before

    def made(self, index: int, before: Cells, after: Cells, heights: Heights) -> Change:
        """El cambio, con los altos que tenían las filas que cambiaron."""
        new = {row: row_height(self.sheet(index), row) for row in heights}
        return Change(index, Snapshot(before, heights), Snapshot(after, new))

    def check_has_cells(self, index: int) -> None:
        if not self.info.sheets[index].has_cells:
            raise EditError("Una hoja de gráfico no tiene celdas.")

    def change_extras(self, index: int, package: Package) -> None:
        """El paquete ya trae otras reglas, validaciones o enlaces en esa hoja."""
        self.package = package
        self._rules.pop(index, None)

    def set_merged(self, index: int, merged: Sequence[Area]) -> None:
        sheet = self.sheet(index)
        saved = self.saved_merged.setdefault(index, tuple(sheet.merged))
        sheet.merged = list(merged)
        if set(saved) == set(merged):
            del self.saved_merged[index]

    def restyle(self, index: int, found: Styles) -> tuple[Cells, Cells]:
        """Pone esos estilos sin tocar el contenido. Devuelve las celdas de antes y de ahora."""
        sheet, before, after = self.sheet(index), {}, {}
        for (row, column), style in found.items():
            spot, old = (row, column), sheet.cell(row, column)
            before[spot] = independent(sheet, row, column)
            position = self.add_style(sheet.style_at(row, column), style)
            new = replace(old or Cell(), style=position)
            sheet.rows.setdefault(row, {})[column] = new
            after[spot] = replace(before[spot] or Cell(), style=position)
            self.track(index, {spot: old})
        return before, after

    def shift_rows(self, index: int, borders: Mapping[int, int]) -> Heights:
        """Suma o quita a cada fila lo que cambiaron sus bordes gruesos. borders es lo de antes."""
        sheet, old = self.sheet(index), {}
        default = default_row_pixels(sheet, measure(self.info.normal_font))
        for row, pixels in borders.items():
            step = border_pixels(sheet, row, self.info.styles) - pixels
            if step and fits_itself(sheet.row_formats.get(row)):
                old[row] = now = row_height(sheet, row)
                new = (default if now is None else height_pixels(now)) + step
                self._set_height(index, row, None if new == default else pixels_height(new))
        return old

    def _fit_rows(self, index: int, cells: Cells) -> Heights:
        """
        Ajusta a su texto las filas de las celdas editadas, como Excel. Devuelve el alto que
        tenían las que cambiaron.
        """
        return self.refit(index, self.fitting_rows(self.sheet(index), cells))

    def refit(self, index: int, rows: list[int], skipped: Sequence[Area] = ()) -> Heights:
        sheet, styles, old = self.sheet(index), self.info.styles, {}
        for row in rows:
            if not fits_itself(sheet.row_formats.get(row)):
                continue
            height = fitted_height(sheet, row, styles, measure(self.info.normal_font), skipped)
            if height != row_height(sheet, row):
                old[row] = row_height(sheet, row)
                self._set_height(index, row, height)
        return old

    def fit_moved(self, index: int, area: Area) -> None:
        """
        Ajusta las filas de un área a la que llegaron celdas de otro sitio: las que traen un texto
        ajustado o una letra que no es la normal.
        """
        sheet, styles = self.sheet(index), self.info.styles
        cells = {(row, column): cell for row, column, cell in sheet.cells_in(area)}
        rows = {
            row
            for row, column in cells
            if styles[sheet.style_at(row, column)].font != styles[0].font
        }
        self.refit(index, sorted(rows | {*self.fitting_rows(sheet, cells)}))

    def fitting_rows(self, sheet: Sheet, cells: Cells) -> list[int]:
        """Las filas de esas celdas a las que Excel les mediría el alto otra vez."""
        styles = self.info.styles
        rows = {
            row
            for row, column in cells
            if refits_row(sheet.cell(row, column), styles[sheet.style_at(row, column)])
        }
        return sorted(row for row in rows if fits_itself(sheet.row_formats.get(row)))

    def _set_height(self, index: int, row: int, height: float | None) -> None:
        now = self.sheet(index).row_formats.get(row, RowFormat())
        self._set_row(index, row, replace(now, height=height))

    def _set_row(self, index: int, row: int, new: RowFormat) -> None:
        sheet, saved = self.sheet(index), self.saved_rows.setdefault(index, {})
        saved.setdefault(row, sheet.row_formats.pop(row, RowFormat()))
        sheet.row_formats.pop(row, None)
        if new != RowFormat():
            sheet.row_formats[row] = new
        if saved[row] == new:
            del saved[row]
        if not saved:
            del self.saved_rows[index]

    def line_state(self, index: int, rows: Iterable[int] = ()) -> LineState:
        """Cómo están las columnas de la hoja y esas filas."""
        sheet = self.sheet(index)
        found = {row: sheet.row_formats.get(row, RowFormat()) for row in rows}
        return LineState(tuple(sheet.column_formats), defaults_of(sheet), found)

    def set_lines(self, index: int, state: LineState) -> None:
        """Deja así las columnas de la hoja y las filas que trae state."""
        sheet = self.sheet(index)
        now = tuple(sheet.column_formats), defaults_of(sheet)
        saved = self.saved_lines.setdefault(index, now)
        self.changed_lines.add(index)
        sheet.column_formats, defaults = list(state.columns), state.defaults
        sheet.default_row_height = defaults.row_height
        sheet.default_column_width = defaults.column_width
        sheet.rows_fit_font = defaults.rows_fit_font
        sheet.rows_hidden_by_default = defaults.rows_hidden
        self._measure_columns(sheet)
        if saved == (state.columns, defaults):
            del self.saved_lines[index]
        for row, item in state.rows.items():
            self._set_row(index, row, item)

    def new_lines(self, index: int) -> NewLines | None:
        """Lo que hay que escribir de las columnas de una hoja; None si están como en el archivo."""
        if index not in self.saved_lines:
            return None
        sheet, (columns, defaults) = self.sheet(index), self.saved_lines[index]
        font, now = measure(self.info.normal_font), defaults_of(sheet)
        return NewLines(
            None if columns == tuple(sheet.column_formats) else sheet.column_formats,
            None if defaults == now else now,
            pixels_width(default_column_pixels(sheet, font), font),
        )

    def put_back(self, index: int, snapshot: Snapshot) -> None:
        """Deja esas celdas y esas filas tal cual, para deshacer o rehacer. None quita la celda."""
        sheet, cells = self.sheet(index), snapshot.cells
        if snapshot.extras is not None:
            part = self.info.sheets[index].part
            self.change_extras(index, put_extras(self.package, part, snapshot.extras))
        if snapshot.merged is not None:
            self.set_merged(index, snapshot.merged)
        if snapshot.lines is not None:
            self.set_lines(index, snapshot.lines)
        for row, height in snapshot.heights.items():
            self._set_height(index, row, height)
        olds: Cells = {}
        for (row, column), cell in cells.items():
            now = independent(sheet, row, column)
            olds.setdefault((row, column), sheet.cell(row, column))
            if has_same_content(now, cell):
                # Solo cambió el formato: la fórmula sigue en su grupo y con su resultado de hoy,
                # si lo tiene. No lo tiene si se acaba de escribir y no se alcanzó a calcular.
                today = sheet.cell(row, column) or cell
                if cell is not None:
                    value = cell.value if today.value is None else today.value
                    cell = replace(today, style=cell.style, value=value)
            else:
                self.unsent.add((index, row, column))
                # Las que tomaban de ella su fórmula la perderían, y Excel no abriría el libro.
                for spot, old in shared_group(sheet, row, column).items():
                    olds.setdefault(spot, old)
                split_group(sheet, row, column)
            if cell is None:
                sheet.rows.get(row, {}).pop(column, None)
            else:
                sheet.rows.setdefault(row, {})[column] = cell
        self.track(index, olds)
        if index in self.saved:
            rejoin_groups(sheet, self.saved[index])
            self.track(index, {})

    def track(self, index: int, olds: Cells) -> None:
        """
        Anota lo que ya no está como en el paquete, y olvida lo que volvió a estarlo. Sin olds
        revisa todo lo anotado.
        """
        saved, sheet = self.saved.setdefault(index, {}), self.sheet(index)
        for spot, old in olds.items():
            saved.setdefault(spot, old)
        for spot in list(olds or saved):
            if _is_same(saved[spot], sheet.cell(*spot)):
                del saved[spot]
        if not saved:
            del self.saved[index]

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
        return self.add_style(style, new)

    def style_with_wrap(self, style: int) -> int:
        """Posición de un estilo igual a ese, con ajuste de texto."""
        old = self.info.styles[style]
        return self.add_style(style, replace(old, alignment=replace(old.alignment, wrap=True)))

    def style_with_lock(self, style: int, is_locked: bool) -> int:
        """Posición de un estilo igual a ese, bloqueado o libre."""
        return self.add_style(style, replace(self.info.styles[style], is_locked=is_locked))

    def add_style(self, base: int, style: CellStyle) -> int:
        """
        El que ya se ve así, o uno nuevo. Sin parte de estilos queda el que había. Se cuenta
        desde el que traía el libro: poner y quitar negrita vuelve a él.
        """
        base = self._origins.get(base, base)
        if style == self.info.styles[base] or styles_part(self.package) is None:
            return base
        if (base, style) in self._styles:
            return self._styles[base, style]
        position = len(self.info.styles)
        self.unsaved_styles.append(AddedFormat(base, self.info.styles[base], style))
        self.info = replace(self.info, styles=(*self.info.styles, style))
        self._styles[base, style] = position
        self._origins[position] = base
        return position

    def check_formula(self, text: str) -> None:
        """EditError si, con esa fórmula guardada, Excel no abriría el libro."""
        try:
            check_syntax(text)
        except FormulaSyntaxError as exc:
            raise EditError(str(exc)) from exc
        if any(not 1 <= number <= self.info.linked_books for number in linked_books_in(text)):
            raise EditError("La fórmula usa un libro enlazado que este libro no tiene.")


def row_height(sheet: Sheet, row: int) -> float | None:
    return sheet.row_formats.get(row, RowFormat()).height


def independent(sheet: Sheet, row: int, column: int) -> Cell | None:
    """La celda con su propia fórmula: deshacer no puede contar con que su grupo siga ahí."""
    cell = sheet.cell(row, column)
    return cell and replace(cell, formula=own_formula(sheet, row, column))


def has_same_content(old: Cell | None, new: Cell | None) -> bool:
    """Si solo pueden diferir en el estilo. El resultado de una fórmula no cuenta."""
    return _is_same(replace(old or Cell(), style=0), replace(new or Cell(), style=0))


def has_same_value(old: Cell | None, new: Cell | None) -> bool:
    """Igual, y también pueden diferir en los tramos del texto: ninguna fórmula lo nota."""
    return has_same_content(replace(old or Cell(), runs=()), replace(new or Cell(), runs=()))


def _is_same(old: Cell | None, new: Cell | None) -> bool:
    """Si no hay nada editado entre las dos. El resultado de una fórmula no es una edición."""
    if old is None or new is None:
        return old is new
    if old.formula is not None:
        return (old.formula, old.style) == (new.formula, new.style)
    return old == new and type(old.value) is type(new.value)
