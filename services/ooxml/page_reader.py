"""Lee cómo se imprime una hoja: papel, márgenes, escala, encabezado, saltos, área y títulos."""

from __future__ import annotations

from dataclasses import fields
from xml.etree.ElementTree import Element

from domain.formulas.areas import areas_in
from domain.printing.page_setup import LETTER, HeaderFooter, Margins, PageSetup
from domain.sheets.lines import has_whole_columns, has_whole_rows
from services.ooxml.package import Package
from services.ooxml.relations import parse_part
from services.ooxml.sheet_rules import parse_without_cells
from services.ooxml.workbook_reader import workbook_part
from services.ooxml.xml_names import MAIN, is_true, unescape

AREA_NAME, TITLES_NAME = "_xlnm.Print_Area", "_xlnm.Print_Titles"
_DEFAULTS = Margins()


def read_page_setup(package: Package, sheet_part: str, index: int) -> PageSetup:
    """index es la posición de la hoja en el libro: de ella son sus áreas y sus títulos."""
    root = parse_without_cells(package.parts[sheet_part].data, sheet_part)
    setup = _child(root, "pageSetup")
    options = _child(root, "printOptions")
    fits = root.find(f"{MAIN}sheetPr/{MAIN}pageSetUpPr")
    is_fitted = fits is not None and is_true(fits.get("fitToPage"))
    names = _print_names(package, index)
    title_rows, title_columns = _titles(names.get(TITLES_NAME, ""))
    return PageSetup(
        paper=int(setup.get("paperSize", LETTER)),
        is_landscape=setup.get("orientation") == "landscape",
        # 0 es que la escala la pone la impresora.
        scale=int(setup.get("scale", "100")) or 100,
        fit=(int(setup.get("fitToWidth", "1")), int(setup.get("fitToHeight", "1")))
        if is_fitted
        else None,
        margins=_margins(_child(root, "pageMargins")),
        centers_across=is_true(options.get("horizontalCentered")),
        centers_down=is_true(options.get("verticalCentered")),
        shows_grid=is_true(options.get("gridLines")),
        shows_headings=is_true(options.get("headings")),
        goes_across_first=setup.get("pageOrder") == "overThenDown",
        first_page=int(setup.get("firstPageNumber", "1"))
        if is_true(setup.get("useFirstPageNumber"))
        else None,
        is_black_and_white=is_true(setup.get("blackAndWhite")),
        is_draft=is_true(setup.get("draft")),
        header_footer=_header_footer(_child(root, "headerFooter")),
        row_breaks=_breaks(root, "rowBreaks"),
        column_breaks=_breaks(root, "colBreaks"),
        areas=tuple(area for _, area in areas_in(names.get(AREA_NAME, ""))),
        title_rows=title_rows,
        title_columns=title_columns,
    )


def _child(root: Element, name: str) -> Element:
    """El elemento, o uno vacío: así sus atributos salen con el valor por defecto."""
    found = root.find(f"{MAIN}{name}")
    return Element(name) if found is None else found


def _margins(item: Element) -> Margins:
    return Margins(
        **{
            side.name: float(item.get(side.name, getattr(_DEFAULTS, side.name)))
            for side in fields(Margins)
        }
    )


def _header_footer(item: Element) -> HeaderFooter:
    def text(name: str) -> str:
        return unescape(item.findtext(f"{MAIN}{name}") or "")

    return HeaderFooter(
        text("oddHeader"),
        text("oddFooter"),
        text("evenHeader"),
        text("evenFooter"),
        text("firstHeader"),
        text("firstFooter"),
        differs_even=is_true(item.get("differentOddEven")),
        differs_first=is_true(item.get("differentFirst")),
        scales=is_true(item.get("scaleWithDoc"), default=True),
        aligns=is_true(item.get("alignWithMargins"), default=True),
    )


def _breaks(root: Element, name: str) -> frozenset[int]:
    return frozenset(int(item.get("id", "0")) for item in root.iterfind(f"{MAIN}{name}/{MAIN}brk"))


def _print_names(package: Package, index: int) -> dict[str, str]:
    root = parse_part(package, workbook_part(package))
    return {
        item.get("name", ""): unescape(item.text or "")
        for item in root.iterfind(f"{MAIN}definedNames/{MAIN}definedName")
        if item.get("localSheetId") == str(index) and item.get("name") in (AREA_NAME, TITLES_NAME)
    }


def _titles(text: str) -> tuple[tuple[int, int] | None, tuple[int, int] | None]:
    """Las filas y las columnas que se repiten, de 'Hoja1!$A:$B,Hoja1!$1:$3'."""
    rows = columns = None
    for _, area in areas_in(text):
        if has_whole_rows(area):
            rows = area.top, area.bottom
        elif has_whole_columns(area):
            columns = area.left, area.right
    return rows, columns
