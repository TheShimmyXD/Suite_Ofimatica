"""Cambia el papel, los márgenes y la escala de una hoja como los escribe Excel."""

from __future__ import annotations

from dataclasses import fields, replace

from domain.printing.page_setup import FULL_SCALE, LETTER, Margins, PageSettings
from services.ooxml.package import Package
from services.ooxml.sheet_head import with_fit
from services.ooxml.sheet_tail import put_tail, read_tail
from services.ooxml.structure.sheet_order import holder_of
from services.ooxml.xml_tree import Node


def with_page_settings(
    package: Package, sheet_part: str, now: PageSettings, wanted: PageSettings
) -> Package:
    """
    El libro con esos ajustes en una hoja: solo cambia lo que no vale ya eso. now son los que
    tiene. Los datos de la impresora se quedan: si dicen otra cosa, Excel cree a la hoja (medido
    el 2026-12-25).
    """
    part = package.parts[sheet_part]
    if wanted == now:
        return package
    data, tail = part.data, read_tail(part.data)
    margins = holder_of(tail.root, "pageMargins")
    if wanted.margins != now.margins or not margins.attributes:
        _put_margins(margins, now.margins, wanted.margins)
    _put_setup(holder_of(tail.root, "pageSetup"), now, wanted)
    data = put_tail(data, tail)
    if (wanted.fit is None) != (now.fit is None):
        data = with_fit(data, wanted.fit is not None)
    return Package({**package.parts, sheet_part: replace(part, data=data)})


def _put_margins(node: Node, now: Margins, wanted: Margins) -> None:
    """La norma pide los seis: si falta alguno se escribe, aunque valga lo normal."""
    for side in fields(Margins):
        value = getattr(wanted, side.name)
        if value != getattr(now, side.name) or not node.get(side.name):
            node.set(side.name, repr(float(value)).removesuffix(".0"))


def _put_setup(node: Node, now: PageSettings, wanted: PageSettings) -> None:
    """Lo normal no se escribe, salvo la orientación. La escala y el ajuste no se borran entre sí."""
    if wanted.paper != now.paper:
        _put_number(node, "paperSize", wanted.paper, LETTER)
    if wanted.is_landscape != now.is_landscape or not node.get("orientation"):
        node.set("orientation", "landscape" if wanted.is_landscape else "portrait")
    if wanted.fit is None:
        _put_number(node, "scale", wanted.scale, FULL_SCALE)
    elif wanted.fit != now.fit:
        _put_number(node, "fitToWidth", wanted.fit[0], 1)
        _put_number(node, "fitToHeight", wanted.fit[1], 1)


def _put_number(node: Node, name: str, value: int, usual: int) -> None:
    if int(node.get(name) or usual) != value:
        node.set(name, None if value == usual else str(value))
