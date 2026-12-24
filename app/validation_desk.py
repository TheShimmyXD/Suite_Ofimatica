"""La validación de datos en el escritorio: escribir con aviso, la flecha, la lista y el mensaje."""

from __future__ import annotations

from dataclasses import dataclass

from app.desk import WorkbookDesk
from app.desk_views import Edited
from app.rule_formulas import Spot
from app.validation import AlertView, CellRuleView, ChoicesView, RefusedEntry, ValidationBook


@dataclass(frozen=True, slots=True)
class Written:
    """Lo que dejó escribir en una celda: el cambio o, si no se admitió, el aviso que se muestra."""

    edited: Edited | None = None
    alert: AlertView | None = None


class ValidationDesk:
    """Las reglas del libro que tiene abierto el escritorio, sea cual sea."""

    def __init__(self, desk: WorkbookDesk) -> None:
        self._desk = desk
        self._rules = ValidationBook()

    def cell_view(self, index: int, spot: Spot) -> CellRuleView | None:
        return self._desk.read(index, lambda book: self._rules.cell_view(book, index, spot))

    def choices(self, index: int, spot: Spot) -> ChoicesView:
        return self._desk.read(index, lambda book: self._rules.choices(book, index, spot))

    def write(self, index: int, spot: Spot, text: str, *, accepted: bool = False) -> Written:
        """
        Escribe si la regla de la celda lo admite; si no, el libro queda como estaba. Con accepted
        no se pregunta: quien escribe ya dijo que sí al aviso.
        """
        check = None if accepted else lambda book: self._rules.check(book, index, spot)
        try:
            return Written(edited=self._desk.edit(index, *spot, text, check))
        except RefusedEntry as exc:
            return Written(alert=exc.alert)

    def pick(self, index: int, spot: Spot, item: str) -> Edited:
        """
        Escribe lo elegido de la lista. Como Excel, el valor de la celda de donde sale y no lo que
        se ve de él, y sin tomar su formato.
        """
        value = self._desk.read(
            index, lambda book: self._rules.picked_value(book, index, spot, item)
        )
        if value is None:
            return self._desk.edit(index, *spot, item)
        return self._desk.change(
            index, lambda book: book.change_cells(index, {spot: (value, None)})
        )
