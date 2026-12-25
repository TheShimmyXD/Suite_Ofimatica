"""La comparación de dos versiones como la muestra la ventana: qué cambió, con el antes y el ahora."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from app.desk_views import BookView
from app.protection import ProtectionBook
from app.workbooks import OpenWorkbook
from domain.comparing.differences import ChangeKind, Comparison, Difference, SheetChange, SheetPair
from domain.comparing.line_map import LineMap, Run
from domain.sheets.cell_text import cell_text
from domain.sheets.editing import group_firsts, own_formula
from domain.sheets.entry import entry_text, formula_text
from domain.sheets.references import Area
from domain.sheets.workbook import SheetInfo, Visibility

# La lista que viaja a la ventana. Con más cambios, nadie los revisa uno por uno.
MAX_DIFFERENCES = 20_000
# Un resultado se muestra entero: no lo recorta el ancho de su columna.
_WIDE = 10_000
HIDDEN_FORMULA = "(fórmula oculta)"


@dataclass(frozen=True, slots=True)
class DifferenceView:
    """
    Un cambio. kind y parts son los de ChangeKind y StylePart; before y after, lo que tiene la
    celda en cada versión, vacíos en los cambios de formato y en las filas y columnas enteras.
    """

    kind: str
    old: Area | None
    new: Area | None
    parts: list[str]
    before: str = ""
    after: str = ""


@dataclass(frozen=True, slots=True)
class PairView:
    """
    Una hoja que está en las dos versiones. rows y columns son los tramos que comparten, con su
    primera línea en cada versión y cuántas son.
    """

    old: int
    new: int
    name: str
    rows: list[Run]
    columns: list[Run]
    differences: list[DifferenceView]


@dataclass(frozen=True, slots=True)
class SheetChangeView:
    """Un cambio de una hoja entera, con su nombre en cada versión. kind es el de SheetChangeKind."""

    kind: str
    old: int | None
    new: int | None
    old_name: str
    new_name: str
    is_visible: bool


@dataclass(frozen=True, slots=True)
class ComparisonView:
    """
    book es la otra versión, la de antes. counts dice cuántos cambios hay de cada clase; shown,
    cuántos vienen en pairs: los demás no caben en la lista.
    """

    book: BookView
    sheet_changes: list[SheetChangeView]
    pairs: list[PairView]
    counts: dict[str, int] = field(default_factory=dict)
    shown: int = 0


class SideTexts:
    """Lo que dice cada celda de una versión, como en la barra. Respeta las fórmulas ocultas."""

    def __init__(self, book: OpenWorkbook, protection: ProtectionBook) -> None:
        self._book = book
        self._protection = protection
        self._firsts: dict[int, dict[int | None, tuple[int, int]]] = {}

    def written(self, index: int, area: Area) -> str:
        """Lo que habría que teclear para dejar la celda como está."""
        sheet, row, column = self._book.sheet(index), area.top, area.left
        cell = sheet.cell(row, column)
        if cell is None:
            return ""
        info = self._book.info
        if cell.formula is None:
            return entry_text(cell.value, info.styles[cell.style], info.uses_1904_dates)
        if self._protection.hides_formula(self._book, index, (row, column)):
            return HIDDEN_FORMULA
        if index not in self._firsts:
            self._firsts[index] = group_firsts(sheet)
        own = own_formula(sheet, row, column, self._firsts[index])
        return formula_text(own.text) if own and own.text else ""

    def result(self, index: int, area: Area) -> str:
        """El valor como se ve en la hoja."""
        cell = self._book.sheet(index).cell(area.top, area.left)
        if cell is None:
            return ""
        info = self._book.info
        return cell_text(cell.value, info.styles[cell.style], _WIDE, info.uses_1904_dates).text


def comparison_view(
    found: Comparison, book: BookView, old: SideTexts, new: SideTexts,
    old_infos: tuple[SheetInfo, ...], new_infos: tuple[SheetInfo, ...],
) -> ComparisonView:  # fmt: skip
    counts = Counter(change.kind.value for pair in found.pairs for change in pair.differences)
    counts["sheets"] = len(found.sheet_changes)
    pairs, left = [], MAX_DIFFERENCES
    for pair in found.pairs:
        changes = [_difference(pair, change, old, new) for change in pair.differences[:left]]
        left -= len(changes)
        name = new_infos[pair.new].name
        pairs.append(
            PairView(pair.old, pair.new, name, _runs(pair.rows), _runs(pair.columns), changes)
        )
    return ComparisonView(
        book,
        [_sheet_change(change, old_infos, new_infos) for change in found.sheet_changes],
        pairs,
        dict(counts),
        MAX_DIFFERENCES - left,
    )


def _runs(moved: LineMap) -> list[Run]:
    return list(moved.runs)


def _difference(
    pair: SheetPair, change: Difference, old: SideTexts, new: SideTexts
) -> DifferenceView:
    before = after = ""
    if change.kind is ChangeKind.RESULT:
        before, after = old.result(pair.old, change.old), new.result(pair.new, change.new)
    elif change.kind in (ChangeKind.VALUE, ChangeKind.FORMULA):
        before, after = old.written(pair.old, change.old), new.written(pair.new, change.new)
    parts = [part.value for part in change.parts]
    return DifferenceView(change.kind.value, change.old, change.new, parts, before, after)


def _sheet_change(
    change: SheetChange, old: tuple[SheetInfo, ...], new: tuple[SheetInfo, ...]
) -> SheetChangeView:
    before = None if change.old is None else old[change.old]
    after = None if change.new is None else new[change.new]
    current = after or before
    return SheetChangeView(
        change.kind.value,
        change.old,
        change.new,
        before.name if before else "",
        after.name if after else "",
        current.visibility is Visibility.VISIBLE,
    )
