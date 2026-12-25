"""Pone un gráfico en una hoja: su parte, el dibujo de la hoja y lo que los une."""

from __future__ import annotations

from dataclasses import replace
from posixpath import dirname
from xml.sax.saxutils import quoteattr

from domain.charts.chart import Chart
from domain.sheets.drawings import Corner
from services.ooxml.charts.writer import chart_xml
from services.ooxml.package import Package, Part
from services.ooxml.relations import relations_part
from services.ooxml.sheet_tail import AFTER_DRAWING, put_tail, read_tail
from services.ooxml.structure.parts import (
    NO_RELATIONS,
    declare_part,
    free_part_name,
    put_tree,
    relate,
    related,
    tree_of,
)
from services.ooxml.xml_names import DOC_REL, EMU_PER_PIXEL
from services.ooxml.xml_tree import new_node, parse_tree

_DRAW = "http://schemas.openxmlformats.org/drawingml/2006"
_XDR = f"{_DRAW}/spreadsheetDrawing"
_DRAWING_TYPE = "application/vnd.openxmlformats-officedocument.drawing+xml"
_CHART_TYPE = "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"
_NO_DRAWING = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    f'<xdr:wsDr xmlns:xdr="{_XDR}" xmlns:a="{_DRAW}/main"></xdr:wsDr>'
)


def add_chart(
    package: Package, sheet_part: str, chart: Chart, corners: tuple[Corner, Corner]
) -> Package:
    """El mismo libro con el gráfico encima de lo demás, entre dos puntos de la hoja."""
    changed = Package(dict(package.parts))
    drawing = _drawing_part(changed, sheet_part)
    name = _new_part(changed, drawing, "charts/chart.xml", chart_xml(chart), _CHART_TYPE)
    relation = relate(changed, drawing, "chart", name)
    tree = tree_of(changed, drawing)
    ids = [
        int(n.get("id")) for n in tree.root.walk() if n.local == "cNvPr" and n.get("id").isdigit()
    ]
    number = max(ids, default=1) + 1
    count = sum(node.local == "graphicFrame" for node in tree.root.walk()) + 1
    anchor = parse_tree(_anchor(corners, relation, number, f"Gráfico {count}").encode())
    tree.root.append(anchor.root)
    put_tree(changed, drawing, tree)
    return changed


def _drawing_part(package: Package, sheet_part: str) -> str:
    """El dibujo de la hoja, que se crea si no lo tiene."""
    if found := related(package, sheet_part, "drawing"):
        return found[0]
    name = _new_part(
        package, sheet_part, "drawings/drawing.xml", _NO_DRAWING.encode(), _DRAWING_TYPE
    )
    relation = relate(package, sheet_part, "drawing", name)
    part = package.parts[sheet_part]
    tail = read_tail(part.data)
    space = tail.root.name.partition("}")[0]
    node = new_node(f"{space}}}drawing", f"{tail.root.prefix}drawing")
    node.set("xmlns:r", DOC_REL)
    node.set("r:id", relation)
    after = next((child for child in tail.root.children if child.local in AFTER_DRAWING), None)
    if after is None:
        tail.root.append(node)
    else:
        tail.root.replace(after, [node, after])
    package.parts[sheet_part] = replace(part, data=put_tail(part.data, tail))
    return name


def _new_part(package: Package, source: str, name: str, data: bytes, content_type: str) -> str:
    """Una parte nueva en xl/, declarada, y las relaciones de quien la usa si no las tenía."""
    model = package.parts[source]
    if (relations := relations_part(source)) not in package.parts:
        package.parts[relations] = replace(model, data=NO_RELATIONS)
    name = free_part_name(package, f"{dirname(dirname(source))}/{name}".lstrip("/"))
    package.parts[name] = Part(data, model.date_time, model.compress_type)
    declare_part(package, name, content_type)
    return name


def _anchor(corners: tuple[Corner, Corner], relation: str, number: int, name: str) -> str:
    start, end = (_point(tag, at) for tag, at in zip(("from", "to"), corners, strict=True))
    return (
        f'<xdr:twoCellAnchor xmlns:xdr="{_XDR}" xmlns:a="{_DRAW}/main">{start}{end}'
        '<xdr:graphicFrame macro=""><xdr:nvGraphicFramePr>'
        f'<xdr:cNvPr id="{number}" name={quoteattr(name)}/><xdr:cNvGraphicFramePr/>'
        '</xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>'
        f'<a:graphic><a:graphicData uri="{_DRAW}/chart"><c:chart xmlns:c="{_DRAW}/chart" '
        f'xmlns:r="{DOC_REL}" r:id="{relation}"/></a:graphicData></a:graphic></xdr:graphicFrame>'
        "<xdr:clientData/></xdr:twoCellAnchor>"
    )


def _point(tag: str, corner: Corner) -> str:
    right, down = (round(size * EMU_PER_PIXEL) for size in (corner.right, corner.down))
    return (
        f"<xdr:{tag}><xdr:col>{corner.column - 1}</xdr:col><xdr:colOff>{right}</xdr:colOff>"
        f"<xdr:row>{corner.row - 1}</xdr:row><xdr:rowOff>{down}</xdr:rowOff></xdr:{tag}>"
    )
