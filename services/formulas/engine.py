"""Calcula las fórmulas de un libro con Formualizer. Solo services/formulas importa esa librería."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import formualizer as fz

from domain.formulas.inspection import (
    Problem,
    Unsupported,
    functions_in,
    names_in,
    shown_name,
    uses_other_workbook,
)
from domain.sheets.cells import CellError, Formula, FormulaKind, Value
from domain.sheets.references import Area
from services.formulas.excel_rules import CALLBACKS, to_engine

_ERROR_CODES = {
    "Div": "#DIV/0!",
    "Na": "#N/A",
    "Name": "#NAME?",
    "Null": "#NULL!",
    "Num": "#NUM!",
    "Ref": "#REF!",
    "Value": "#VALUE!",
    "Spill": "#SPILL!",
    "Calc": "#CALC!",
}
_ERROR_KINDS = {code: kind for kind, code in _ERROR_CODES.items()}
_CIRCULAR = "Circ"
_SELF_REFERENCE = "#CIRC!"
# Sin tope: al pasarse, el motor solo diría en qué hojas hubo cambios.
_NO_LIMIT = 2**40
# Dónde se calculan las fórmulas que no son de una celda: Excel no admite hojas con ese nombre.
_APART = "?{}"


class FormulaEngineError(Exception):
    """El motor no pudo cargar o calcular el libro."""


class FormulaEngine:
    """
    Un libro cargado en el motor. Las hojas van por nombre; filas y columnas, desde 1.

    Sus fórmulas deben venir ya pasadas por to_engine.
    """

    def __init__(self, raw: bytes) -> None:
        try:
            self._book = fz.Workbook.from_bytes(raw)
            # Las fechas salen como número de serie, igual que en las celdas del libro.
            self._book.set_temporal_egress("serial")
            for name, callback in CALLBACKS.items():
                self._book.register_function(name, callback)
        except (OSError, RuntimeError, ValueError, fz.ExcelEvaluationError) as exc:
            raise FormulaEngineError(f"el motor no pudo cargar las fórmulas: {exc}") from exc

    @property
    def broken_names(self) -> frozenset[str]:
        """Nombres definidos que el motor dejó fuera, y los que dependen de ellos."""
        return frozenset(item["name"].upper() for item in self._book.name_import_diagnostics)

    def sheet_at(self, number: int) -> str | None:
        """La hoja con ese número de SHEET(), desde 1; None si es una de las que calculan aparte."""
        names = self._book.sheet_names
        name = names[number - 1] if 0 < number <= len(names) else _APART
        return None if name.startswith(_APART[0]) else name

    def has_formula(self, sheet: str, row: int, column: int) -> bool:
        return bool(self._book.get_formula(sheet, row, column))

    def edit(
        self,
        sheet: str,
        row: int,
        column: int,
        content: Value | Formula,
        *,
        is_filtered: bool = False,
    ) -> None:
        """
        Cambia una celda. Lo que depende de ella queda pendiente hasta calculate. is_filtered es
        que la fórmula lee una hoja filtrada.
        """
        try:
            if isinstance(content, Formula):
                is_array = content.kind is FormulaKind.ARRAY
                text = to_engine(content.text, is_array=is_array, is_filtered=is_filtered)
                self._set_formula(sheet, row, column, text)
            else:
                self._book.set_value(sheet, row, column, _to_engine(content))
        except (RuntimeError, ValueError, fz.ExcelEvaluationError) as exc:
            raise FormulaEngineError(f"el motor no aceptó el cambio de una celda: {exc}") from exc

    def _set_formula(self, sheet: str, row: int, column: int, text: str) -> None:
        try:
            self._book.set_formula(sheet, row, column, f"={text}")
        except RuntimeError as exc:
            if _SELF_REFERENCE not in str(exc):
                raise
            # Si la celda ya tenía algo, el motor rechaza la que se lee a sí misma. En un grupo
            # de fórmulas sí la admite, y la da por circular como a las demás.
            self._book.set_formulas_batch(sheet, row, column, [[f"={text}"]])

    def calculate(self, now: datetime | None = None) -> list[tuple[str, Area]]:
        """
        Calcula lo pendiente; la primera vez, todo. now es la hora que ven TODAY y NOW.

        Devuelve por hoja las áreas de fórmulas cuyo resultado cambió.
        """
        moment = (now or datetime.now()).astimezone()
        try:
            # Con la zona de esa fecha: sin ella, TODAY daría el día de Londres.
            zone = int(moment.utcoffset().total_seconds())
            self._book.set_deterministic_clock(moment.astimezone(UTC), zone)
            delta = self._book.evaluate_all_with_delta(max_delta_records=_NO_LIMIT)
        except (RuntimeError, fz.ExcelEvaluationError) as exc:
            raise FormulaEngineError(f"el motor no pudo calcular el libro: {exc}") from exc
        return [(sheet, Area(*corners)) for sheet, *corners in delta.changed]

    def value(self, sheet: str, row: int, column: int) -> Value:
        return _to_value(self._book.get_value(sheet, row, column))

    def evaluate_apart(self, slot: int, formulas: Sequence[tuple[int, int, str]]) -> list[Value]:
        """
        Lo que dan unas fórmulas que no son de ninguna celda, como las de una regla de formato:
        fila y columna desde donde se calculan, y su texto. De una matriz, el primer valor.

        No debe quedar nada por calcular: calculate ya no anunciaría lo que esto calcule.
        """
        sheet = _APART.format(slot)
        spots = [(sheet, row, column) for row, column, _ in formulas]
        try:
            if sheet not in self._book.sheet_names:
                self._book.add_sheet(sheet)
            for row, column, text in formulas:
                inside = to_engine(text, is_array=True)
                self._book.set_formula(sheet, row, column, f"=INDEX({inside},1,1)")
            return [_to_value(result) for result in self._book.evaluate_cells(spots)]
        except (RuntimeError, ValueError, fz.ExcelEvaluationError) as exc:
            raise FormulaEngineError(f"el motor no pudo calcular una regla: {exc}") from exc
        finally:
            # Si se quedaran, cada edición volvería a calcularlas.
            for spot in spots:
                self._book.set_value(*spot, None)

    def is_circular(self, sheet: str, row: int, column: int) -> bool:
        """True si la fórmula depende de sí misma, o de otra que lo hace."""
        result = self._book.get_value(sheet, row, column)
        return isinstance(result, dict) and result.get("kind") == _CIRCULAR


class SupportCheck:
    """Dice por qué una fórmula no se puede calcular, o None. Recuerda lo que ya juzgó."""

    def __init__(self, broken_names: frozenset[str] = frozenset()) -> None:
        self._broken_names = broken_names
        self._known: dict[str, bool] = {}
        self._seen: dict[str, Unsupported | None] = {}
        self._probe = fz.Workbook()
        self._probe.add_sheet("S")

    def __call__(self, text: str) -> Unsupported | None:
        if text not in self._seen:
            self._seen[text] = self._judge(text)
        return self._seen[text]

    def _judge(self, text: str) -> Unsupported | None:
        try:
            fz.parse(f"={text}")
        except (fz.ParserError, fz.TokenizerError):
            return Unsupported(Problem.MALFORMED)
        if uses_other_workbook(text):
            return Unsupported(Problem.OTHER_WORKBOOK)
        for function in sorted(functions_in(text)):
            if not self._knows(function):
                return Unsupported(Problem.FUNCTION, shown_name(function))
        for name in sorted(self._broken_names & names_in(text)):
            return Unsupported(Problem.NAME, name)
        return None

    def _knows(self, function: str) -> bool:
        """
        Le pide al motor la función sin argumentos: solo una desconocida responde #NAME?.

        El resultado de la fórmula no sirve para saberlo, porque IFERROR lo taparía.
        """
        if function not in self._known:
            self._probe.set_formula("S", 1, 1, f"={function}()")
            result = _to_value(self._probe.evaluate_cell("S", 1, 1))
            self._known[function] = result != CellError("#NAME?")
        return self._known[function]


def _to_engine(value: Value) -> object:
    if isinstance(value, CellError):
        return fz.LiteralValue.error(_ERROR_KINDS.get(value.code, "Value"), value.code)
    return value


def _to_value(result: object) -> Value:
    if isinstance(result, dict):
        # Los errores propios del motor no existen en Excel; el circular se mira aparte.
        return CellError(_ERROR_CODES.get(result.get("kind", ""), "#VALUE!"))
    if isinstance(result, int | float) and not isinstance(result, bool):
        return float(result)
    return result
