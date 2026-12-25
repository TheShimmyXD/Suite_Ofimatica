"""Cambia celdas en el XML de una hoja sin tocar el resto de sus bytes."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import takewhile

from domain.sheets.cells import Cell, CellError, FormulaKind, RowFormat, Value
from domain.sheets.references import Area, column_letters, column_number
from services.ooxml.line_writer import NewLines, columns_xml, with_defaults, with_row_format
from services.ooxml.package import PackageError
from services.ooxml.text_runs import escaped, runs_xml
from services.ooxml.xml_names import MAIN, is_true
from services.ooxml.xml_splice import (
    Splice,
    apply_splices,
    drop_prefixed_attribute,
    is_empty_tag,
    parse_utf8,
    prefix_of,
    set_attribute,
    tag_at,
)

_DIGITS = "0123456789"
_FORMULA, _VALUE, _INLINE = f"{MAIN}f", f"{MAIN}v", f"{MAIN}is"
_CELL_CHILDREN = frozenset((_FORMULA, _VALUE, _INLINE))

_DEFAULTS, _COLUMNS, _COLUMN = f"{MAIN}sheetFormatPr", f"{MAIN}cols", f"{MAIN}col"
_MERGED = f"{MAIN}mergeCells"
# Lo que va antes de las combinadas en una hoja (ECMA-376, CT_Worksheet).
_BEFORE_MERGED = frozenset(
    f"{MAIN}{name}"
    for name in ("sheetData", "sheetCalcPr", "sheetProtection", "protectedRanges", "scenarios")
    + ("autoFilter", "sortState", "dataConsolidate", "customSheetViews")
)

Cells = dict[tuple[int, int], Cell]
# Por fila, en puntos; None es el alto por defecto.
Heights = Mapping[int, float | None]


def patch_sheet(
    data: bytes,
    cells: Cells,
    heights: Heights | None = None,
    results: Cells | None = None,
    restyled: Cells | None = None,
    merged: Sequence[Area] | None = None,
    rows: Mapping[int, RowFormat] | None = None,
    lines: NewLines | None = None,
) -> bytes:
    """
    La parte de la hoja con esas celdas cambiadas o agregadas en su sitio.

    heights son las filas que se ajustan a su texto. Excel les vuelve a medir el alto al abrir.
    De results solo se escribe el valor, y solo si no es el que ya está: la fórmula, sus
    atributos y su grupo quedan como vienen. De restyled, solo el estilo: un texto con varios
    formatos los conserva. merged son todas las combinadas que quedan; None no las toca. rows son
    las filas que cambiaron de estilo, de alto fijo o de estar ocultas, y lines, las columnas.
    """
    if not (cells or heights or results or restyled or rows or lines) and merged is None:
        return data
    patcher = _Patcher(data, cells, heights or {}, results or {}, restyled or {}, merged)
    patcher.set_lines(rows or {}, lines)
    parse_utf8(data, patcher.start, patcher.end)
    return apply_splices(data, patcher.finish())


def cell_xml(
    prefix: str,
    row: int,
    column: int,
    cell: Cell,
    *,
    phonetic: bool = False,
    is_result: bool = False,
) -> bytes:
    """
    Una celda. El texto va dentro de ella, para no tocar los textos compartidos. is_result es
    para la que recibe un resultado de una matriz: no tiene fórmula, pero tampoco se escribió.
    """
    attributes = f' r="{column_letters(column)}{row}"'
    if cell.style:
        attributes += f' s="{cell.style}"'
    if phonetic:
        attributes += ' ph="1"'
    kind, content = _content(prefix, cell, is_result)
    if kind:
        attributes += f' t="{kind}"'
    if not content:
        return f"<{prefix}c{attributes}/>".encode()
    return f"<{prefix}c{attributes}>{content}</{prefix}c>".encode()


def _content(prefix: str, cell: Cell, is_result: bool) -> tuple[str, str]:
    """Tipo de la celda (vacío si es un número) y lo que va dentro."""
    value, formula = cell.value, ""
    if cell.formula is not None:
        array = ""
        if cell.formula.kind is FormulaKind.ARRAY:
            array = f' t="array" ref="{cell.formula.area}"'
        formula = f"<{prefix}f{array}>{escaped(cell.formula.text)}</{prefix}f>"
    if value is None:
        return "", formula
    if isinstance(value, str) and not formula and not is_result:
        text = f"<{prefix}t{_space(value)}>{escaped(value)}</{prefix}t>"
        if cell.runs:
            text = runs_xml(prefix, cell.runs)
        return "inlineStr", f"<{prefix}is>{text}</{prefix}is>"
    return _raw(value)[0], formula + _value_xml(prefix, value)


def _space(value: Value) -> str:
    """Sin este atributo, Excel quita los espacios de los extremos (medido el 2026-12-22)."""
    keeps = isinstance(value, str) and (value != value.strip() or "\n" in value)
    return ' xml:space="preserve"' if keeps else ""


def _value_xml(prefix: str, value: Value) -> str:
    return f"<{prefix}v{_space(value)}>{_raw(value)[1]}</{prefix}v>"


def _raw(value: Value) -> tuple[str, str]:
    """Un valor como va en <v>, con el tipo de su celda: vacío si es un número."""
    if value is None:
        return "", ""
    if isinstance(value, str):
        return "str", escaped(value)
    if isinstance(value, bool):
        return "b", str(int(value))
    if isinstance(value, CellError):
        return "e", escaped(value.code)
    # repr da el decimal más corto que vuelve al mismo número.
    return "", str(int(value)) if value.is_integer() and abs(value) < 1e15 else repr(value)


def _is_saved(value: Value, kind: str, raw: bytes) -> bool:
    """Si ese contenido de <v> ya es el valor. Un número se puede escribir de varias formas."""
    new_kind, new_raw = _raw(value)
    if kind != new_kind:
        return False
    if raw == new_raw.encode():
        return True
    try:
        return not kind and value is not None and float(raw) == value
    except ValueError:
        return False


def _with_height(tag: bytes, height: float | None) -> bytes:
    """
    La etiqueta de una fila que se ajusta a su texto. Sin dyDescent, Excel no se fía del alto
    guardado y lo mide él (medido el 2026-12-22).
    """
    tag = set_attribute(tag, "ht", None if height is None else f"{height:g}")
    return drop_prefixed_attribute(tag, "dyDescent")


class _Patcher:
    """Recorre la hoja y anota qué bytes cambian."""

    def __init__(
        self,
        data: bytes,
        cells: Cells,
        heights: Heights,
        results: Cells,
        restyled: Cells,
        merged: Sequence[Area] | None,
    ) -> None:
        self._data = data
        self._merged = merged
        # Dónde empieza cada etiqueta abierta, y dónde irían las combinadas si no hay ninguna.
        self._open: list[int] = []
        self._merge_place = 0
        self._has_merged = False
        self._heights = heights
        self._splices: list[Splice] = []
        # Pendientes por fila, en orden de columna. Se vacía a medida que se colocan.
        self._pending: dict[int, dict[int, Cell]] = {}
        # Una celda editada se escribe entera, también si está entre los resultados.
        self._results = results.keys() - cells.keys()
        self._restyled = restyled.keys() - cells.keys()
        # Una fila que solo cambió de alto puede no estar en el archivo.
        rows = {row for row, height in heights.items() if height is not None}
        everything = {**results, **restyled, **cells}
        for row in sorted(rows | {row for row, _ in everything}):
            self._pending[row] = {}
        for (row, column), cell in sorted(everything.items()):
            self._pending[row][column] = cell
        self._touched = [*cells, *self._results, *self._restyled]
        self._prefix = ""
        self._row = 0
        self._row_start = 0
        self._row_columns: list[int] = []
        self._column = 0
        self._cell_start: int | None = None
        self._cell_attributes: dict[str, str] = {}
        # Lo que hay dentro de esa celda: dónde empieza, dónde avisa su cierre y dónde termina.
        self._children: dict[str, tuple[int, int, int]] = {}
        self._child_start = 0
        self._data_start = 0
        self._has_data = False
        self._rows: Mapping[int, RowFormat] = {}
        self._lines: NewLines | None = None
        self._old_columns: list[dict[str, str]] = []
        self._columns_span: tuple[int, int] | None = None
        self._has_defaults = False

    def set_lines(self, rows: Mapping[int, RowFormat], lines: NewLines | None) -> None:
        """Las filas enteras que cambian, que pueden no estar en el archivo, y las columnas."""
        self._rows, self._lines = rows, lines
        pending = {row: self._pending.get(row, {}) for row in sorted({*self._pending, *rows})}
        self._pending = pending

    def start(self, index: int, name: str, attributes: dict[str, str]) -> None:
        self._open.append(index)
        if name == f"{MAIN}c":
            self._start_cell(index, attributes)
        elif name in _CELL_CHILDREN:
            self._child_start = index
        elif name == f"{MAIN}row":
            self._row = int(attributes.get("r", self._row + 1))
            self._row_start, self._column, self._row_columns = index, 0, []
            self._insert_rows(index, before=self._row)
        elif name == f"{MAIN}sheetData":
            self._data_start, self._has_data = index, True
            self._prefix = prefix_of(tag_at(self._data, index)).decode()
            self._put_lines(index)
        elif name == _DEFAULTS and self._lines and self._lines.defaults:
            tag, self._has_defaults = tag_at(self._data, index), True
            new = with_defaults(tag, self._lines.defaults)
            self._splices.append(Splice(index, index + len(tag), new))
        elif name == _COLUMN:
            self._old_columns.append(attributes)
        elif name == f"{MAIN}dimension":
            self._widen_dimension(index, attributes.get("ref", ""))

    def end(self, index: int, name: str) -> None:
        start = self._open.pop()
        if name == _COLUMNS:
            self._columns_span = start, self._after(start, index)
        if name in _BEFORE_MERGED and len(self._open) == 1:
            self._merge_place = self._after(start, index)
        elif name == _MERGED and self._merged is not None:
            self._has_merged = True
            self._splices.append(Splice(start, self._after(start, index), self._merged_xml()))
        if name == f"{MAIN}c" and self._cell_start is not None:
            self._close_cell(index)
        elif name in _CELL_CHILDREN:
            start = self._child_start
            self._children[name] = (start, index, self._after(start, index))
        elif name == f"{MAIN}row":
            self._end_row(index)
        elif name == f"{MAIN}sheetData":
            self._end_data(index)

    def _put_lines(self, index: int) -> None:
        """Lo de las columnas va antes de las filas. index es donde ellas empiezan."""
        if self._lines is None:
            return
        first, last = self._columns_span or (index, index)
        new = b""
        if self._lines.defaults and not self._has_defaults:
            tag = f'<{self._prefix}sheetFormatPr defaultRowHeight="15"/>'.encode()
            new = with_defaults(tag, self._lines.defaults)
        if self._lines.columns is not None:
            new += columns_xml(self._prefix, self._old_columns, self._lines)
        elif self._columns_span:
            last = first
        if new or first != last:
            self._splices.append(Splice(first, last, new))

    def finish(self) -> list[Splice]:
        if not self._has_data or self._pending:
            raise PackageError("la hoja no tiene dónde guardar las celdas")
        if self._merged and not self._has_merged:
            place = self._merge_place
            self._splices.append(Splice(place, place, self._merged_xml()))
        return self._splices

    def _merged_xml(self) -> bytes:
        """Sin combinadas no va nada: Excel no abre una lista vacía."""
        if not self._merged:
            return b""
        name = f"{self._prefix}mergeCell"
        inside = "".join(f'<{name} ref="{area}"/>' for area in self._merged)
        return f'<{name}s count="{len(self._merged)}">{inside}</{name}s>'.encode()

    def _start_cell(self, index: int, attributes: dict[str, str]) -> None:
        reference = attributes.get("r")
        self._column = column_number(reference.rstrip(_DIGITS)) if reference else self._column + 1
        waiting = self._pending.get(self._row)
        if not waiting:
            return
        for column in [c for c in waiting if c < self._column]:
            self._insert_cell(index, column, waiting.pop(column))
        if self._column in waiting:
            self._cell_start, self._cell_attributes = index, attributes
            self._children = {}

    def _close_cell(self, index: int) -> None:
        """En una celda sin contenido, expat avisa del cierre en la misma posición."""
        start, self._cell_start = self._cell_start or 0, None
        cell = self._pending[self._row].pop(self._column)
        spot = (self._row, self._column)
        if spot in self._results or spot in self._restyled:
            tag = tag_at(self._data, start)
            new_tag = set_attribute(tag, "s", str(cell.style)) if spot in self._restyled else tag
            if spot not in self._results or not self._replace_value(start, new_tag, cell.value):
                self._splices.append(Splice(start, start + len(tag), new_tag))
            return
        phonetic = is_true(self._cell_attributes.get("ph"))
        xml = cell_xml(self._prefix, self._row, self._column, cell, phonetic=phonetic)
        self._splices.append(Splice(start, self._after(start, index), xml))

    def _replace_value(self, start: int, new_tag: bytes, value: Value) -> bool:
        """
        Cambia solo <v> y el tipo de la celda que empieza ahí. new_tag es su etiqueta. Falso, y
        sin cambiar nada, si el valor es el que ya está.
        """
        old_kind = self._cell_attributes.get("t", "n").removeprefix("n")
        old = self._children.get(_VALUE)
        if old is not None:
            inside = self._data[old[0] + len(tag_at(self._data, old[0])) : old[1]]
            if _is_saved(value, old_kind, inside):
                return False
        elif value is None and _INLINE not in self._children:
            return False
        kind = _raw(value)[0]
        tag = tag_at(self._data, start)
        if kind != old_kind:
            new_tag = set_attribute(new_tag, "t", kind or None)
        # vm dice qué valor enriquecido o qué error nuevo era el de antes.
        new_tag = set_attribute(new_tag, "vm", None) if "vm" in self._cell_attributes else new_tag
        xml = b"" if value is None else _value_xml(self._prefix, value).encode()
        if is_empty_tag(tag):
            new_tag = new_tag[:-2].rstrip() + b">" + xml + f"</{self._prefix}c>".encode()
            xml = b""
        self._splices.append(Splice(start, start + len(tag), new_tag))
        olds = [self._children[name] for name in (_VALUE, _INLINE) if name in self._children]
        for first, _, last in olds:
            self._splices.append(Splice(first, last, xml))
            xml = b""
        if xml:
            formula = self._children.get(_FORMULA)
            place = formula[2] if formula else start + len(tag)
            self._splices.append(Splice(place, place, xml))
        return True

    def _after(self, start: int, end: int) -> int:
        """Dónde termina un elemento, a partir de dónde empieza y dónde avisó expat su cierre."""
        if end == start or is_empty_tag(tag_at(self._data, start)):
            return start + len(tag_at(self._data, start))
        return self._data.index(b">", end) + 1

    def _insert_cell(self, index: int, column: int, cell: Cell) -> None:
        self._row_columns.append(column)
        self._splices.append(Splice(index, index, self._new_cell(self._row, column, cell)))

    def _new_cell(self, row: int, column: int, cell: Cell) -> bytes:
        is_result = (row, column) in self._results
        return cell_xml(self._prefix, row, column, cell, is_result=is_result)

    def _end_row(self, index: int) -> None:
        waiting = self._pending.pop(self._row, {})
        tag = tag_at(self._data, self._row_start)
        # spans dice entre qué columnas hay celdas. Es opcional: mejor ninguno que uno falso.
        new_tag = set_attribute(tag, "spans", None) if waiting or self._row_columns else tag
        if self._row in self._heights:
            new_tag = _with_height(new_tag, self._heights[self._row])
        if self._row in self._rows:
            new_tag = with_row_format(new_tag, self._rows[self._row])
        if is_empty_tag(tag) and waiting:
            inside = b"".join(
                self._new_cell(self._row, column, cell) for column, cell in waiting.items()
            )
            new_tag = new_tag[:-2].rstrip() + b">" + inside + f"</{self._prefix}row>".encode()
        else:
            for column, cell in waiting.items():
                self._insert_cell(index, column, cell)
        if new_tag != tag:
            self._splices.append(Splice(self._row_start, self._row_start + len(tag), new_tag))

    def _insert_rows(self, index: int, before: int | None) -> None:
        # Van en orden: basta mirar hasta la primera que va después.
        rows = list(takewhile(lambda row: before is None or row < before, self._pending))
        if rows:
            self._splices.append(Splice(index, index, self._new_rows(rows)))

    def _new_rows(self, rows: list[int]) -> bytes:
        # En una lista: sumar a un texto que crece tarda el cuadrado de las filas.
        pieces: list[bytes] = []
        end = f"</{self._prefix}row>".encode()
        for row in rows:
            cells = self._pending.pop(row)
            inside = b"".join(self._new_cell(row, column, cell) for column, cell in cells.items())
            tag = f'<{self._prefix}row r="{row}">'.encode()
            tag = _with_height(tag, self._heights[row]) if row in self._heights else tag
            tag = with_row_format(tag, self._rows[row]) if row in self._rows else tag
            pieces += (tag, inside, end)
        return b"".join(pieces)

    def _end_data(self, index: int) -> None:
        tag = tag_at(self._data, self._data_start)
        if not is_empty_tag(tag):
            self._insert_rows(index, before=None)
        elif self._pending:
            new = tag[:-2].rstrip() + b">" + self._new_rows(list(self._pending))
            new += f"</{self._prefix}sheetData>".encode()
            self._splices.append(Splice(self._data_start, self._data_start + len(tag), new))

    def _widen_dimension(self, index: int, reference: str) -> None:
        if not self._touched:
            return
        try:
            old = Area.parse(reference)
        except ValueError:
            return
        rows = [row for row, _ in self._touched]
        columns = [column for _, column in self._touched]
        new = Area(
            min(old.top, *rows),
            min(old.left, *columns),
            max(old.bottom, *rows),
            max(old.right, *columns),
        )
        if new != old:
            tag = tag_at(self._data, index)
            self._splices.append(
                Splice(index, index + len(tag), set_attribute(tag, "ref", str(new)))
            )
