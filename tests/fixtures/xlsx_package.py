"""Arma un libro .xlsx de prueba: las partes comunes, las relaciones y el zip."""

from __future__ import annotations

import zipfile
from dataclasses import dataclass, field
from pathlib import Path

HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"
DRAW = "http://schemas.openxmlformats.org/drawingml/2006"
X14 = "http://schemas.microsoft.com/office/spreadsheetml/2009/9/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
SHEET_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml"
# Fecha fija dentro del zip: generar dos veces da el mismo libro.
ZIP_DATE = (2026, 1, 1, 0, 0, 0)

STYLES = (
    f'{HEAD}<styleSheet xmlns="{MAIN}">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="14" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
    "</cellXfs>"
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '<dxfs count="1"><dxf><font><color rgb="FF9C0006"/></font></dxf></dxfs></styleSheet>'
)


@dataclass(slots=True)
class Book:
    """Partes propias de un libro; lo común (libro, estilos, tipos) lo pone build_parts."""

    # Lo que va dentro de <worksheet>, en el orden que fija la norma. Una entrada por hoja.
    sheets: list[str]
    parts: dict[str, str | bytes] = field(default_factory=dict)
    # (tipo de relación, destino) de la primera hoja: rId1, rId2...
    sheet_rels: list[tuple[str, str]] = field(default_factory=list)
    # Parte -> tipo de contenido.
    types: dict[str, str] = field(default_factory=dict)
    # Igual, del libro: siguen a las hojas y a los estilos.
    book_rels: list[tuple[str, str]] = field(default_factory=list)
    # Lo que va en workbook.xml después de las hojas, en el orden de la norma.
    book_extra: str = ""
    # Vacía: Hoja1, Hoja2...
    sheet_names: list[str] = field(default_factory=list)


def rels(items: list[tuple[str, str]]) -> str:
    """Archivo .rels con identificadores rId1, rId2... Un tipo corto es del estándar."""
    lines = "".join(
        f'<Relationship Id="rId{i}" Type="{kind if "://" in kind else f"{DOC_REL}/{kind}"}"'
        f' Target="{target}"/>'
        for i, (kind, target) in enumerate(items, 1)
    )
    return f'{HEAD}<Relationships xmlns="{PKG}/relationships">{lines}</Relationships>'


def build_parts(book: Book) -> dict[str, bytes]:
    """Todas las partes del zip, en el orden en que se escriben."""
    count = len(book.sheets)
    numbers = range(1, count + 1)
    types = {
        "/xl/workbook.xml": f"{SHEET_TYPE}.sheet.main+xml",
        "/xl/styles.xml": f"{SHEET_TYPE}.styles+xml",
        **{f"/xl/worksheets/sheet{i}.xml": f"{SHEET_TYPE}.worksheet+xml" for i in numbers},
        **{f"/{name}": kind for name, kind in book.types.items()},
    }
    defaults = {
        "rels": "application/vnd.openxmlformats-package.relationships+xml",
        "xml": "application/xml",
        "png": "image/png",
        "emf": "image/x-emf",
        "vml": "application/vnd.openxmlformats-officedocument.vmlDrawing",
    }
    names = book.sheet_names or [f"Hoja{i}" for i in numbers]
    sheet_list = "".join(
        f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i, name in enumerate(names, 1)
    )
    book_rels = [("worksheet", f"worksheets/sheet{i}.xml") for i in numbers]
    book_rels.append(("styles", "styles.xml"))
    if "xl/sharedStrings.xml" in book.parts:
        book_rels.append(("sharedStrings", "sharedStrings.xml"))
    book_rels += book.book_rels
    parts: dict[str, str | bytes] = {
        "[Content_Types].xml": f'{HEAD}<Types xmlns="{PKG}/content-types">'
        + "".join(f'<Default Extension="{e}" ContentType="{t}"/>' for e, t in defaults.items())
        + "".join(f'<Override PartName="{n}" ContentType="{t}"/>' for n, t in types.items())
        + "</Types>",
        "_rels/.rels": rels([("officeDocument", "xl/workbook.xml")]),
        "xl/workbook.xml": f'{HEAD}<workbook xmlns="{MAIN}" xmlns:r="{DOC_REL}">'
        f"<sheets>{sheet_list}</sheets>{book.book_extra}</workbook>",
        "xl/_rels/workbook.xml.rels": rels(book_rels),
        "xl/styles.xml": STYLES,
    }
    for i, body in enumerate(book.sheets, 1):
        parts[f"xl/worksheets/sheet{i}.xml"] = (
            f'{HEAD}<worksheet xmlns="{MAIN}" xmlns:r="{DOC_REL}" xmlns:xdr="{DRAW}/'
            f'spreadsheetDrawing" xmlns:mc="{MC}" xmlns:x14="{X14}">{body}</worksheet>'
        )
    if book.sheet_rels:
        parts["xl/worksheets/_rels/sheet1.xml.rels"] = rels(book.sheet_rels)
    parts.update(book.parts)
    return {n: d if isinstance(d, bytes) else d.encode("utf-8") for n, d in parts.items()}


def write_book(path: Path, parts: dict[str, bytes]) -> None:
    """Escribe el zip con fecha fija."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as book:
        for name, data in parts.items():
            info = zipfile.ZipInfo(name, ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            book.writestr(info, data)
