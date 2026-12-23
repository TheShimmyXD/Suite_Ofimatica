"""
Resume un libro en pares de lugar y contenido, para comparar dos por lo que significan.

Excel escribe de otra manera lo mismo (comparte fórmulas, reordena reglas, cambia los números de
estilo): aquí esas diferencias no salen.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from posixpath import basename
from xml.etree import ElementTree

from domain.sheets.cells import CellError, Sheet
from domain.sheets.editing import own_formula
from domain.sheets.references import column_letters, parse_cell
from domain.sheets.workbook import SheetInfo, WorkbookInfo
from services.ooxml.package import Package
from services.ooxml.relations import read_relations
from services.ooxml.sheet_reader import read_sheet
from services.ooxml.workbook_reader import read_shared_strings, read_workbook_info, workbook_part

_RX_VML = re.compile(r"<x:(Anchor|Row|Column)>\s*([^<]*?)\s*</x:")
# Lo que trae un resultado de fecha u hora distinta cada vez no se usa en las muestras.
_DECIMALS = 9


def summary(package: Package) -> dict[str, str]:
    info = read_workbook_info(package)
    strings, _ = read_shared_strings(package)
    found = {"hojas": ", ".join(sheet.name for sheet in info.sheets)}
    for name in _root(package, workbook_part(package)).iter():
        if _tag(name) == "definedName":
            local = name.get("localSheetId")
            place = f"{info.sheets[int(local)].name}." if local else ""
            found[f"nombre {place}{name.get('name')}"] = name.text or ""
    for sheet in info.sheets:
        for place, text in _sheet(package, info, sheet, strings):
            key = f"{sheet.name} {place}"
            while key in found:
                key += "'"
            found[key] = text
    return found


def _sheet(
    package: Package, info: WorkbookInfo, item: SheetInfo, strings: list[str]
) -> Iterator[tuple[str, str]]:
    data = package.parts[item.part].data
    sheet, root = read_sheet(data, strings), _root(package, item.part)
    yield from _cells(info, sheet)
    yield from _bands(info, sheet)
    yield "combinadas", " ".join(sorted(map(str, sheet.merged)))
    rules = []
    for node in root.iter():
        tag, texts = _tag(node), [child.text or "" for child in node.iter() if _is_formula(child)]
        if tag == "conditionalFormatting" and node.get("sqref"):
            for rule in node.iter():
                if _tag(rule) == "cfRule":
                    own = [child.text or "" for child in rule.iter() if _is_formula(child)]
                    kind = rule.get("type")
                    rules.append(f"regla {kind} {_areas(node.get('sqref'))}: {' ; '.join(own)}")
        elif tag == "conditionalFormatting":
            rules.append(f"regla x14 {_areas(_inside(node, 'sqref'))}: {' ; '.join(texts)}")
        elif tag == "dataValidation":
            where = node.get("sqref") or _inside(node, "sqref")
            rules.append(f"validación {node.get('type')} {_areas(where)}: {' ; '.join(texts)}")
        elif tag == "hyperlink":
            rules.append(f"enlace {node.get('ref')}: {node.get('location', 'fuera')}")
        elif tag == "brk":
            rules.append(f"salto {node.get('id')} {node.get('max')}")
        elif tag in ("autoFilter", "sortState", "sortCondition"):
            rules.append(f"{tag} {node.get('ref')}")
        elif tag == "pane":
            rules.append(
                f"paneles {node.get('xSplit')} {node.get('ySplit')} {node.get('topLeftCell')}"
            )
        elif tag == "controlPr":
            rules.append(f"control {_anchor(node)}")
    yield from ((rule.partition(":")[0], rule.partition(":")[2]) for rule in sorted(rules))
    for relation in read_relations(package, item.part).values():
        kind = basename(relation.kind)
        if kind == "table":
            yield from _table(_root(package, relation.target))
        elif kind == "comments":
            notes = [
                n.get("ref", "") for n in _root(package, relation.target).iter() if n.get("ref")
            ]
            yield "notas", " ".join(sorted(notes))
        elif kind == "vmlDrawing":
            places = _RX_VML.findall(package.parts[relation.target].data.decode())
            rows = [int(text) for tag, text in places if tag == "Row"]
            columns = [int(text) for tag, text in places if tag == "Column"]
            spots = [f"{column_letters(c + 1)}{r + 1}" for r, c in zip(rows, columns, strict=True)]
            yield "cajas de notas", " ".join(sorted(spots))
        elif kind == "drawing":
            yield from _drawing(package, relation.target)


def _cells(info: WorkbookInfo, sheet: Sheet) -> Iterator[tuple[str, str]]:
    for row in sorted(sheet.rows):
        for column in sorted(sheet.rows[row]):
            cell, formula = sheet.rows[row][column], own_formula(sheet, row, column)
            style, value = info.styles[cell.style], cell.value
            look = f" [{'negrita ' * style.font.bold}{style.number_format}]"
            text = "" if value is None else f"{value}"
            if isinstance(value, CellError):
                text = value.code
            elif isinstance(value, float):
                text = f"{round(value, _DECIMALS):g}"
            if formula is not None:
                area = f"{{{formula.area}}}" if formula.area else ""
                text = f"={formula.text}{area} -> {text}"
            look = "" if look == " [General]" else look
            if text or look:
                yield f"{column_letters(column)}{row}", text + look


def _bands(info: WorkbookInfo, sheet: Sheet) -> Iterator[tuple[str, str]]:
    for row, item in sorted(sheet.row_formats.items()):
        bold = item.style is not None and info.styles[item.style].font.bold
        height = item.height if item.is_fixed else None
        if height or item.hidden or bold:
            yield f"fila {row}", f"alto {height} oculta {item.hidden} negrita {bold}"
    for item in sheet.column_formats:
        for column in range(item.first, min(item.last, 60) + 1):
            bold = item.style is not None and info.styles[item.style].font.bold
            width = item.width and round(item.width, 1)
            yield f"columna {column}", f"ancho {width} oculta {item.hidden} negrita {bold}"


def _table(root: ElementTree.Element) -> Iterator[tuple[str, str]]:
    columns, filters = [], []
    for node in root.iter():
        if _tag(node) == "tableColumn":
            formulas = [f"{_tag(child)[:4]}={child.text}" for child in node]
            columns.append(" ".join([node.get("name", ""), *formulas]))
        elif _tag(node) == "autoFilter":
            filters.append(node.get("ref", ""))
    totals = root.get("totalsRowCount", "0")
    text = f"{root.get('ref')} filtro {filters} totales {totals}: {' | '.join(columns)}"
    yield f"tabla {root.get('name')}", text


def _drawing(package: Package, part: str) -> Iterator[tuple[str, str]]:
    for anchor in _root(package, part):
        names = [node.get("name") for node in anchor.iter() if _tag(node) == "cNvPr"]
        links = [node.get("textlink") for node in anchor.iter() if node.get("textlink")]
        yield f"dibujo {names[0]}", f"{_anchor(anchor)} {' '.join(links)}".strip()
    for relation in read_relations(package, part).values():
        if basename(relation.kind) == "chart":
            texts = [n.text or "" for n in _root(package, relation.target).iter() if _tag(n) == "f"]
            yield "gráfico", " ".join(texts)


def _anchor(node: ElementTree.Element) -> str:
    corners = []
    for corner in node.iter():
        if _tag(corner) in ("from", "to"):
            values = {_tag(child): int(child.text or 0) for child in corner}
            place = f"{column_letters(values['col'] + 1)}{values['row'] + 1}"
            corners.append(f"{place}+{values['colOff']}+{values['rowOff']}")
    return " a ".join(corners)


def _areas(text: str) -> str:
    return " ".join(sorted(text.split(), key=lambda area: parse_cell(area.partition(":")[0])[::-1]))


def _inside(node: ElementTree.Element, tag: str) -> str:
    return next((child.text or "" for child in node.iter() if _tag(child) == tag), "")


def _is_formula(node: ElementTree.Element) -> bool:
    is_x14 = _tag(node) == "f"
    return is_x14 or (_tag(node) in ("formula", "formula1", "formula2") and not len(node))


def _tag(node: ElementTree.Element) -> str:
    return node.tag.rpartition("}")[2]


def _root(package: Package, name: str) -> ElementTree.Element:
    return ElementTree.fromstring(package.parts[name].data)
