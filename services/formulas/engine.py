"""Calcula las fórmulas de un libro con Formualizer. Nadie más importa esa librería."""

from __future__ import annotations

import formualizer as fz

from domain.formulas.inspection import (
    Problem,
    Unsupported,
    functions_in,
    names_in,
    shown_name,
    uses_other_workbook,
)
from domain.sheets.cells import CellError, Value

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


class FormulaEngineError(Exception):
    """El motor no pudo cargar o calcular el libro."""


class FormulaEngine:
    """Un libro cargado en el motor. Las hojas van por nombre; filas y columnas, desde 1."""

    def __init__(self, raw: bytes) -> None:
        try:
            self._book = fz.Workbook.from_bytes(raw)
            # Las fechas salen como número de serie, igual que en las celdas del libro.
            self._book.set_temporal_egress("serial")
        except (OSError, RuntimeError, ValueError, fz.ExcelEvaluationError) as exc:
            raise FormulaEngineError(f"el motor no pudo cargar las fórmulas: {exc}") from exc

    @property
    def broken_names(self) -> frozenset[str]:
        """Nombres definidos que el motor dejó fuera, y los que dependen de ellos."""
        return frozenset(item["name"].upper() for item in self._book.name_import_diagnostics)

    def has_formula(self, sheet: str, row: int, column: int) -> bool:
        return bool(self._book.get_formula(sheet, row, column))

    def calculate(self) -> None:
        """Calcula lo pendiente; la primera vez, todo."""
        try:
            self._book.evaluate_all()
        except (RuntimeError, fz.ExcelEvaluationError) as exc:
            raise FormulaEngineError(f"el motor no pudo calcular el libro: {exc}") from exc

    def value(self, sheet: str, row: int, column: int) -> Value:
        return _to_value(self._book.get_value(sheet, row, column))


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


def _to_value(result: object) -> Value:
    if isinstance(result, dict):
        # Un error propio del motor, como una referencia circular, no existe en Excel.
        return CellError(_ERROR_CODES.get(result.get("kind", ""), "#VALUE!"))
    if isinstance(result, int | float) and not isinstance(result, bool):
        return float(result)
    return result
