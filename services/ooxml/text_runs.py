"""
Los tramos de un texto con varios formatos (ECMA-376, parte 1, 18.4.4 y 18.4.7): los de los textos
compartidos y los que van dentro de la celda.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from xml.etree.ElementTree import Element
from xml.sax.saxutils import escape, quoteattr

from domain.sheets.cells import TextRun
from domain.sheets.styles import Font
from services.ooxml.styles_reader import read_font
from services.ooxml.styles_writer import color_attributes
from services.ooxml.xml_names import MAIN, unescape

# Lo que el XML 1.0 no admite, el retorno de carro (se perdería al leer) y todo texto que
# parezca ya un escape: se escriben como _xHHHH_ (ECMA-376, ST_Xstring).
_RX_ESCAPE = re.compile(r"[\x00-\x08\x0b-\x1f\ufffe\uffff]|_(?=x[0-9A-Fa-f]{4}_)")


def read_runs(item: Element) -> tuple[TextRun, ...]:
    """Los tramos de un <si> o un <is>; vacío si todo va con la letra de la celda."""
    runs = []
    for piece in item.iterfind(f"{MAIN}r"):
        if text := unescape(piece.findtext(f"{MAIN}t", "")):
            runs.append(read_run(text, piece.find(f"{MAIN}rPr")))
    return with_looks(runs)


def read_run(text: str, look: Element | None) -> TextRun:
    if look is None:
        return TextRun(text)
    script = look.find(f"{MAIN}vertAlign")
    raised = None if script is None else script.get("val")
    return TextRun(text, read_font(look, "rFont"), None if raised == "baseline" else raised)


def with_looks(runs: Sequence[TextRun]) -> tuple[TextRun, ...]:
    """Los tramos, o ninguno si no dicen nada distinto de la celda."""
    return tuple(runs) if any(run.font is not None for run in runs) else ()


def runs_xml(p: str, runs: Sequence[TextRun]) -> str:
    """Lo que va dentro de <is>. p es el prefijo de la hoja."""
    return "".join(
        f'<{p}r>{_look_xml(p, run)}<{p}t xml:space="preserve">{escaped(run.text)}</{p}t></{p}r>'
        for run in runs
    )


def escaped(text: str) -> str:
    return escape(_RX_ESCAPE.sub(lambda match: f"_x{ord(match.group()):04X}_", text))


def _look_xml(p: str, run: TextRun) -> str:
    font = run.font
    if font is None:
        return ""
    items = [name for name, on in _switches(font) if on]
    if font.underline is not None:
        items.append("u" if font.underline == "single" else f'u val="{font.underline}"')
    if run.script is not None:
        items.append(f'vertAlign val="{run.script}"')
    if font.size is not None:
        items.append(f'sz val="{font.size:g}"')
    if font.color is not None:
        items.append(f"color{color_attributes(font.color)}")
    if font.name is not None:
        items.append(f"rFont val={quoteattr(font.name)}")
    return f"<{p}rPr>{''.join(f'<{p}{item}/>' for item in items)}</{p}rPr>"


def _switches(font: Font) -> tuple[tuple[str, bool], ...]:
    return (("b", font.bold), ("i", font.italic), ("strike", font.strike))
