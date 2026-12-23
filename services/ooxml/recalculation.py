"""Lo que hay que ajustar fuera de la hoja para que Excel recalcule tras una edición."""

from __future__ import annotations

import re
from dataclasses import replace

from services.ooxml.package import CONTENT_TYPES, Package
from services.ooxml.relations import read_relations, relations_part
from services.ooxml.workbook_reader import workbook_part
from services.ooxml.xml_names import DOC_REL, MAIN, PKG_REL, PKG_TYPES
from services.ooxml.xml_splice import (
    Splice,
    apply_splices,
    parse_utf8,
    prefix_of,
    remove_empty_elements,
    set_attribute,
    tag_at,
)

# Una etiqueta de fórmula, con prefijo o sin él.
_RX_FORMULA = re.compile(rb"<(?:\w+:)?f[\s/>]")
# Lo que puede ir antes de calcPr en el libro (ECMA-376, parte 1, 18.2.27).
_BEFORE_CALC = tuple(
    f"{MAIN}{name}" for name in ("sheets", "functionGroups", "externalReferences", "definedNames")
)


def has_formulas(package: Package) -> bool:
    """True si alguna hoja del libro tiene fórmulas."""
    return any(
        name.startswith("xl/worksheets/") and _RX_FORMULA.search(part.data)
        for name, part in package.parts.items()
    )


def ask_to_recalculate(package: Package) -> None:
    """Tras un cambio del libro entero: ni los resultados ni el orden de cálculo valen."""
    drop_calculation_chain(package)
    if has_formulas(package):
        request_recalculation(package)


def request_recalculation(package: Package) -> None:
    """Pide a Excel que recalcule todo al abrir: los resultados guardados ya no valen."""
    name = workbook_part(package)
    data = package.parts[name].data
    calc: list[int] = []
    # Cierre del último elemento que puede ir antes de calcPr.
    previous: list[int] = []
    starts: dict[str, int] = {}

    def on_start(index: int, found: str, _attributes: dict[str, str]) -> None:
        starts[found] = index
        if found == f"{MAIN}calcPr":
            calc.append(index)

    def on_end(index: int, found: str) -> None:
        if found in _BEFORE_CALC:
            previous.append(starts[found] if index == starts[found] else index)

    parse_utf8(data, on_start, on_end)
    if calc:
        tag = tag_at(data, calc[0])
        splice = Splice(calc[0], calc[0] + len(tag), set_attribute(tag, "fullCalcOnLoad", "1"))
    else:
        after = data.index(b">", previous[-1]) + 1
        prefix = prefix_of(tag_at(data, starts[f"{MAIN}sheets"])).decode()
        splice = Splice(after, after, f'<{prefix}calcPr fullCalcOnLoad="1"/>'.encode())
    _replace(package, name, apply_splices(data, [splice]))


def drop_calculation_chain(package: Package) -> None:
    """
    Quita el orden de cálculo guardado, que Excel rehace al abrir.

    Si nombrara una celda que ya no tiene fórmula, Excel daría el libro por dañado.
    """
    source = workbook_part(package)
    chains = [
        relation.target
        for relation in read_relations(package, source).values()
        if relation.kind == f"{DOC_REL}/calcChain"
    ]
    for target in chains:
        package.parts.pop(target, None)
        _remove(package, CONTENT_TYPES, f"{PKG_TYPES}Override", "PartName", f"/{target}")
    if chains:
        _remove(
            package,
            relations_part(source),
            f"{PKG_REL}Relationship",
            "Type",
            f"{DOC_REL}/calcChain",
        )


def _remove(package: Package, name: str, element: str, attribute: str, value: str) -> None:
    data = package.parts[name].data
    _replace(
        package, name, remove_empty_elements(data, element, lambda a: a.get(attribute) == value)
    )


def _replace(package: Package, name: str, data: bytes) -> None:
    package.parts[name] = replace(package.parts[name], data=data)
