"""Quita la protección de una hoja sin tocar lo demás de su parte."""

from __future__ import annotations

from dataclasses import replace

from services.ooxml.package import Package
from services.ooxml.sheet_tail import put_tail, read_tail

# Lo que Excel borra al desproteger (medido el 2026-12-24). Los permisos quedan: son los que
# ofrece la próxima vez que se proteja la hoja. Los rangos que se pueden editar, también.
_KEY = ("algorithmName", "hashValue", "saltValue", "spinCount", "password")
_PROTECTS = ("sheet", "objects", "scenarios")


def without_protection(package: Package, sheet_part: str) -> Package:
    part = package.parts[sheet_part]
    tail = read_tail(part.data)
    node = tail.root.find("sheetProtection")
    if node is None:
        return package
    for name in (*_KEY, *_PROTECTS):
        node.set(name, None)
    if b"=" not in node.to_bytes():
        tail.root.remove(node)
    data = put_tail(part.data, tail)
    return Package({**package.parts, sheet_part: replace(part, data=data)})
