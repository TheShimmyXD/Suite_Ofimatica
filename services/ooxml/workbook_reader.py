"""Lee lo que es del libro entero: hojas, textos compartidos y estilos."""

from __future__ import annotations

from io import BytesIO
from xml.etree import ElementTree

from domain.sheets.cells import Table, TextRun
from domain.sheets.colors import INDEXED, OFFICE_THEME, Palette
from domain.sheets.destination import DefinedName
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle, Color
from domain.sheets.workbook import SheetInfo, Visibility, WorkbookInfo
from services.ooxml.core_properties import read_saved_at
from services.ooxml.package import Package, PackageError
from services.ooxml.relations import Relation, parse_part, read_relations
from services.ooxml.styles_reader import (
    read_color,
    read_indexed_colors,
    read_number_formats,
    read_styles,
)
from services.ooxml.text_runs import read_runs
from services.ooxml.theme_reader import read_theme
from services.ooxml.xml_names import DOC_REL, MAIN, is_true, unescape

# Con este nombre guarda Excel el rango del filtro de una hoja.
FILTER_NAME = "_xlnm._FilterDatabase"


def read_workbook_info(package: Package) -> WorkbookInfo:
    """Hojas en el orden de las pestañas, estilos, sistema de fechas y último guardado."""
    name = workbook_part(package)
    root = parse_part(package, name)
    if root.tag != f"{MAIN}workbook":
        raise PackageError("usa una variante del formato que todavía no se lee")
    relations = read_relations(package, name)
    sheets = []
    for item in root.iterfind(f"{MAIN}sheets/{MAIN}sheet"):
        relation = relations.get(item.get(f"{{{DOC_REL}}}id", ""))
        if relation is None:
            raise PackageError("hay una hoja sin contenido")
        sheets.append(
            SheetInfo(
                name=item.get("name", ""),
                part=relation.target,
                visibility=Visibility(item.get("state", "visible")),
                has_cells=relation.kind == f"{DOC_REL}/worksheet",
            )
        )
    properties = root.find(f"{MAIN}workbookPr")
    uses_1904 = properties is not None and is_true(properties.get("date1904"))
    styles, palette, formats = _look(package, relations)
    links = root.findall(f"{MAIN}externalReferences/{MAIN}externalReference")
    saved_at = read_saved_at(package)
    return WorkbookInfo(tuple(sheets), styles, uses_1904, saved_at, len(links), palette, formats)


def read_shared_strings(package: Package) -> tuple[list[str], dict[int, tuple[TextRun, ...]]]:
    """Textos compartidos, en su orden, y por posición los tramos de los que tienen varios."""
    target = _target(read_relations(package, workbook_part(package)), "sharedStrings")
    texts, rich = [], {}
    if target is None:
        return texts, rich
    for index, item in enumerate(parse_part(package, target).iterfind(f"{MAIN}si")):
        # El texto va directo o en tramos <r>. Lo de <rPh> es la guía de pronunciación.
        pieces = item.findall(f"{MAIN}t") + item.findall(f"{MAIN}r/{MAIN}t")
        texts.append(unescape("".join(piece.text or "" for piece in pieces)))
        if runs := read_runs(item):
            rich[index] = runs
    return texts, rich


def read_defined_names(package: Package) -> list[DefinedName]:
    """
    Los nombres del libro, también los ocultos. De los propios de Excel (_xlnm.) solo va el rango
    del filtro de cada hoja.
    """
    root = parse_part(package, workbook_part(package))
    found = []
    for item in root.iterfind(f"{MAIN}definedNames/{MAIN}definedName"):
        name, sheet = item.get("name", ""), item.get("localSheetId")
        if name == FILTER_NAME or not name.startswith("_xlnm."):
            place = None if sheet is None else int(sheet)
            hidden = is_true(item.get("hidden"))
            found.append(DefinedName(name, unescape(item.text or ""), place, hidden))
    return found


def read_tables(package: Package, sheet_part: str) -> list[Table]:
    """Las tablas de una hoja."""
    tables = []
    for relation in read_relations(package, sheet_part).values():
        if relation.kind == f"{DOC_REL}/table":
            root = parse_part(package, relation.target)
            columns = root.iterfind(f"{MAIN}tableColumns/{MAIN}tableColumn")
            tables.append(
                Table(
                    Area.parse(root.get("ref", "")),
                    int(root.get("headerRowCount", "1")),
                    int(root.get("totalsRowCount", "0")),
                    root.get("displayName", ""),
                    tuple(unescape(column.get("name", "")) for column in columns),
                )
            )
    return tables


def read_tab_color(package: Package, sheet_part: str) -> Color | None:
    """El color de la pestaña de una hoja. Solo lee el principio de su parte."""
    part = package.parts.get(sheet_part)
    if part is None:
        return None
    depth = 0
    try:
        for event, item in ElementTree.iterparse(BytesIO(part.data), ("start", "end")):
            depth += 1 if event == "start" else -1
            if event == "start" and depth == 2 and not item.tag.endswith("}sheetPr"):
                # La norma lo pone de primero: si no está ahí, no hay.
                return None
            if event == "end" and item.tag == f"{MAIN}tabColor":
                return read_color(item)
    except ElementTree.ParseError:
        # Lo dirá la hoja cuando se abra; por su color no se deja de abrir el libro.
        return None
    return None


def workbook_part(package: Package) -> str:
    """Nombre de la parte principal; casi siempre xl/workbook.xml."""
    target = _target(read_relations(package), "officeDocument")
    if target is None:
        raise PackageError("no dice cuál es su parte principal")
    return target


def styles_part(package: Package) -> str | None:
    """Nombre de la parte con los formatos de celda, si la hay."""
    return _target(read_relations(package, workbook_part(package)), "styles")


def _look(
    package: Package, relations: dict[str, Relation]
) -> tuple[tuple[CellStyle, ...], Palette, dict[int, str]]:
    styles, indexed, theme, formats = (CellStyle(),), (), (), {}
    if target := _target(relations, "styles"):
        root = parse_part(package, target)
        styles, indexed = read_styles(root), read_indexed_colors(root)
        formats = read_number_formats(root)
    if target := _target(relations, "theme"):
        theme = read_theme(parse_part(package, target))
    # La tabla propia puede traer menos colores: el resto sigue siendo el de la norma.
    palette = Palette(theme or OFFICE_THEME, indexed + INDEXED[len(indexed) :])
    return styles, palette, formats


def _target(relations: dict[str, Relation], kind: str) -> str | None:
    """Destino de la primera relación de ese tipo."""
    return next((r.target for r in relations.values() if r.kind == f"{DOC_REL}/{kind}"), None)
