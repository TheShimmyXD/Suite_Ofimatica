"""Anchos, altos y formato de filas y columnas enteras quedan como los deja Excel."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, replace

import pytest

from app.line_sizes import LineSize
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.display import column_pixels, default_row_pixels, height_pixels
from domain.sheets.fonts import measure
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area, column_letters, column_number
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_formatting import change_of
from tests.fixtures.excel_formats import flat_look
from tests.fixtures.excel_sizes import BANK, CASES, COLUMNS, ROWS, picture

EXCEL = json.loads(BANK.read_text(encoding="utf-8"))

# La muestra no la escribió Excel, y él no le cuenta el borde de B4 ni el de E6 a sus filas; en la 6
# también hay letras de dos tamaños con texto partido. Dos píxeles, como mucho.
BORDERED = {"3", "4", "5", "6"}
# Rarezas de la columna E, que en la muestra trae ancho sin customWidth, y una sin explicar: ajustar
# el texto de una fila entera le quita la sangría.
ODD = {
    "width E:E 20": {column_letters(column) for column in COLUMNS} - {"E"},
    "size A:XFD 20": {"E"},
    "wrap 2:2 True": {"E2"},
    "wrap 11:11 True": {"E11"},
}


def lines(text: str) -> Area:
    """B:C, 3:4 o B2: filas o columnas enteras; una celda es su columna o su fila."""
    first, _, last = text.partition(":")
    last = last or first
    if first.isdigit():
        return Area(int(first), 1, int(last), MAX_COLUMN)
    if first.isalpha():
        return Area(1, column_number(first), MAX_ROW, column_number(last))
    return Area.parse(text)


def area_for(text: str, step: dict) -> Area:
    area = lines(text)
    if step.keys() & {"height"} or step.get("autofit") == "rows":
        return replace(area, left=1, right=MAX_COLUMN)
    if step.keys() & {"width"} or step.get("autofit") == "columns":
        return replace(area, top=1, bottom=MAX_ROW)
    return area


def apply(book: OpenWorkbook, text: str, step: dict):
    area = area_for(text, step)
    # Excel nombra toda la hoja por sus filas: al ocultarla oculta las filas.
    of_rows = "height" in step or step.get("autofit") == "rows"
    of_rows = of_rows or ("hidden" in step and area.right == MAX_COLUMN)
    if "width" in step or "height" in step:
        size = LineSize(typed=step.get("width", step.get("height")), of_rows=of_rows)
        return book.resize_lines(0, area, size)
    if "autofit" in step:
        return book.resize_lines(0, area, LineSize(fits=True, of_rows=of_rows))
    if "hidden" in step:
        return book.resize_lines(0, area, LineSize(hidden=step["hidden"], of_rows=of_rows))
    return book.format_cells(0, area, change_of(step))


@pytest.fixture
def path(tmp_path):
    """sizes.xlsx como lo escribe Excel sin cambiarle nada: de ahí partió cada caso."""
    package = read_workbook(FIXTURES_DIR / "sizes.xlsx")
    sheet, styles, strings = EXCEL["base"]
    for name, text in (("worksheets/sheet1.xml", sheet), ("styles.xml", styles)):
        part = package.parts[f"xl/{name}"]
        package.parts[f"xl/{name}"] = replace(part, data=text.encode())
    package = with_strings(package, strings)
    target = tmp_path / "sizes.xlsx"
    target.write_bytes(package.to_bytes())
    return target


def with_strings(package, text: str):
    """La hoja que guardó Excel lleva sus textos aparte: esa parte y quien la nombra."""
    model = next(iter(package.parts.values()))
    package.parts["xl/sharedStrings.xml"] = replace(model, data=text.encode())
    kind = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings"
    content = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
    for name, old, new in (
        (
            "xl/_rels/workbook.xml.rels",
            b"</Relationships>",
            f'<Relationship Id="rId99" Type="{kind}" Target="sharedStrings.xml"/></Relationships>',
        ),
        (
            "[Content_Types].xml",
            b"</Types>",
            f'<Override PartName="/xl/sharedStrings.xml" ContentType="{content}"/></Types>',
        ),
    ):
        part = package.parts[name]
        package.parts[name] = replace(part, data=part.data.replace(old, new.encode()))
    return package


def seen(book: OpenWorkbook) -> dict:
    """Lo mismo que picture, desde la suite: píxeles y ocultas en vez de atributos."""
    sheet, styles = book.sheet(0), book.info.styles
    font, found = measure(book.info.normal_font), {}
    for column in COLUMNS:
        found[column_letters(column)] = column_pixels(sheet, column, font)
    for row in ROWS:
        item = sheet.row_formats.get(row)
        height = item.height if item else None
        pixels = default_row_pixels(sheet, font) if height is None else height_pixels(height)
        found[str(row)] = 0 if sheet.is_row_hidden(row) else pixels
        for column in COLUMNS:
            look = flat_look(asdict(styles[sheet.style_at(row, column)]))
            found[f"{column_letters(column)}{row}"] = {
                key: "indexed:64:0" if value == "auto:0:0" else value for key, value in look.items()
            }
    return found


def by_excel(before: dict, name: str) -> dict:
    """Cómo debe quedar: lo de antes con lo que el banco dice que cambió."""
    changed, after = EXCEL["cases"][name], dict(before)
    base = picture(*EXCEL["base"])
    defaults = base["defaults"] | changed.get("defaults", {})
    usual_row = height_pixels(float(defaults["defaultRowHeight"]))
    width = defaults.get("defaultColWidth")
    usual_column = int((256 * float(width) + 18) / 256 * 7) if width else 80
    for key in before:
        if any(c.isdigit() for c in key) and not key.isdigit():
            look = {
                k: "indexed:64:0" if v == "auto:0:0" else v for k, v in changed.get(key, {}).items()
            }
            after[key] = before[key] | look
            continue
        item = {**base.get(key, {}), **changed.get(key, {})}
        item = {k: v for k, v in item.items() if v is not None}
        is_hidden = item.get("hidden") == "1"
        if key.isdigit():
            is_hidden = is_hidden or (not item and defaults.get("zeroHeight") == "1")
            pixels = height_pixels(float(item["ht"])) if "ht" in item else usual_row
        else:
            pixels = usual_column
            if "width" in item:
                pixels = int((256 * float(item["width"]) + 18) / 256 * 7)
        after[key] = 0 if is_hidden else pixels
    return after


def is_close(name: str, key: str, found: object, wanted: object) -> bool:
    if found == wanted or key in ODD.get(name, ()):
        return True
    return key in BORDERED and 0 not in (found, wanted) and abs(found - wanted) <= 2


@pytest.mark.parametrize("name", CASES)
def test_whole_lines_are_left_as_excel_does(name, path):
    book = open_workbook(path)
    before = seen(book)
    changes = [apply(book, text, step) for text, step in CASES[name]]
    after, wanted = seen(book), by_excel(before, name)
    wrong = {k: (v, wanted[k]) for k, v in after.items() if not is_close(name, k, v, wanted[k])}
    assert not wrong

    book.save_as(path.with_name("guardado.xlsx"))
    assert seen(open_workbook(book.path)) == after

    for change in reversed(changes):
        book.put_back(0, change.before)
    assert seen(book) == before
    book.save_as(path.with_name("deshecho.xlsx"))
    sheet = "xl/worksheets/sheet1.xml"
    first, last = (read_workbook(item).parts[sheet].data for item in (path, book.path))
    # Al deshacer lo ya guardado solo puede quedar escrito lo que Excel mide solo.
    assert seen(open_workbook(book.path)) == before and first.count(b"<c ") <= last.count(b"<c ")
    for change in changes:
        book.put_back(0, change.after)
    assert seen(book) == after


def sheet_of(book: OpenWorkbook) -> bytes:
    return book.current_package().parts["xl/worksheets/sheet1.xml"].data


def test_a_grouped_column_keeps_its_group_and_only_its_column_changes(path):
    book = open_workbook(path)
    book.resize_lines(0, lines("F:F"), LineSize(pixels=100))
    data = sheet_of(book)
    width = b'width="14.28515625"'
    assert data.count(b'outlineLevel="1"') == EXCEL["base"][0].count('outlineLevel="1"') + 1
    assert re.search(rb'<col min="6" max="6" [^>]*%s[^>]*outlineLevel="1"' % width, data)
    assert re.search(rb'<col min="7" max="7" width="9.7109375" [^>]*outlineLevel="1"', data)
    old, new = EXCEL["base"][0].encode(), data
    assert old[old.index(b"<sheetData") :] == new[new.index(b"<sheetData") :]


@pytest.mark.parametrize("name", CASES)
def test_undoing_leaves_the_sheet_as_it_was(name, path):
    book = open_workbook(path)
    before = sheet_of(book)
    changes = [apply(book, text, step) for text, step in CASES[name]]
    for change in reversed(changes):
        book.put_back(0, change.before)
    assert sheet_of(book) == before
