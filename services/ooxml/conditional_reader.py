"""Lee el formato condicional de una hoja y los formatos (dxf) de sus reglas."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from xml.etree import ElementTree
from xml.etree.ElementTree import Element

from domain.conditional.bars import DataBar, Limit, LimitKind
from domain.conditional.rules import OPERATORS, FontChange, LookChange, Rule, RuleKind, SheetRules
from domain.sheets.references import Area
from domain.sheets.styles import Color, ColorKind, Fill
from services.ooxml.package import Package, PackageError
from services.ooxml.styles_reader import read_color, read_fill, read_side
from services.ooxml.xml_names import MAIN, is_true

X14 = "{http://schemas.microsoft.com/office/spreadsheetml/2009/9/main}"
XM = "{http://schemas.microsoft.com/office/excel/2006/main}"
# Las celdas ocupan casi toda la hoja y aquí no hacen falta.
_RX_CELLS = re.compile(rb"<((?:\w+:)?sheetData)(?:\s[^>]*)?>.*</\1>", re.DOTALL)
_BLUE = Color(ColorKind.RGB, "FF638EC6")
_AUTO = {LimitKind.MIN: LimitKind.AUTO_MIN, LimitKind.MAX: LimitKind.AUTO_MAX}


def read_looks(styles: Element) -> tuple[LookChange, ...]:
    """Los formatos de las reglas (dxfs), en su orden: dxfId es la posición."""
    return tuple(_look(item) for item in styles.iterfind(f"{MAIN}dxfs/{MAIN}dxf"))


def read_rules(package: Package, sheet_part: str, looks: Sequence[LookChange]) -> SheetRules:
    """Las reglas de una hoja. Las que la suite no entiende quedan en unsupported."""
    part = package.parts.get(sheet_part)
    if part is None or b"onditionalFormatting" not in part.data:
        return SheetRules()
    try:
        root = ElementTree.fromstring(_RX_CELLS.sub(b"", part.data, count=1))
    except ElementTree.ParseError as exc:
        raise PackageError(f"{sheet_part} no es un XML válido") from exc
    # Lo que la regla de una barra no dice lo completa su pareja de la extensión.
    extended = {
        item.get("id", ""): bar
        for item in root.iter(f"{X14}cfRule")
        if (bar := item.find(f"{X14}dataBar")) is not None
    }
    rules: list[Rule] = []
    unsupported: list[str] = []
    for areas, item in _rules(root):
        rule = _rule(item, areas, looks, extended)
        if rule is not None:
            rules.append(rule)
        elif not (item.tag.startswith(X14) and item.get("type") == RuleKind.BAR.value):
            unsupported.append(item.get("type", ""))
    return SheetRules(tuple(sorted(rules, key=lambda rule: rule.priority)), tuple(unsupported))


def _rules(root: Element) -> Iterator[tuple[tuple[Area, ...], Element]]:
    for block in root.iter(f"{MAIN}conditionalFormatting"):
        areas = _areas(block.get("sqref", ""))
        for item in block.iterfind(f"{MAIN}cfRule"):
            yield areas, item
    for block in root.iter(f"{X14}conditionalFormatting"):
        areas = _areas(block.findtext(f"{XM}sqref", ""))
        for item in block.iterfind(f"{X14}cfRule"):
            yield areas, item


def _areas(text: str) -> tuple[Area, ...]:
    return tuple(Area.parse(one) for one in text.split())


def _rule(
    item: Element,
    areas: tuple[Area, ...],
    looks: Sequence[LookChange],
    extended: dict[str, Element],
) -> Rule | None:
    space = X14 if item.tag.startswith(X14) else MAIN
    try:
        kind = RuleKind(item.get("type"))
    except ValueError:
        return None
    operator, bar = item.get("operator", ""), None
    if not areas or (kind is RuleKind.COMPARISON and operator not in OPERATORS):
        return None
    if kind is RuleKind.BAR:
        body = item.find(f"{MAIN}dataBar")
        if body is None:
            return None
        bar = _bar(body, extended.get(item.findtext(f".//{X14}id", "")))
    own = item.find(f"{X14}dxf")
    number = int(item.get("dxfId", "-1"))
    if own is not None:
        look = _look(own)
    else:
        look = looks[number] if 0 <= number < len(looks) else LookChange()
    formula = f"{XM}f" if space == X14 else f"{MAIN}formula"
    return Rule(
        kind,
        areas,
        int(item.get("priority", "0")),
        is_true(item.get("stopIfTrue")),
        look,
        operator,
        tuple(node.text or "" for node in item.iterfind(formula)),
        bar,
    )


# -- El formato de una regla -----------------------------------


def _look(item: Element) -> LookChange:
    font, border = item.find(f"{MAIN}font"), item.find(f"{MAIN}border")
    number = item.find(f"{MAIN}numFmt")
    fill = item.find(f"{MAIN}fill")
    sides = {}
    if border is not None:
        for side in ("left", "right", "top", "bottom"):
            line = border.find(f"{MAIN}{side}")
            if line is not None:
                sides[side] = read_side(line)
    return LookChange(
        font=FontChange() if font is None else _font(font),
        fill=_fill(fill),
        number_format=None if number is None else number.get("formatCode"),
        **sides,
    )


def _font(item: Element) -> FontChange:
    def flag(tag: str) -> bool | None:
        found = item.find(f"{MAIN}{tag}")
        return None if found is None else is_true(found.get("val"), default=True)

    underline = item.find(f"{MAIN}u")
    return FontChange(
        flag("b"),
        flag("i"),
        flag("strike"),
        None if underline is None else underline.get("val", "single"),
        read_color(item.find(f"{MAIN}color")),
    )


def _fill(item: Element | None) -> Fill | None:
    return None if item is None or not len(item) else read_fill(item)


# -- Las barras ------------------------------------------------


def _bar(item: Element, more: Element | None) -> DataBar:
    limits = [_limit(one) for one in item.iterfind(f"{MAIN}cfvo")]
    if len(limits) != 2:
        limits = [Limit(LimitKind.MIN), Limit(LimitKind.MAX)]
    color = read_color(item.find(f"{MAIN}color")) or _BLUE
    shows_value = is_true(item.get("showValue"), default=True)
    shortest, longest = _share(item, "minLength", 10), _share(item, "maxLength", 90)
    if more is None:
        return DataBar(*limits, color, shortest, longest, shows_value=shows_value)
    # Medido: de los límites de la extensión solo cuentan los automáticos.
    kinds = [one.get("type") for one in more.iterfind(f"{X14}cfvo")]
    for place, (limit, kind) in enumerate(zip(limits, kinds, strict=False)):
        if limit.kind in _AUTO and kind == _AUTO[limit.kind].value:
            limits[place] = Limit(_AUTO[limit.kind])

    def color_of(tag: str) -> Color | None:
        return read_color(more.find(f"{X14}{tag}"))

    has_border = is_true(more.get("border"))
    border = (color_of("borderColor") or color) if has_border else None
    same_border = is_true(more.get("negativeBarBorderColorSameAsPositive"), default=True)
    same_color = is_true(more.get("negativeBarColorSameAsPositive"))
    axis = more.get("axisPosition", "automatic")
    return DataBar(
        *limits,
        color,
        _share(more, "minLength", 10),
        _share(more, "maxLength", 90),
        gradient=is_true(more.get("gradient"), default=True),
        shows_value=shows_value,
        border=border,
        negative=None if same_color else color_of("negativeFillColor"),
        negative_border=border if same_border else color_of("negativeBorderColor"),
        axis=color_of("axisColor"),
        has_axis=axis != "none",
        centered=axis == "middle",
        right_to_left=more.get("direction") == "rightToLeft",
    )


def _limit(item: Element) -> Limit:
    try:
        return Limit(LimitKind(item.get("type")), item.get("val", ""))
    except ValueError:
        return Limit(LimitKind.MIN)


def _share(item: Element, name: str, default: int) -> float:
    return int(item.get(name, default)) / 100
