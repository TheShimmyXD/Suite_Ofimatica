"""Lee la protección de una hoja: qué se permite, su clave y los rangos que se pueden editar."""

from __future__ import annotations

from xml.etree.ElementTree import Element

from domain.sheets.protection import (
    ALLOWED_BY_DEFAULT,
    EditableRange,
    Permission,
    SheetProtection,
)
from domain.sheets.protection_key import ProtectionKey
from services.ooxml.sheet_rules import parse_without_cells, read_areas
from services.ooxml.xml_names import MAIN, is_true


def read_protection(data: bytes, sheet_part: str) -> SheetProtection | None:
    """
    None si la hoja no está protegida. Al desproteger, Excel deja la etiqueta con los permisos y
    sin sheet="1": esa hoja no está protegida.
    """
    if b"sheetProtection" not in data:
        return None
    root = parse_without_cells(data, sheet_part)
    item = root.find(f"{MAIN}sheetProtection")
    if item is None or not is_true(item.get("sheet")):
        return None
    allowed = frozenset(
        one
        for one in Permission
        if not is_true(item.get(one.value), default=one not in ALLOWED_BY_DEFAULT)
    )
    ranges = tuple(
        EditableRange(one.get("name", ""), read_areas(one.get("sqref", "")), _key(one))
        for one in root.iterfind(f"{MAIN}protectedRanges/{MAIN}protectedRange")
    )
    return SheetProtection(allowed, _key(item), ranges)


def _key(item: Element) -> ProtectionKey | None:
    algorithm, old = item.get("algorithmName"), item.get("password")
    if algorithm is not None:
        spins = int(item.get("spinCount", "0"))
        return ProtectionKey(
            old, algorithm, item.get("hashValue", ""), item.get("saltValue", ""), spins
        )
    return ProtectionKey(old=old) if old else None
