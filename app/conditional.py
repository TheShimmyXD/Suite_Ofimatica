"""Qué reglas de formato condicional cumple cada celda que se ve."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from app.calculation import Calculation
from app.rule_formulas import Check, Spot, blocked, constant, results, text_at
from domain.conditional.bars import BarSpan, DataBar, bar_span, limit_value
from domain.conditional.rules import (
    LookChange,
    Rule,
    RuleKind,
    SheetRules,
    compares,
    find_repeated,
    is_met,
)
from domain.formulas.moving_rules import first_cell
from domain.formulas.spanish import text_to_number
from domain.sheets.cells import Sheet, Value
from domain.sheets.references import Area


@dataclass(frozen=True, slots=True)
class Met:
    """Lo que las reglas ponen en una celda: sus formatos, de la que manda a la última."""

    looks: tuple[LookChange, ...] = ()
    bar: tuple[DataBar, BarSpan] | None = None


class RuleBook:
    """
    Las reglas de un libro ya calculado. Lo que sale de una zona entera se recuerda hasta forget,
    que se llama con cada cálculo.
    """

    def __init__(
        self,
        read_rules: Callable[[int], SheetRules],
        read_sheet: Callable[[int], Sheet],
        names: list[str],
    ) -> None:
        self._read_rules = read_rules
        self._read_sheet = read_sheet
        self._names = names
        self._repeated: dict[tuple[int, int], set[Spot]] = {}
        self._limits: dict[tuple[int, int], tuple[float, float, bool] | None] = {}

    def forget(self) -> None:
        self._repeated.clear()
        self._limits.clear()

    def not_shown(self, index: int, check: Check) -> list[str]:
        """Los tipos de regla de una hoja que no se muestran; expression si es por su fórmula."""
        found = self._read_rules(index)
        kinds = set(found.unsupported)
        for rule in found.rules:
            texts = rule.formulas or _limit_formulas(rule)
            if any(constant(text) is None and blocked(text, check) for text in texts):
                kinds.add(rule.kind.value)
        return sorted(kinds)

    def met_in(self, index: int, area: Area, calculation: Calculation) -> dict[Spot, Met]:
        """Las celdas del área que cumplen alguna regla. No debe quedar nada por calcular."""
        looks: dict[Spot, list[LookChange]] = {}
        bars: dict[Spot, tuple[DataBar, BarSpan]] = {}
        stopped: set[Spot] = set()
        for number, rule in enumerate(self._read_rules(index).rules):
            spots = [spot for spot in _spots(rule, area) if spot not in stopped]
            if not spots:
                continue
            if rule.kind is RuleKind.BAR:
                for spot, span in self._bars(index, number, rule, spots, calculation).items():
                    bars.setdefault(spot, (rule.bar, span))
                continue
            for spot in self._meeting(index, number, rule, spots, calculation):
                looks.setdefault(spot, []).append(rule.look)
                if rule.stops:
                    stopped.add(spot)
        return {spot: Met(tuple(looks.get(spot, ())), bars.get(spot)) for spot in looks | bars}

    def _meeting(
        self, index: int, number: int, rule: Rule, spots: list[Spot], calculation: Calculation
    ) -> Iterable[Spot]:
        if rule.kind is RuleKind.REPEATED:
            found = self._repeated.get((index, number))
            if found is None:
                found = find_repeated(self._values(index, rule), text_to_number)
                self._repeated[index, number] = found
            return [spot for spot in spots if spot in found]
        columns = [
            self._results(index, rule, slot, text, spots, calculation)
            for slot, text in enumerate(rule.formulas)
        ]
        if not columns or any(column is None for column in columns):
            return []
        if rule.kind is RuleKind.FORMULA:
            return [spot for spot, value in zip(spots, columns[0], strict=True) if is_met(value)]
        if rule.operator in ("between", "notBetween") and len(columns) < 2:
            return []
        sheet = self._read_sheet(index)
        return [
            spot
            for spot, *operands in zip(spots, *columns, strict=True)
            if compares(_value(sheet, spot), rule.operator, operands)
        ]

    def _results(
        self,
        index: int,
        rule: Rule,
        slot: int,
        text: str,
        spots: list[Spot],
        calculation: Calculation,
    ) -> list[Value] | None:
        """Lo que da una fórmula de la regla en cada celda; None si la suite no la calcula."""
        value = constant(text)
        if value is not None:
            return [value] * len(spots)
        if blocked(text, calculation.check):
            return None
        first, sheet = first_cell(rule.areas), self._names[index]
        return results(
            calculation, slot, [(*spot, text_at(text, first, spot, sheet)) for spot in spots]
        )

    def _values(self, index: int, rule: Rule) -> Iterable[tuple[Spot, Value]]:
        """Lo que hay en las zonas de una regla, cada celda una vez."""
        sheet = self._read_sheet(index)
        found = {
            (row, column): cell.value
            for area in rule.areas
            for row, column, cell in sheet.cells_in(area)
        }
        return found.items()

    def _bars(
        self, index: int, number: int, rule: Rule, spots: list[Spot], calculation: Calculation
    ) -> dict[Spot, BarSpan]:
        if rule.bar is None:
            return {}
        if (index, number) not in self._limits:
            self._limits[index, number] = self._bar_limits(index, rule, calculation)
        limits = self._limits[index, number]
        if limits is None:
            return {}
        sheet, found = self._read_sheet(index), {}
        for spot in spots:
            value = _value(sheet, spot)
            if isinstance(value, float) and (span := bar_span(rule.bar, value, *limits)):
                found[spot] = span
        return found

    def _bar_limits(
        self, index: int, rule: Rule, calculation: Calculation
    ) -> tuple[float, float, bool] | None:
        """Los dos extremos de las barras y si hay algún negativo."""
        numbers = [value for _, value in self._values(index, rule) if isinstance(value, float)]
        found = []
        for slot, limit in enumerate((rule.bar.low, rule.bar.high)):
            given = None
            if limit.formula:
                spot = first_cell(rule.areas)
                values = self._results(index, rule, slot, limit.formula, [spot], calculation)
                given = values[0] if values and isinstance(values[0], float) else None
            found.append(limit_value(limit, numbers, given))
        if None in found:
            return None
        return found[0], found[1], min(numbers) < 0


def _spots(rule: Rule, area: Area) -> list[Spot]:
    found = {
        (row, column): None
        for zone in rule.areas
        if zone.overlaps(area)
        for row in range(max(zone.top, area.top), min(zone.bottom, area.bottom) + 1)
        for column in range(max(zone.left, area.left), min(zone.right, area.right) + 1)
    }
    return list(found)


def _value(sheet: Sheet, spot: Spot) -> Value:
    cell = sheet.cell(*spot)
    return cell.value if cell else None


def _limit_formulas(rule: Rule) -> tuple[str, ...]:
    if rule.bar is None:
        return ()
    return tuple(limit.formula for limit in (rule.bar.low, rule.bar.high) if limit.formula)
