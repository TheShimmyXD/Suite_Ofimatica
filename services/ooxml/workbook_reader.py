"""Lee lo que es del libro entero: hojas, textos compartidos y estilos."""

from __future__ import annotations

from datetime import UTC, datetime

from domain.sheets.cells import Table
from domain.sheets.colors import INDEXED, OFFICE_THEME, Palette
from domain.sheets.references import Area
from domain.sheets.styles import CellStyle
from domain.sheets.workbook import SheetInfo, Visibility, WorkbookInfo
from services.ooxml.package import Package, PackageError
from services.ooxml.relations import Relation, parse_part, read_relations
from services.ooxml.styles_reader import read_indexed_colors, read_styles
from services.ooxml.theme_reader import read_theme
from services.ooxml.xml_names import DOC_REL, MAIN, is_true, unescape

_CORE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
_MODIFIED = "{http://purl.org/dc/terms/}modified"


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
    styles, palette = _look(package, relations)
    links = root.findall(f"{MAIN}externalReferences/{MAIN}externalReference")
    return WorkbookInfo(tuple(sheets), styles, uses_1904, _saved_at(package), len(links), palette)


def read_shared_strings(package: Package) -> list[str]:
    """Textos compartidos, en su orden. Un texto con varios formatos sale unido."""
    target = _target(read_relations(package, workbook_part(package)), "sharedStrings")
    if target is None:
        return []
    texts = []
    for item in parse_part(package, target).iterfind(f"{MAIN}si"):
        # El texto va directo o en tramos <r>. Lo de <rPh> es la guía de pronunciación.
        pieces = item.findall(f"{MAIN}t") + item.findall(f"{MAIN}r/{MAIN}t")
        texts.append(unescape("".join(piece.text or "" for piece in pieces)))
    return texts


def read_tables(package: Package, sheet_part: str) -> list[Table]:
    """Las tablas de una hoja."""
    tables = []
    for relation in read_relations(package, sheet_part).values():
        if relation.kind == f"{DOC_REL}/table":
            root = parse_part(package, relation.target)
            tables.append(
                Table(
                    Area.parse(root.get("ref", "")),
                    int(root.get("headerRowCount", "1")),
                    int(root.get("totalsRowCount", "0")),
                )
            )
    return tables


def workbook_part(package: Package) -> str:
    """Nombre de la parte principal; casi siempre xl/workbook.xml."""
    target = _target(read_relations(package), "officeDocument")
    if target is None:
        raise PackageError("no dice cuál es su parte principal")
    return target


def styles_part(package: Package) -> str | None:
    """Nombre de la parte con los formatos de celda, si la hay."""
    return _target(read_relations(package, workbook_part(package)), "styles")


def _saved_at(package: Package) -> datetime | None:
    """La fecha del último guardado. Si falta o está mal escrita, el libro se abre igual."""
    kinds = {relation.kind: relation.target for relation in read_relations(package).values()}
    try:
        text = parse_part(package, kinds[_CORE]).findtext(_MODIFIED, "")
        moment = datetime.fromisoformat(text.strip())
    except (KeyError, ValueError, PackageError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _look(
    package: Package, relations: dict[str, Relation]
) -> tuple[tuple[CellStyle, ...], Palette]:
    styles, indexed, theme = (CellStyle(),), (), ()
    if target := _target(relations, "styles"):
        root = parse_part(package, target)
        styles, indexed = read_styles(root), read_indexed_colors(root)
    if target := _target(relations, "theme"):
        theme = read_theme(parse_part(package, target))
    # La tabla propia puede traer menos colores: el resto sigue siendo el de la norma.
    return styles, Palette(theme or OFFICE_THEME, indexed + INDEXED[len(indexed) :])


def _target(relations: dict[str, Relation], kind: str) -> str | None:
    """Destino de la primera relación de ese tipo."""
    return next((r.target for r in relations.values() if r.kind == f"{DOC_REL}/{kind}"), None)
