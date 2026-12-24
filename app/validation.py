"""La validación de datos del libro abierto: qué admite, qué avisa y qué ofrece cada celda."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from app.rule_formulas import Spot, blocked, constant, results, text_at
from app.workbooks import OpenWorkbook
from domain.formulas.inspection import functions_in
from domain.formulas.moving_rules import first_cell
from domain.sheets.cell_text import cell_text
from domain.sheets.cells import Value
from domain.sheets.editing import EditError
from domain.sheets.references import Area
from domain.validation.admitting import admits
from domain.validation.citing import cited_cells, cited_names
from domain.validation.rules import CheckKind, Severity, Validation, rule_at
from services.ooxml.validation_reader import read_validations

# La hoja auxiliar del motor: las primeras son del formato condicional.
_SLOT = 9
# Con este ancho, en píxeles, ningún número sale recortado ni como ####.
_WIDE = 1_000_000
# Más elementos no caben en una lista que se pueda recorrer.
_MOST_ITEMS = 10_000
_DEFAULT_TITLE = "Suite Ofimática"
_DEFAULT_TEXT = (
    "Este valor no coincide con las restricciones de validación de datos definidas para esta celda."
)
_QUESTION = "¿Desea continuar?"

# Una hoja y unas celdas de ella.
Place = tuple[int, Area]


@dataclass(frozen=True, slots=True)
class AlertView:
    """El aviso de un valor que no cumple. severity: stop, warning o information."""

    severity: str
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class CellRuleView:
    """Lo que la ventana muestra al elegir la celda: la flecha de su lista y su mensaje."""

    has_list: bool
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class ChoicesView:
    """Los elementos de la lista de una celda y cuál tiene puesto. note: por qué no se muestra."""

    items: list[str]
    picked: int = 0
    note: str | None = None


class RefusedEntry(EditError):
    """Lo escrito no cumple la validación de su celda. alert es lo que hay que decir."""

    def __init__(self, alert: AlertView) -> None:
        super().__init__(alert.text)
        self.alert = alert


class ValidationBook:
    """Las validaciones de un libro. Las de cada hoja se leen una vez, mientras su parte no cambie."""

    def __init__(self) -> None:
        self._read: dict[str, tuple[bytes, tuple[Validation, ...]]] = {}

    def rule(self, book: OpenWorkbook, index: int, spot: Spot) -> Validation | None:
        part = book.info.sheets[index].part
        data = book.part(part) or b""
        known = self._read.get(part)
        if known is None or known[0] is not data:
            known = self._read[part] = data, read_validations(data, part)
        return rule_at(known[1], *spot)

    def cell_view(self, book: OpenWorkbook, index: int, spot: Spot) -> CellRuleView | None:
        """None si al elegir la celda no hay nada que mostrar."""
        rule = self.rule(book, index, spot)
        if rule is None:
            return None
        has_list = rule.kind is CheckKind.LIST and rule.has_arrow
        title, text = (rule.prompt.title, rule.prompt.text) if rule.prompt else ("", "")
        return CellRuleView(has_list, title, text) if has_list or title or text else None

    def choices(self, book: OpenWorkbook, index: int, spot: Spot) -> ChoicesView:
        """Los elementos como se ven en sus celdas, sin repetir. picked es el que tiene la celda."""
        rule = self.rule(book, index, spot)
        if rule is None or rule.kind is not CheckKind.LIST:
            return ChoicesView([])
        if rule.items is not None:
            items = [item.lstrip(" ") for item in rule.items if item.strip(" ")]
        else:
            view = _RuleAt(book, index, rule, spot)
            if view.is_blocked:
                return ChoicesView([], note="La suite no calcula la fórmula de esta lista.")
            items = list(view.shown_items())
        items = list(dict.fromkeys(items))
        cell = book.sheet(index).cell(*spot)
        own = _shown(book, cell.value, cell.style) if cell else ""
        return ChoicesView(items, items.index(own) if own in items else 0)

    def picked_value(self, book: OpenWorkbook, index: int, spot: Spot, item: str) -> Value:
        """
        Lo que hay en la celda de donde sale ese elemento, que puede verse redondeado. None si la
        lista está escrita en la regla: ahí el elemento es lo que se teclearía.
        """
        rule = self.rule(book, index, spot)
        if rule is None or rule.kind is not CheckKind.LIST:
            return None
        cells = _RuleAt(book, index, rule, spot).source_cells()
        return next((value for value, style in cells if _shown(book, value, style) == item), None)

    def check(self, book: OpenWorkbook, index: int, spot: Spot) -> None:
        """
        RefusedEntry si lo que tiene la celda no cumple su regla. Se llama con el libro calculado.
        Lo que la suite no sabe calcular se admite: solo Excel puede decir que no.
        """
        rule = self.rule(book, index, spot)
        if rule is None or rule.severity is None or rule.kind is CheckKind.ANY:
            return
        view, cell = _RuleAt(book, index, rule, spot), book.sheet(index).cell(*spot)
        if view.is_blocked or book.why_not_calculated(index, *spot):
            return
        operands: list[Value] = []
        listed: list[Value] = []
        if rule.kind is CheckKind.LIST:
            listed = [value for value, _ in view.source_cells()]
        else:
            operands = view.operands()
        value, cites = cell.value if cell else None, view.cites_blank()
        if not admits(rule, value, operands, listed, cites_blank=cites):
            raise RefusedEntry(_alert(rule, rule.severity))


class _RuleAt:
    """Una regla vista desde una de sus celdas, con el libro calculado."""

    def __init__(self, book: OpenWorkbook, index: int, rule: Validation, spot: Spot) -> None:
        self._book, self._index, self._spot = book, index, spot
        self._calculation = book.load_formulas()
        first, name = first_cell(rule.areas), book.info.sheets[index].name
        self._is_list = rule.kind is CheckKind.LIST
        texts = () if rule.items is not None else rule.formulas
        self._formulas = [
            text if constant(text) is not None else text_at(text, first, spot, name)
            for text in texts
        ]

    @property
    def is_blocked(self) -> bool:
        """Si la suite no puede calcular alguna de sus fórmulas."""
        check = self._calculation.check
        return any(
            constant(text) is None
            and (check(text) is not None if self._is_source(text) else blocked(text, check))
            for text in self._formulas
        )

    def _is_source(self, text: str) -> bool:
        """La lista que es INDIRECT(...) dice sus celdas aunque no nombre la hoja: es la suya."""
        is_outer = text.upper().startswith("INDIRECT(") and text.upper().count("INDIRECT(") == 1
        return self._is_list and (is_outer or "INDIRECT" not in functions_in(text))

    def operands(self) -> list[Value]:
        """Los resultados de sus fórmulas. Una celda vacía queda en None: vale 0 o FALSO."""
        found = []
        for text in self._formulas:
            value = constant(text)
            if value is None and not (self._is_only_a_cell(text) and self._cites_blank(text)):
                value = self._value(text)
            found.append(value)
        return found

    def _value(self, text: str) -> Value:
        found = results(self._calculation, _SLOT, [(*self._spot, text)])
        return found[0] if found else None

    def source_cells(self) -> Iterator[tuple[Value, int]]:
        """Lo que hay en las celdas de donde sale la lista, con su estilo. Nada si no es una línea."""
        place = self._place(self._formulas[0]) if self._formulas else None
        if place is None:
            return
        index, area = place
        if area.top != area.bottom and area.left != area.right:
            return
        sheet = self._book.sheet(index)
        used = sheet.used_area() or Area(area.top, area.left, area.top, area.left)
        # De una columna entera, hasta donde hay algo.
        bottom = max(min(area.bottom, used.bottom), area.top)
        right = max(min(area.right, used.right), area.left)
        for row in range(area.top, min(bottom, area.top + _MOST_ITEMS) + 1):
            for column in range(area.left, min(right, area.left + _MOST_ITEMS) + 1):
                cell = sheet.cell(row, column)
                yield (cell.value, cell.style) if cell else (None, 0)

    def shown_items(self) -> Iterator[str]:
        return (_shown(self._book, value, style) for value, style in self.source_cells())

    def cites_blank(self) -> bool:
        """Si una fórmula usa el valor de una celda vacía, o un nombre que tiene alguna."""
        return any(self._cites_blank(text) for text in self._formulas if constant(text) is None)

    def _cites_blank(self, text: str) -> bool:
        cells = [] if self._is_list and self._is_only_a_cell(text) else cited_cells(text)
        known = {item.name.casefold() for item in self._book.names()}
        names = [name for name in cited_names(text) if name.rpartition("!")[2].casefold() in known]
        return any((place := self._place(one)) and self._has_blank(*place) for one in cells + names)

    @staticmethod
    def _is_only_a_cell(text: str) -> bool:
        """La lista de una sola celda no la usa por su valor: es de donde sale."""
        return cited_cells(text) == [text]

    def _has_blank(self, index: int, area: Area) -> bool:
        wanted = (area.bottom - area.top + 1) * (area.right - area.left + 1)
        cells = self._book.sheet(index).cells_in(area)
        return sum(cell.value is not None for _, _, cell in cells) < wanted

    def _place(self, text: str) -> Place | None:
        """A qué celdas lleva una referencia, un nombre o una función que da una; None si a nada."""
        found = [
            self._value(form.format(text))
            for form in ("SHEET({})", "ROW(INDEX({},1,1))", "COLUMN(INDEX({},1,1))")
            + ("ROWS({})", "COLUMNS({})")
        ]
        if not all(isinstance(value, float) for value in found):
            return None
        number, top, left, height, width = map(int, found)
        name = self._calculation.engine.sheet_at(number)
        names = [sheet.name for sheet in self._book.info.sheets]
        # INDIRECT sin hoja se cuenta desde la de la regla, y el motor la calcula en otra.
        index = self._index if name is None else names.index(name)
        return index, Area(top, left, top + height - 1, left + width - 1)


def _shown(book: OpenWorkbook, value: Value, style: int) -> str:
    info = book.info
    return cell_text(value, info.styles[style], _WIDE, info.uses_1904_dates).text


def _alert(rule: Validation, severity: Severity) -> AlertView:
    text = rule.error.text or _DEFAULT_TEXT
    if severity is Severity.WARNING:
        text = f"{text}\n\n{_QUESTION}"
    return AlertView(severity.value, rule.error.title or _DEFAULT_TITLE, text)
