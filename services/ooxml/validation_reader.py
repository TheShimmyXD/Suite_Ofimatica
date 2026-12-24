"""Lee la validación de datos de una hoja, también la que mira otra hoja (extensión x14)."""

from __future__ import annotations

import csv
import re
from collections.abc import Iterator
from xml.etree.ElementTree import Element

from domain.validation.rules import CheckKind, Message, Severity, Validation
from services.ooxml.sheet_rules import X14, XM, parse_without_cells, read_areas
from services.ooxml.xml_names import MAIN, is_true, unescape

# Excel escribe aquí la lista cuando un elemento lleva una coma, como 7,5.
_LIST = "{http://schemas.microsoft.com/office/spreadsheetml/2011/1/ac}list"
_RX_LITERAL = re.compile(r'"((?:[^"]|"")*)"')


def read_validations(data: bytes, sheet_part: str) -> tuple[Validation, ...]:
    """Las validaciones de una hoja, en el orden del archivo. data es lo que hay en esa parte."""
    if b"dataValidation" not in data:
        return ()
    root = parse_without_cells(data, sheet_part)
    return tuple(rule for item, sqref in _items(root) if (rule := _rule(item, sqref)))


def _items(root: Element) -> Iterator[tuple[Element, str]]:
    for item in root.iter(f"{MAIN}dataValidation"):
        yield item, item.get("sqref", "")
    for item in root.iter(f"{X14}dataValidation"):
        yield item, item.findtext(f"{XM}sqref", "")


def _rule(item: Element, sqref: str) -> Validation | None:
    areas = read_areas(sqref)
    if not areas:
        return None
    kind = CheckKind(item.get("type", "none"))
    formulas = _formulas(item)
    shows_error = is_true(item.get("showErrorMessage"))
    return Validation(
        kind,
        areas,
        item.get("operator", "between"),
        formulas,
        _literal_items(item, formulas) if kind is CheckKind.LIST else None,
        allows_blank=is_true(item.get("allowBlank")),
        # Al revés de lo que dice su nombre: puesto, la flecha no sale.
        has_arrow=not is_true(item.get("showDropDown")),
        severity=Severity(item.get("errorStyle", "stop")) if shows_error else None,
        error=_message(item, "errorTitle", "error"),
        prompt=_message(item, "promptTitle", "prompt")
        if is_true(item.get("showInputMessage"))
        else None,
    )


def _formulas(item: Element) -> tuple[str, ...]:
    found = []
    for number in (1, 2):
        if item.tag.startswith(X14):
            text = item.findtext(f"{X14}formula{number}/{XM}f")
        else:
            node = next(item.iter(f"{MAIN}formula{number}"), None)
            text = None if node is None else node.text
        if text:
            found.append(text)
    return tuple(found)


def _literal_items(item: Element, formulas: tuple[str, ...]) -> tuple[str, ...] | None:
    """Los elementos de una lista escrita en la regla, con sus espacios."""
    own = next(item.iter(_LIST), None)
    if own is not None:
        parts = next(csv.reader([own.text or ""]), [])
    elif formulas and (match := _RX_LITERAL.fullmatch(formulas[0])):
        parts = match[1].replace('""', '"').split(",")
    else:
        return None
    return tuple(parts)


def _message(item: Element, title: str, text: str) -> Message:
    return Message(unescape(item.get(title, "")), unescape(item.get(text, "")))
