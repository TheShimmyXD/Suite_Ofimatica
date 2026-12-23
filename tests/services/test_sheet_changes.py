"""Nombre, orden, copia, visibilidad y color de las hojas en el archivo entero, contra Excel."""

from __future__ import annotations

import json
import re
from dataclasses import replace

import pytest

from domain.sheets.editing import EditError
from domain.sheets.styles import Color, ColorKind
from services.ooxml.package import CONTENT_TYPES, Package, Part
from services.ooxml.relations import read_relations
from services.ooxml.structure.sheet_changes import move, paint_tab, rename, show
from services.ooxml.structure.sheet_copy import duplicate
from services.ooxml.workbook_reader import read_tab_color, read_workbook_info
from services.ooxml.xml_names import MAIN
from tests.fixtures.sheets_summary import sheets_summary
from tests.services.test_structure_lines import FIXTURES, RX_RESULT, RX_WHOLE, open_book

BANK = json.loads((FIXTURES / "excel_sheets.json").read_text("utf-8"))
BOOKS = [name for name in BANK if name not in ("source", "names")]
CASES = [(book, case) for book in BOOKS for case in BANK[book]["cases"]]
RX_ARRAY = re.compile(r"\{[A-Z]+\d+:[A-Z]+\d+\}")
RX_COPIED_TABLE = re.compile(r"\bTabla([1-3])\d\b")

# Lo que Excel no lleva a la copia de una hoja y la suite sí: es parte de la hoja.
KEPT_HERE = {
    # Una columna oculta sin ancho propio, que en Excel queda a la vista y corre la forma de al lado.
    ("structure", "Hoja1 (2) columna 6"),
    ("structure", "Hoja1 (2) dibujo Forma 4"),
    ("drawings", "Hoja1 (2) columna 7"),
    # El orden que recuerda un filtro.
    ("structure", "Hoja1 (2) sortState B4"),
    ("structure", "Hoja1 (2) sortCondition B4"),
    ("activex", "Hoja1 (2) control B2+0+0 a D4+0+0"),
}


def apply(package: Package, case: str) -> Package:
    for step in case.split(" ;; "):
        name, what, *more = step.split(" > ")
        names = [sheet.name for sheet in read_workbook_info(package).sheets]
        index = names.index(name)
        if what == "nombre":
            package = rename(package, index, more[0])
        elif what == "mover":
            package = move(package, index, int(more[0]) - 1)
        elif what == "copiar":
            package, _ = duplicate(package, index)
        elif what in ("ocultar", "mostrar"):
            package = show(package, index, what == "mostrar")
        else:
            package = paint_tab(package, index, None if more[0] == "ninguno" else more[0])
    return package


def comparable(found: dict[str, str]) -> dict[str, str]:
    """Sin lo que Excel escribe de otra manera aunque nadie lo cambie, ni qué hoja queda a la vista."""
    kept = {}
    for place, text in found.items():
        if (
            place in ("al frente", "primera pestaña")
            or place.endswith("cajas de notas")
            and not text
        ):
            continue
        if "dibujo Boton1" in place:
            continue
        place = place.replace("regla x14", "regla").replace("regla expression", "regla")
        place = re.sub(r"regla (dataBar|colorScale|iconSet) ", "regla ", place)
        if "enlace" in place:
            text = text.replace("fuera", "enlace")
        if " regla " in place and "(" not in text and "!" not in text and ">" not in text:
            text = ""
        text = RX_WHOLE.sub(r"\1:\2", RX_RESULT.sub("", text)).replace(" elegida", "")
        # Unas comillas que no hacen falta, Excel las quita al guardar.
        text = re.sub(r"'(Hoja\d)'!", r"\1!", text)
        # El número de una tabla copiada depende de cuántas ha copiado Excel desde que se abrió.
        kept[RX_COPIED_TABLE.sub(r"Tabla\1#", place)] = RX_COPIED_TABLE.sub(r"Tabla\1#", text)
    return kept


@pytest.mark.parametrize(("book", "case"), CASES)
def test_the_book_is_left_as_excel_leaves_it(book, case):
    changes = BANK[book]["cases"][case]
    if "error" in changes:
        with pytest.raises(EditError):
            apply(open_book(book), case)
        return
    wanted = {k: v for k, v in {**BANK[book]["base"], **changes}.items() if v is not None}
    found = comparable(sheets_summary(apply(open_book(book), case)))
    wanted = comparable(wanted)
    different = {
        k: (found.get(k), wanted.get(k))
        for k in {**wanted, **found}
        if found.get(k) != wanted.get(k) and (book, k) not in KEPT_HERE
    }
    assert different == {}


@pytest.mark.parametrize(("book", "case"), CASES)
def test_every_part_is_declared_and_every_relation_leads_to_one(book, case):
    """Excel da por dañado un libro que nombra una parte que no está, o dos veces la misma."""
    if "error" in BANK[book]["cases"][case]:
        return
    found = apply(open_book(book), case)
    declared = re.findall(r'PartName="/([^"]+)"', found.parts[CONTENT_TYPES].data.decode())
    assert len(declared) == len(set(declared))
    assert set(declared) <= found.parts.keys()
    for name in found.parts:
        folder, _, file = name.rpartition("_rels/")
        if file.endswith(".rels"):
            links = read_relations(found, folder + file.removesuffix(".rels")).values()
            assert {link.target for link in links if not link.external} <= found.parts.keys()


def test_the_given_book_does_not_change_and_a_copy_shares_nothing_that_can_change():
    package = open_book("structure")
    before = dict(package.parts)
    found, place = duplicate(package, 0)
    assert package.parts == before
    assert place == 1
    sheet, copy = (read_workbook_info(found).sheets[i].part for i in (0, 1))
    own, copied = (
        {link.target for link in read_relations(found, part).values() if not link.external}
        for part in (sheet, copy)
    )
    assert len(own) == len(copied) == 3
    assert not own & copied


def test_copies_share_their_images():
    before = open_book("images")
    found, _ = duplicate(before, 0)
    media = [name for name in found.parts if "/media/" in name]
    assert media == [name for name in before.parts if "/media/" in name]


def test_only_the_book_and_that_sheet_change_when_it_is_hidden_or_painted():
    before = open_book("sheets")
    hidden, painted = show(before, 2, False), paint_tab(before, 2, "00B050")
    assert changed(before, hidden) == {"xl/workbook.xml"}
    assert changed(before, painted) == {"xl/worksheets/sheet3.xml"}


def changed(before: Package, after: Package) -> set[str]:
    names = before.parts.keys() | after.parts.keys()
    return {name for name in names if before.parts.get(name) != after.parts.get(name)}


def with_views(book: str) -> Package:
    """La hoja 1 al frente y elegida, como la deja Excel."""
    package = open_book("sheets")
    edits = {
        "xl/workbook.xml": ("<sheets>", f"<bookViews>{book}</bookViews><sheets>"),
        "xl/worksheets/sheet1.xml": (
            "<sheetData>",
            '<sheetViews><sheetView tabSelected="1" workbookViewId="0"/></sheetViews><sheetData>',
        ),
    }
    for name, (old, new) in edits.items():
        part = package.parts[name]
        text = part.data.decode().replace(old, new, 1)
        package.parts[name] = Part(text.encode(), part.date_time, part.compress_type)
    return package


@pytest.mark.parametrize(
    ("view", "steps", "wanted"),
    [
        ("<workbookView/>", "Hoja1 > ocultar", "Hoja2"),
        ("<workbookView/>", "Hoja2 > ocultar", "Hoja1"),
        ('<workbookView activeTab="4"/>', "Hoja5 > ocultar", "Hoja4"),
        ('<workbookView activeTab="4"/>', "Hoja5 > mover > 2", "Hoja5"),
        ('<workbookView activeTab="1"/>', "Hoja5 > mover > 1", "Hoja2"),
        ('<workbookView activeTab="1"/>', "Hoja1 > copiar", "Hoja2"),
    ],
)
def test_the_sheet_in_front_is_still_the_same_unless_it_is_hidden(view, steps, wanted):
    assert sheets_summary(apply(with_views(view), steps))["al frente"] == wanted


@pytest.mark.parametrize("steps", ["Hoja1 > ocultar", "Hoja1 > copiar"])
def test_never_two_sheets_are_chosen_at_once(steps):
    """Con dos elegidas, Excel escribe en las dos a la vez."""
    found = sheets_summary(apply(with_views("<workbookView/>"), steps))
    chosen = [place for place, text in found.items() if text.endswith("elegida")]
    assert chosen == ([] if "ocultar" in steps else ["Hoja1 pestaña"])


def test_a_view_that_names_a_sheet_that_is_not_there_does_not_stop_the_move():
    move(with_views('<workbookView activeTab="9"/>'), 0, 3)


def test_a_protected_book_keeps_its_sheets():
    package = open_book("sheets")
    part = package.parts["xl/workbook.xml"]
    text = part.data.decode().replace(
        "<sheets>", '<workbookProtection lockStructure="1"/><sheets>', 1
    )
    package.parts["xl/workbook.xml"] = Part(text.encode(), part.date_time, part.compress_type)
    for step in ("nombre > Otra", "mover > 3", "copiar", "ocultar", "color > FF0000"):
        with pytest.raises(EditError, match="protegido"):
            apply(package, f"Hoja1 > {step}")


def test_the_color_goes_first_and_the_rest_of_the_sheet_look_stays():
    """La norma pide tabColor antes que lo demás; en otro orden, Excel repara el libro."""
    package = open_book("sheets")
    part = package.parts["xl/worksheets/sheet2.xml"]
    old = '<sheetPr><tabColor rgb="FFFF0000"/>'
    look = '<sheetPr filterMode="1"><tabColor theme="4"/><pageSetUpPr fitToPage="1"/>'
    data = part.data.decode()
    assert old in data
    package.parts["xl/worksheets/sheet2.xml"] = Part(
        data.replace(old, look).encode(), part.date_time, part.compress_type
    )
    painted = paint_tab(package, 1, "00b050").parts["xl/worksheets/sheet2.xml"].data.decode()
    wanted = '<sheetPr filterMode="1"><tabColor rgb="FF00B050"/><pageSetUpPr fitToPage="1"/>'
    assert painted == data.replace(old, wanted)
    clean = paint_tab(package, 1, None).parts["xl/worksheets/sheet2.xml"].data.decode()
    assert clean == data.replace(old, '<sheetPr filterMode="1"><pageSetUpPr fitToPage="1"/>')


def test_a_copy_has_the_type_of_its_original():
    before = open_book("structure")
    found, _ = duplicate(before, 0)

    def types(package: Package, part: str) -> list[str]:
        text = package.parts[CONTENT_TYPES].data.decode()
        return re.findall(rf'PartName="/{part}\d+\.xml" ContentType="([^"]+)"', text)

    for part in ("xl/worksheets/sheet", "xl/drawings/drawing", "xl/charts/chart", "xl/comments"):
        assert len(types(found, part)) == len(types(before, part)) + 1
        assert set(types(found, part)) == set(types(before, part))


@pytest.mark.parametrize("color", ["", "rojo", "#FF0000", "FF0000FF"])
def test_a_color_is_checked(color):
    with pytest.raises(EditError):
        paint_tab(open_book("sheets"), 0, color)


def test_a_copied_table_never_takes_a_used_name_or_that_of_a_cell():
    package = open_book("table")
    for name, old, new in (
        ("xl/tables/table1.xml", '"Tabla1"', '"T_1"'),
        ("xl/worksheets/sheet1.xml", "Tabla1[", "T_1["),
    ):
        part = package.parts[name]
        text = part.data.decode().replace(old, new)
        package.parts[name] = Part(text.encode(), part.date_time, part.compress_type)
    part = package.parts["xl/workbook.xml"]
    names = '<definedNames><definedName name="T_13">1</definedName></definedNames></workbook>'
    text = part.data.decode().replace("</workbook>", names)
    package.parts["xl/workbook.xml"] = Part(text.encode(), part.date_time, part.compress_type)
    found, _ = duplicate(package, 0)
    assert "Hoja1 (2) tabla T_13_1" in sheets_summary(found)


def color_in(xml: str):
    old = open_book("sheets")
    part = read_workbook_info(old).sheets[0].part
    data = f'<worksheet xmlns="{MAIN[1:-1]}">{xml}'.encode()
    old.parts[part] = replace(old.parts[part], data=data)
    return read_tab_color(old, part)


def test_the_tab_color_is_read_from_the_start_of_the_sheet():
    end = "<sheetData/></worksheet>"
    look = '<sheetPr><tabColor theme="4" tint="0.5"/></sheetPr>'
    assert color_in(look + end) == Color(ColorKind.THEME, 4, 0.5)
    assert color_in("<sheetPr/>" + end) is None
    # Después de las celdas no vale, y no hay que leerlas para saberlo.
    assert color_in("<sheetData/>" + look + "</worksheet>") is None
    assert color_in("<sheetPr><tabColor") is None
