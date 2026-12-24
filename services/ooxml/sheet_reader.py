"""
Lee una hoja de una pasada con expat, que no arma el árbol.

Una hoja grande tiene cientos de miles de etiquetas: por eso aquí no se usa ElementTree.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from xml.etree.ElementTree import Element, SubElement
from xml.parsers import expat

from domain.sheets.cells import (
    Cell,
    CellError,
    ColumnFormat,
    Formula,
    FormulaKind,
    RowFormat,
    Sheet,
    TextRun,
    Value,
)
from domain.sheets.references import Area, column_number, parse_cell
from services.ooxml.package import PackageError
from services.ooxml.text_runs import read_run, with_looks
from services.ooxml.xml_names import MAIN, is_true, unescape

logger = logging.getLogger(__name__)

# expat separa el espacio de nombres del nombre con este carácter.
_SEPARATOR = " "
_NS = MAIN.strip("{}") + _SEPARATOR
_DIGITS = "0123456789"
_BASE_WIDTH = "8"
_FROZEN = ("frozen", "frozenSplit")
# Los límites del zoom de Excel (ECMA-376, parte 1, 18.3.1.87).
_ZOOMS = range(10, 401)

Attributes = dict[str, str]


def read_sheet(
    data: bytes, shared_strings: list[str], rich: Mapping[int, tuple[TextRun, ...]] | None = None
) -> Sheet:
    """
    Celdas, combinadas, anchos y altos de una parte de hoja. rich son los tramos de los textos
    compartidos que tienen varios formatos.
    """
    reader = _SheetReader(shared_strings, rich or {})
    parser = expat.ParserCreate(namespace_separator=_SEPARATOR)
    parser.buffer_text = True
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.text
    try:
        parser.Parse(data, True)
    except expat.ExpatError as exc:
        raise PackageError("una hoja está mal formada") from exc
    except (ValueError, IndexError) as exc:
        raise PackageError("una hoja tiene una celda que no se entiende") from exc
    return reader.sheet


class _SheetReader:
    """Recibe las etiquetas en orden y va llenando la hoja."""

    def __init__(self, shared_strings: list[str], rich: Mapping[int, tuple[TextRun, ...]]) -> None:
        self.sheet = Sheet()
        self._strings, self._rich = shared_strings, rich
        self._row = 0
        self._column = 0
        self._cells: dict[int, Cell] = {}
        self._cell: Attributes = {}
        self._value: str | None = None
        self._inline: list[str] = []
        # Los tramos del texto de la celda, y la letra del que se está leyendo.
        self._runs: list[TextRun] = []
        self._in_look = False
        self._look: Element | None = None
        self._formula: Formula | None = None
        self._formula_attributes: Attributes = {}
        # Texto de la etiqueta abierta; None mientras no interese ninguna.
        self._buffer: list[str] | None = None
        self._in_phonetic = False
        # Primera celda que se ve: con paneles fijos, donde empiezan.
        self._top_left = (1, 1)
        self._starts = {
            f"{_NS}c": self._start_cell,
            f"{_NS}v": self._start_text,
            f"{_NS}f": self._start_formula,
            f"{_NS}t": self._start_text,
            f"{_NS}r": self._start_run,
            f"{_NS}rPr": self._start_look,
            f"{_NS}rPh": self._start_phonetic,
            f"{_NS}row": self._start_row,
            f"{_NS}col": self._start_column,
            f"{_NS}mergeCell": self._start_merged,
            f"{_NS}sheetFormatPr": self._start_defaults,
            f"{_NS}sheetView": self._start_view,
            f"{_NS}pane": self._start_pane,
        }
        self._ends = {
            f"{_NS}c": self._end_cell,
            f"{_NS}v": self._end_value,
            f"{_NS}f": self._end_formula,
            f"{_NS}t": self._end_inline,
            f"{_NS}rPr": self._end_look,
            f"{_NS}rPh": self._end_phonetic,
        }

    def start(self, name: str, attributes: Attributes) -> None:
        handler = self._starts.get(name)
        if handler:
            handler(attributes)
        elif self._in_look and self._look is not None:
            SubElement(self._look, "{" + name.replace(_SEPARATOR, "}"), attributes)

    def end(self, name: str) -> None:
        handler = self._ends.get(name)
        if handler:
            handler()

    def text(self, data: str) -> None:
        if self._buffer is not None:
            self._buffer.append(data)

    def _start_row(self, attributes: Attributes) -> None:
        # Sin r, la fila es la que sigue a la anterior.
        self._row = int(attributes.get("r", self._row + 1))
        self._column = 0
        self._cells = self.sheet.rows.setdefault(self._row, {})
        height = attributes.get("ht")
        has_style = is_true(attributes.get("customFormat"))
        row_format = RowFormat(
            height=float(height) if height else None,
            is_fixed=is_true(attributes.get("customHeight")),
            hidden=is_true(attributes.get("hidden")),
            style=int(attributes.get("s", "0")) if has_style else None,
        )
        if row_format != RowFormat():
            self.sheet.row_formats[self._row] = row_format

    def _start_column(self, attributes: Attributes) -> None:
        width, style = attributes.get("width"), attributes.get("style")
        self.sheet.column_formats.append(
            ColumnFormat(
                first=int(attributes["min"]),
                last=int(attributes["max"]),
                width=float(width) if width else None,
                hidden=is_true(attributes.get("hidden")),
                style=int(style) if style else None,
                fits=is_true(attributes.get("bestFit")),
            )
        )

    def _start_merged(self, attributes: Attributes) -> None:
        self.sheet.merged.append(Area.parse(attributes["ref"]))

    def _start_defaults(self, attributes: Attributes) -> None:
        height, width = attributes.get("defaultRowHeight"), attributes.get("defaultColWidth")
        # Sin customHeight, Excel no usa el alto que dice el archivo: manda la fuente normal.
        own_height = height and is_true(attributes.get("customHeight"))
        self.sheet.default_row_height = float(height) if own_height else None
        self.sheet.rows_fit_font = not own_height
        self.sheet.default_column_width = float(width) if width else None
        self.sheet.base_column_width = int(attributes.get("baseColWidth", _BASE_WIDTH))
        self.sheet.rows_hidden_by_default = is_true(attributes.get("zeroHeight"))

    def _start_view(self, attributes: Attributes) -> None:
        self.sheet.shows_grid = is_true(attributes.get("showGridLines"), default=True)
        self._top_left = parse_cell(attributes.get("topLeftCell", "A1"))
        # Es el de la vista guardada, sea la normal o la de saltos de página.
        zoom = int(attributes.get("zoomScale", "0"))
        self.sheet.zoom = zoom if zoom in _ZOOMS else 100

    def _start_pane(self, attributes: Attributes) -> None:
        # state "split" es la ventana partida, que se arrastra: no fija nada.
        if attributes.get("state") not in _FROZEN:
            return
        rows, columns = (int(float(attributes.get(name, "0"))) for name in ("ySplit", "xSplit"))
        top, left = self._top_left
        self.sheet.frozen_rows = top - 1 + rows if rows else 0
        self.sheet.frozen_columns = left - 1 + columns if columns else 0

    def _start_cell(self, attributes: Attributes) -> None:
        self._cell = attributes
        reference = attributes.get("r")
        # Sin r, la celda es la que sigue a la anterior.
        self._column = column_number(reference.rstrip(_DIGITS)) if reference else self._column + 1
        self._value = None
        self._formula = None
        self._inline, self._runs, self._look = [], [], None

    def _start_text(self, _attributes: Attributes) -> None:
        self._buffer = []

    def _start_formula(self, attributes: Attributes) -> None:
        self._formula_attributes = attributes
        self._buffer = []

    def _start_run(self, _attributes: Attributes) -> None:
        self._look = None

    def _start_look(self, _attributes: Attributes) -> None:
        self._in_look, self._look = True, Element("rPr")

    def _end_look(self) -> None:
        self._in_look = False

    def _start_phonetic(self, _attributes: Attributes) -> None:
        self._in_phonetic = True

    def _end_phonetic(self) -> None:
        self._in_phonetic = False

    def _take_text(self) -> str:
        text = "".join(self._buffer or ())
        self._buffer = None
        return text

    def _end_value(self) -> None:
        self._value = self._take_text()

    def _end_inline(self) -> None:
        text = self._take_text()
        if not self._in_phonetic:
            self._inline.append(text)
            if text:
                self._runs.append(read_run(unescape(text), self._look))

    def _end_formula(self) -> None:
        attributes = self._formula_attributes
        area, group = attributes.get("ref"), attributes.get("si")
        self._formula = Formula(
            text=unescape(self._take_text()),
            kind=FormulaKind(attributes.get("t", "normal")),
            area=Area.parse(area) if area else None,
            group=int(group) if group else None,
        )

    def _end_cell(self) -> None:
        style = int(self._cell.get("s", "0"))
        kind, runs = self._cell.get("t"), ()
        if kind == "s" and self._value and self._rich:
            runs = self._rich.get(int(self._value), ())
        elif kind == "inlineStr":
            runs = with_looks(self._runs)
        self._cells[self._column] = Cell(self._cell_value(), self._formula, style, runs)

    def _cell_value(self) -> Value:
        """Valor según el tipo de la celda (ECMA-376, parte 1, 18.18.11)."""
        kind, raw = self._cell.get("t", "n"), self._value
        if kind == "inlineStr":
            return unescape("".join(self._inline))
        if raw is None or (raw == "" and kind != "str"):
            return None
        if kind == "n":
            return float(raw)
        if kind == "s":
            return self._strings[int(raw)]
        if kind == "str":
            return unescape(raw)
        if kind == "b":
            return is_true(raw)
        if kind == "e":
            return CellError(raw)
        # Queda "d", fecha en texto: ningún libro de muestra la trae.
        logger.warning("Tipo de celda sin muestra: %s", kind)
        return raw
