"""Casos de uso con libros. Las puertas de entrada solo conocen lo que hay aquí."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from app.annotations import Annotations
from app.book_content import BookContent, has_same_content, has_same_value, row_height
from app.calculation import Calculation, array_areas, load_calculation
from app.cell_format import format_cells, merge_cells
from app.conditional import Met, RuleBook
from app.filter_views import filter_views
from app.filtering import (
    ColumnValues,
    FilterPlace,
    clear_filters,
    column_values,
    filter_at,
    filter_column,
    reapply_filter,
    toggle_filter,
)
from app.finding import Replaced, find_cells, replace_cells
from app.hidden_rows import read_row_state
from app.line_sizes import LineSize, resize_lines
from app.page_settings import page_settings, set_page
from app.pasting import (
    Paste,
    clear_beyond,
    fill_below,
    fill_cells,
    filtered_areas,
    paste_cells,
    repeat_first,
)
from app.sheet_layout import FilterView
from app.sorting import SortOrder, sort_by_cell, sort_rows
from app.text_books import read_book, save_elsewhere, save_over, text_of, text_path
from domain.printing.page_setup import PageSettings
from domain.sheets.cells import Cell, Formula, RowFormat, Sheet, Table, Value
from domain.sheets.destination import DefinedName
from domain.sheets.drawings import Drawing
from domain.sheets.editing import EditError
from domain.sheets.filling import FillKind
from domain.sheets.filtering import ColumnFilter
from domain.sheets.finding import Search
from domain.sheets.formatting import FormatChange
from domain.sheets.history import Cells, Change, Snapshot
from domain.sheets.merging import Merge
from domain.sheets.references import Area
from domain.sheets.workbook import WorkbookInfo
from services.delimited.text_files import TextFile, TextFormat, has_text_name
from services.files.workbook_files import (
    WorkbookFileError,
    backup_path,
    named_for,
    overwrite_workbook,
    read_workbook,
    replace_workbook,
    write_new_workbook,
)
from services.formulas.engine import FormulaEngineError, SupportCheck
from services.ooxml.core_properties import write_saved_at
from services.ooxml.package import Package, PackageError
from services.ooxml.recalculation import (
    drop_calculation_chain,
    has_formulas,
    request_recalculation,
)
from services.ooxml.sheet_writer import patch_sheet
from services.ooxml.styles_writer import add_cell_formats
from services.ooxml.workbook_reader import read_defined_names, styles_part

__all__ = [
    "EditError",
    "OpenWorkbook",
    "TextFormat",
    "WorkbookFileError",
    "copy_workbook",
    "open_workbook",
]


class OpenWorkbook:
    """Un libro abierto: su contenido, el motor que lo calcula y el archivo donde se guarda."""

    def __init__(
        self,
        package: Package,
        path: Path,
        on_disk: Package | None = None,
        text: TextFile | None = None,
    ) -> None:
        """
        on_disk es lo que hay en path, si package no salió de ahí sino de una copia. text es su
        archivo si es un CSV: en él solo cabe una hoja.
        """
        self._content = BookContent(package)
        self.annotations = Annotations(self._content)
        self.path = path
        self.text = text
        # El libro que hay en el disco. Al insertar o borrar, el abierto pasa a ser otro.
        self._on_disk = on_disk or package
        # El respaldo guarda el libro como estaba al abrirlo, no como quedó en cada guardado.
        self._backed_up = False
        # El motor carga el libro como se abrió, y después recibe las celdas editadas.
        self._opened = package
        self._calculation: Calculation | None = None
        names = [sheet.name for sheet in self._content.info.sheets]
        self._rules = RuleBook(self._content.rules, self._content.sheet, names)
        # Por hoja, las fórmulas recalculadas desde que se guardó, y con qué fecha.
        self._recalculated: dict[int, set[tuple[int, int]]] = {}
        self._calculated_at: datetime | None = None

    @property
    def info(self) -> WorkbookInfo:
        return self._content.info

    def sheet(self, index: int) -> Sheet:
        """Hoja por su posición entre las pestañas, desde 0. Una de gráfico sale vacía."""
        return self._content.sheet(index)

    def drawings(self, index: int) -> tuple[Drawing, ...]:
        """Lo que va encima de las celdas de una hoja. Solo se ve: editar no lo cambia."""
        return self._content.drawings(index)

    def tab_color(self, index: int) -> str | None:
        """El color de la pestaña de una hoja, en #rrggbb."""
        return self._content.tab_color(index)

    def met_rules(self, index: int, area: Area) -> dict[tuple[int, int], Met]:
        """
        Lo que el formato condicional pone en las celdas del área. Nada mientras el libro no se
        haya calculado: la hoja se ve antes y las reglas llegan con recalculate.
        """
        if self._calculation is None or self._content.unsent:
            return {}
        return self._rules.met_in(index, area, self._calculation)

    def sheets_with_rules(self) -> set[int]:
        """Las hojas con formato condicional: cualquier cambio del libro puede tocarlas."""
        return {i for i in range(len(self.info.sheets)) if self._content.rules(i).rules}

    def rules_not_shown(self, index: int) -> list[str]:
        """Los tipos de regla de una hoja que la suite conserva pero no muestra."""
        check = self._calculation.check if self._calculation else SupportCheck()
        return self._rules.not_shown(index, check)

    def part(self, name: str) -> bytes | None:
        """El contenido de una parte del archivo, como está guardada."""
        return self._content.part(name)

    def names(self) -> list[DefinedName]:
        """Los nombres definidos en el libro, como están en su paquete."""
        return read_defined_names(self._content.package)

    def tables(self) -> list[tuple[int, Table]]:
        """Las tablas del libro, cada una con la posición de su hoja."""
        return self._content.tables()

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
        return self._content.change_cells(index, contents)

    def format_cells(self, index: int, area: Area, change: FormatChange) -> Change:
        """Cambia el formato de un rango. EditError si algo del cambio no es válido."""
        return format_cells(self._content, index, area, change)

    def resize_lines(self, index: int, area: Area, size: LineSize) -> Change:
        """Ancho, alto, autoajuste y ocultar o mostrar, de filas o columnas enteras."""
        return resize_lines(self._content, index, area, size)

    def page_settings(self, index: int) -> PageSettings:
        return page_settings(self._content, index)

    def set_page(self, index: int, wanted: PageSettings) -> Change:
        """Papel, orientación, márgenes y escala de una hoja."""
        return set_page(self._content, index, wanted)

    def merge_cells(self, index: int, area: Area, kind: Merge) -> Change:
        """Combina o separa un rango. EditError si no se puede."""
        return merge_cells(self._content, index, area, kind)

    def paste_cells(self, index: int, target: Area, paste: Paste) -> Change:
        """Pega en el área elegida lo copiado de una hoja del libro. EditError si no se puede."""
        return paste_cells(self._content, self.annotations, index, target, paste)

    def fill_cells(
        self, index: int, source: Area, target: Area, kind: FillKind = FillKind.NORMAL
    ) -> Change:
        """Rellena desde lo elegido (source) hasta target. EditError si no se puede."""
        return fill_cells(self._content, index, source, target, kind)

    def fill_below(self, index: int, source: Area) -> Change:
        """Rellena lo elegido hacia abajo, hasta donde termina el bloque de alrededor."""
        return fill_below(self._content, index, source)

    def clear_beyond(self, index: int, source: Area, kept: Area) -> Change:
        """Borra lo elegido (source) que queda fuera de kept; todo, si es lo mismo."""
        return clear_beyond(self._content, index, source, kept)

    def repeat_first(self, index: int, area: Area, *, is_down: bool) -> Change:
        """Copia la primera fila (is_down) o columna de un rango en las demás."""
        return repeat_first(self._content, index, area, is_down=is_down)

    def sort_rows(self, index: int, order: SortOrder) -> Change:
        """Ordena una lista por varias columnas. EditError si no se puede."""
        return sort_rows(self._content, self.annotations, index, order)

    def sort_by_cell(
        self, index: int, area: Area, active: tuple[int, int], *, descends: bool
    ) -> Change:
        """Ordena la lista de lo elegido por la columna de la celda activa."""
        return sort_by_cell(self._content, self.annotations, index, area, active, descends=descends)

    def filter_at(self, index: int, area: Area) -> FilterPlace:
        """El filtro de la tabla en la que está el área o, si no está en una, el de la hoja."""
        return filter_at(self._content, index, area)

    def filter_views(self, index: int) -> list[FilterView]:
        """Los filtros de una hoja: el suyo y los de sus tablas."""
        return filter_views(self._content, index)

    def toggle_filter(self, index: int, area: Area) -> Change:
        """Pone las flechas de filtro a la lista de lo elegido, o las quita."""
        return toggle_filter(self._content, index, area)

    def filter_column(
        self, index: int, area: Area, column: int, rule: ColumnFilter | None
    ) -> Change:
        """Filtra una columna de la hoja; None quita lo que filtraba. EditError si no se puede."""
        return filter_column(self._content, index, area, column, rule)

    def column_values(self, index: int, area: Area, column: int) -> ColumnValues:
        """Lo que muestra la flecha de una columna. EditError si no hay flechas."""
        return column_values(self._content, index, area, column)

    def clear_filters(self, index: int, area: Area) -> Change:
        """Muestra todas las filas y deja las flechas."""
        return clear_filters(self._content, index, area)

    def reapply_filter(self, index: int, area: Area) -> Change:
        """Filtra otra vez con lo que hay escrito ahora."""
        return reapply_filter(self._content, index, area)

    def find_cells(
        self, index: int, search: Search, *, in_values: bool = False
    ) -> list[tuple[int, int]]:
        """Dónde está un texto, por filas: en lo que muestra la barra o en lo que se ve."""
        return find_cells(self._content, index, search, in_values=in_values)

    def replace_cells(
        self, index: int, search: Search, new: str, spots: set[tuple[int, int]] | None = None
    ) -> Replaced:
        """Reemplaza un texto en esas celdas, o en todas."""
        return replace_cells(self._content, index, search, new, spots)

    def fit_moved(self, index: int, area: Area) -> None:
        """Mide otra vez las filas a las que llegaron celdas que cambian su alto."""
        self._content.fit_moved(index, area)

    def filtered_areas(self, index: int) -> list[Area]:
        """Los rangos de una hoja con un filtro que esconde alguna fila."""
        return filtered_areas(self._content, index)

    def put_back(self, index: int, snapshot: Snapshot) -> None:
        """Deja esas celdas y esas filas tal cual, para deshacer o rehacer. None quita la celda."""
        self._content.put_back(index, snapshot)

    def style_with_format(self, style: int, number_format: int) -> int:
        """Posición de un estilo igual a ese, con otro formato de número de fábrica."""
        return self._content.style_with_format(style, number_format)

    def style_with_wrap(self, style: int) -> int:
        """Posición de un estilo igual a ese, con ajuste de texto."""
        return self._content.style_with_wrap(style)

    def style_with_lock(self, style: int, is_locked: bool) -> int:
        """Posición de un estilo igual a ese, bloqueado o libre."""
        return self._content.style_with_lock(style, is_locked)

    def load_formulas(self) -> Calculation:
        """El motor de fórmulas con las ediciones puestas. La primera vez lee todas las hojas."""
        try:
            if self._calculation is None:
                self._calculation = self._start_calculation()
            for index, row, column in self._content.unsent:
                cell = self._content.sheet(index).cell(row, column) or Cell()
                self._calculation.edit(index, row, column, cell)
            if self._calculation.looks_at_rows:
                self._reload_if_rows_changed(self._calculation)
        except (FormulaEngineError, PackageError) as exc:
            raise WorkbookFileError(f"No se pudo calcular {self.path.name}: {exc}.") from exc
        self._content.unsent.clear()
        return self._calculation

    def count_formulas(self) -> int:
        """Cuántas fórmulas calcula la suite. Es lento: solo para un informe."""
        return self.load_formulas().count_loaded(self._content.sheets)

    def recalculate(self, now: datetime | None = None) -> dict[int, set[tuple[int, int]]]:
        """
        Recalcula lo que depende de las celdas editadas y de la fecha, que si no se da es la de
        ahora. Devuelve qué fórmulas cambiaron. Al abrir, pone al día las de TODAY.
        """
        calculation, now = self.load_formulas(), now or datetime.now()
        self._rules.forget()
        try:
            changed = calculation.recalculate(self._content.sheets, now)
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

    def _reload_if_rows_changed(self, old: Calculation) -> None:
        """El motor solo mira las filas ocultas al cargar: con otras, se carga de nuevo."""
        infos, package = self._content.info.sheets, self._content.package
        # Una hoja de gráfico no tiene filas, y el motor no la conoce.
        sheets = {i: sheet for i, sheet in self._content.sheets.items() if infos[i].has_cells}
        if read_row_state(package, infos, sheets) == old.rows:
            return
        saved_at = self._content.info.saved_at
        new = load_calculation(self._apply_changes(), infos, sheets, saved_at)
        new.take_over(old, sheets)
        self._calculation = new

    def _start_calculation(self) -> Calculation:
        edited = {index for index, _, _ in self._content.unsent} | self._content.changed_lines
        sheets = {
            i: self._content.read(i, self._opened) if i in edited else self.sheet(i)
            for i, info in enumerate(self._content.info.sheets)
            if info.has_cells
        }
        return load_calculation(
            self._opened, self._content.info.sheets, sheets, self._content.info.saved_at
        )

    @property
    def on_disk(self) -> Package | TextFile:
        """El archivo como quedó la última vez que se abrió o se guardó."""
        return self.text or self._on_disk

    @property
    def has_changes(self) -> bool:
        # Por su contenido: deshacer deja otro paquete, igual al del archivo.
        return self._content.has_changes or self._content.package.parts != self._on_disk.parts

    def current_package(self) -> Package:
        """El libro como está ahora, con las ediciones puestas. No se debe cambiar."""
        if self._content.has_changes or self._content.unsaved_styles:
            return self._patched(self.path)
        return self._content.package

    def with_package(self, package: Package) -> OpenWorkbook:
        """
        Otro libro abierto con ese contenido, ya calculado, que se guarda en el mismo archivo.
        Este no cambia: si algo falla, sigue sirviendo.
        """
        try:
            book = OpenWorkbook(package, self.path, text=self.text)
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo leer {self.path.name}: {exc}.") from exc
        book._on_disk, book._backed_up = self._on_disk, self._backed_up
        book.load_formulas().check_all(book._content.sheets)
        book.recalculate()
        return book

    def save(self, index: int = 0) -> None:
        """
        Guarda sobre el mismo archivo, con respaldo. Sin ediciones no toca el disco. index es la
        hoja a la vista, la única que va a un CSV.
        """
        if not self.has_changes:
            return
        package, backup = self._patched(self.path), not self._backed_up
        if self.text is None:
            replace_workbook(self.path, self._on_disk, package, backup=backup)
        else:
            text = text_of(self._content, index, self.text, self.text.format, self.path)
            save_over(self.path, self.text, text, backup=backup)
            self.text = text
        self._backed_up = True
        self._mark_saved(package)

    def read_backup(self) -> Package:
        """El libro que hay en su respaldo. WorkbookFileError si no se puede leer."""
        return read_book(backup_path(self.path.resolve()), self.text and self.text.format)[0]

    def renew_backup(self) -> None:
        """El próximo guardado vuelve a respaldar lo que haya en el disco."""
        self._backed_up = False

    def save_as(
        self,
        target: Path,
        *,
        overwrite: bool = False,
        index: int = 0,
        wanted: TextFormat | None = None,
    ) -> None:
        """
        Guarda en otro archivo, y el libro abierto pasa a ser ese. Con overwrite puede ser uno
        que ya existe; si a target le falta la extensión, no: nadie aceptó pisar ese otro.

        Con wanted o con nombre de CSV guarda solo la hoja index. Sin wanted queda escrito como el
        CSV que estaba abierto o, si no lo era, como lo escribe Excel.
        """
        if wanted or has_text_name(target):
            self._save_as_text(target, index, wanted, overwrite=overwrite)
            return
        named = named_for(self._content.package, target)
        if overwrite and named == target and target.exists():
            if self.path.exists() and target.samefile(self.path):
                self.save()
                return
            package = self._patched(target)
            overwrite_workbook(package, target)
        else:
            target = named
            package = self._patched(target)
            write_new_workbook(package, target)
        self.path, self.text = target, None
        self._backed_up = False
        self._mark_saved(package)

    def _save_as_text(
        self, target: Path, index: int, wanted: TextFormat | None, *, overwrite: bool
    ) -> None:
        named = text_path(target)
        wanted = wanted or (self.text.format if self.text else TextFormat())
        package = self._patched(named)
        text = text_of(self._content, index, self.text, wanted, named)
        is_same = named.exists() and self.path.exists() and named.samefile(self.path)
        if self.text is not None and overwrite and is_same:
            save_over(self.path, self.text, text, backup=not self._backed_up)
        else:
            save_elsewhere(named, text, overwrite=overwrite and named == target)
        self._backed_up = is_same
        self.path, self.text = named, text
        self._mark_saved(package)

    def _mark_saved(self, package: Package) -> None:
        self._content.mark_saved(package)
        self._on_disk = package
        self._recalculated.clear()

    def _patched(self, target: Path) -> Package:
        """El paquete con las ediciones puestas. El que está abierto no cambia."""
        try:
            return self._apply_changes()
        except PackageError as exc:
            raise WorkbookFileError(f"No se pudo guardar {target.name}: {exc}.") from exc

    def _apply_changes(self) -> Package:
        package = Package(dict(self._content.package.parts))
        moved = edited = False
        touched = {
            *self._content.saved,
            *self._content.saved_rows,
            *self._content.saved_lines,
            *self._content.saved_merged,
            *self._recalculated,
        }
        for index in sorted(touched):
            saved = self._content.saved.get(index, {})
            name, sheet = self._content.info.sheets[index].part, self._content.sheet(index)
            part = package.parts[name]
            # Una celda que se quitó queda vacía: el archivo aún la tiene.
            cells = {spot: sheet.cell(*spot) or Cell(style=sheet.style_at(*spot)) for spot in saved}
            restyled = {
                s: cells.pop(s) for s, old in saved.items() if has_same_content(old, cells[s])
            }
            # También las que siguen igual de altas: Excel puede medir el texto nuevo distinto.
            olds = self._content.saved_rows.get(index, {})
            now = {row: sheet.row_formats.get(row, RowFormat()) for row in olds}
            fitted = {row for row in olds if olds[row].height != now[row].height}
            fitted = {row for row in fitted if not now[row].is_fixed}
            rows = sorted(fitted | {*self._content.fitting_rows(sheet, cells)})
            heights = {row: row_height(sheet, row) for row in rows}
            own = {
                row: item
                for row, item in now.items()
                if item != replace(olds[row], height=item.height) or item.is_fixed
            }
            merged = sheet.merged if index in self._content.saved_merged else None
            data = patch_sheet(
                part.data, cells, heights, self._results(index), restyled, merged,
                own, self._content.new_lines(index),
            )  # fmt: skip
            package.parts[name] = replace(part, data=data)
            edited |= any(not has_same_value(saved[spot], cells[spot]) for spot in cells)
            moved |= any(_has_formula(saved[spot]) != _has_formula(cells[spot]) for spot in cells)
        if self._content.unsaved_styles and (name := styles_part(package)):
            part = package.parts[name]
            data = add_cell_formats(part.data, self._content.unsaved_styles)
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
        sheet, found = self._content.sheet(index), {}
        arrays = array_areas(sheet)
        for spot in spots:
            cell = sheet.cell(*spot)
            if cell is None:
                continue
            if cell.formula or any(area.overlaps(Area(*spot, *spot)) for area in arrays):
                found[spot] = cell
        return found


def _has_formula(cell: Cell | None) -> bool:
    return cell is not None and cell.formula is not None


def open_workbook(path: Path, wanted: TextFormat | None = None) -> OpenWorkbook:
    """wanted es con qué está escrito, si es un CSV; sin él se busca."""
    package, text = read_book(path, wanted)
    try:
        return OpenWorkbook(package, path, text=text)
    except PackageError as exc:
        raise WorkbookFileError(f"No se pudo abrir {path.name}: {exc}.") from exc


def copy_workbook(source: Path, target: Path) -> int:
    """Abre un libro y lo guarda sin cambios en un archivo nuevo. Devuelve cuántas partes tiene."""
    package = read_workbook(source)
    write_new_workbook(package, target)
    return len(package.parts)
