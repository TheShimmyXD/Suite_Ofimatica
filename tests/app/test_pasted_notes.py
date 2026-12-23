"""Las notas que van con lo pegado: cuáles, con qué caja, y al deshacer (excel_pasted_notes.json)."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from app.annotations import SheetAnnotations
from app.pasting import Paste
from app.workbooks import EditError, OpenWorkbook, WorkbookFileError, open_workbook
from domain.sheets.filling import FillKind
from domain.sheets.pasting import PasteKind
from domain.sheets.references import Area, column_letters
from paths import FIXTURES_DIR
from services.ooxml.annotation_reader import boxes_part
from services.ooxml.package import CONTENT_TYPES, Package
from tests.services.test_excel_copying import place

BANK = json.loads(Path("tests/fixtures/excel_pasted_notes.json").read_text("utf-8"))["cases"]
KINDS = {
    "todo": PasteKind.ALL,
    "valores": PasteKind.VALUES,
    "formulas": PasteKind.FORMULAS,
    "formatos": PasteKind.FORMATS,
}
BOXES = "xl/drawings/vmlDrawing1.vml"
# Al copiar la columna, Excel lleva también su ancho, y con él corre las otras cajas (LIMITES).
WIDTHS = "Hoja1 > pegar > B:B > K:K"


def opened(folder: Path, name: str = "notes") -> OpenWorkbook:
    return open_workbook(shutil.copy(FIXTURES_DIR / f"{name}.xlsx", folder / "libro.xlsx"))


def boxes(book: OpenWorkbook) -> dict[str, list[str]]:
    """Las cajas de cada hoja en el orden del dibujo: su celda y su ancla."""
    package, found = book.current_package(), {}
    for info in book.info.sheets:
        if name := boxes_part(package, info.part):
            text = package.parts[name].data.decode()
            found[info.name] = [
                f"{column_letters(int(column) + 1)}{int(row) + 1}: {anchor}"
                for anchor, row, column in re.findall(
                    r"<x:Anchor>([^<]*)</x:Anchor>.*?<x:Row>(\d+)</x:Row>"
                    r"\s*<x:Column>(\d+)</x:Column>",
                    text,
                    re.DOTALL,
                )
            ]
    return found


def texts(book: OpenWorkbook, index: int = 0) -> dict[str, str]:
    notes = book.annotations.of_sheet(index).notes
    return {f"{column_letters(note.column)}{note.row}": note.text for note in notes}


def do(book: OpenWorkbook, step: str) -> tuple[int, object]:
    sheet, what, source, *more = step.split(" > ")
    names = [info.name for info in book.info.sheets]
    index, area = names.index(sheet), place(source)[1]
    if what == "nota":
        book.annotations.write(index, (area.top, area.left), more[0])
        return index, None
    if what == "rellenar":
        return index, book.fill_cells(index, area, Area.parse(more[0]), FillKind.NORMAL)
    if what == "abajo":
        return index, book.repeat_first(index, area, is_down=True)
    name, _, target = more[0].rpartition("!")
    kind, _, turn = (more[1] if len(more) > 1 else "todo").partition(" ")
    paste = Paste(index, area, KINDS[kind], bool(turn))
    index = names.index(name or sheet)
    return index, book.paste_cells(index, place(target)[1], paste)


@pytest.mark.parametrize("case", [case for case in BANK if case not in ("nada", WIDTHS)])
def test_notes_and_their_boxes_are_as_in_excel(case: str, tmp_path: Path) -> None:
    book = opened(tmp_path)
    steps = case.split(" ;; ")
    for step in steps[:-1]:
        do(book, step)
    before, parts = boxes(book), book.current_package().parts
    index, change = do(book, steps[-1])
    after = boxes(book)
    assert after == BANK[case]
    book.put_back(index, change.before)
    assert boxes(book) == before
    assert book.current_package().parts == parts
    book.put_back(index, change.after)
    assert boxes(book) == after


def test_the_pasted_note_says_the_same_and_the_covered_one_is_gone(tmp_path: Path) -> None:
    book = opened(tmp_path)
    book.paste_cells(0, Area.parse("E5"), Paste(0, Area.parse("B2")))
    found = texts(book)
    assert found["E5"] == found["B2"] == "Prueba:\nRevisar esta cifra"
    assert set(found) == {"B2", "G3", "E5", "C12"}


def test_notes_pasted_over_themselves_come_from_what_was_there(tmp_path: Path) -> None:
    book = opened(tmp_path)
    book.annotations.write(0, (3, 2), "la segunda")
    book.paste_cells(0, Area.parse("B3"), Paste(0, Area.parse("B2:B4")))
    found = texts(book)
    assert (found["B2"], found["B3"], found["B4"]) == (found["B2"], found["B2"], "la segunda")


def test_the_first_note_of_a_sheet_is_undone_after_saving(tmp_path: Path) -> None:
    book = opened(tmp_path, "copying")
    book.annotations.write(1, (1, 1), "una")
    book.save()
    before = book.on_disk.parts
    change = book.paste_cells(0, Area.parse("D20"), Paste(1, Area.parse("A1")))
    book.save()
    assert texts(open_workbook(book.path)) == {"D20": "una"}
    book.put_back(0, change.before)
    book.save()
    again = open_workbook(book.path)
    assert texts(again) == {}
    assert again.on_disk.parts.keys() == before.keys()
    assert again.on_disk.parts[CONTENT_TYPES] == before[CONTENT_TYPES]
    book.put_back(0, change.after)
    book.save()
    assert texts(open_workbook(book.path)) == {"D20": "una"}


def test_the_last_notes_covered_come_back(tmp_path: Path) -> None:
    book = opened(tmp_path)
    # Así las de Hoja1 no son las últimas de la lista de tipos, a donde irían al declararlas.
    book.annotations.write(2, (1, 1), "otra")
    parts = book.current_package().parts
    change = book.paste_cells(0, Area.parse("B2:H12"), Paste(1, Area.parse("A5:G15")))
    assert texts(book) == {} and "Hoja1" not in boxes(book)
    book.put_back(0, change.before)
    assert book.current_package().parts == parts
    book.put_back(0, change.after)
    book.save()
    assert texts(open_workbook(book.path)) == {}
    book.put_back(0, change.before)
    assert set(texts(book)) == {"B2", "G3", "E5", "C12"}
    book.save()
    assert set(texts(open_workbook(book.path))) == {"B2", "G3", "E5", "C12"}


def test_replies_stop_only_the_paste_that_touches_notes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = opened(tmp_path)
    notes = book.annotations.of_sheet(0).notes
    locked = SheetAnnotations(notes, (), "La hoja tiene comentarios con respuestas.")
    monkeypatch.setattr(
        book.annotations, "of_sheet", lambda index: SheetAnnotations() if index else locked
    )
    with pytest.raises(EditError, match="respuestas"):
        book.paste_cells(1, Area.parse("J20"), Paste(0, Area.parse("B2")))
    monkeypatch.setattr(book.annotations, "of_sheet", lambda _: locked)
    for source, target in (("B2", "J20"), ("A1", "E5")):
        with pytest.raises(EditError, match="respuestas"):
            book.paste_cells(0, Area.parse(target), Paste(0, Area.parse(source)))
    assert not book.has_changes
    book.paste_cells(0, Area.parse("J20"), Paste(0, Area.parse("A1")))
    book.paste_cells(0, Area.parse("E5"), Paste(0, Area.parse("B2"), PasteKind.VALUES))


def test_too_many_notes_are_refused_before_writing(tmp_path: Path) -> None:
    book = opened(tmp_path)
    with pytest.raises(EditError, match="5 000"):
        book.paste_cells(0, Area.parse("J1:J5001"), Paste(0, Area.parse("B2")))
    assert not book.has_changes


def test_a_note_with_a_picture_does_not_go_to_another_sheet(tmp_path: Path) -> None:
    book = opened(tmp_path)
    change_box(book, rb"<v:fill ", b'<v:fill o:relid="rId1" ')
    with pytest.raises(EditError, match="imagen de fondo"):
        book.paste_cells(1, Area.parse("D4"), Paste(0, Area.parse("B2")))
    book.paste_cells(0, Area.parse("D4"), Paste(0, Area.parse("B2")))


def change_box(book: OpenWorkbook, pattern: bytes, new: bytes) -> None:
    """Cambia el dibujo de las notas como si el archivo viniera así."""
    package = book._content.package
    part = package.parts[BOXES]
    data, count = re.subn(pattern, new, part.data, count=1, flags=re.DOTALL)
    assert count == 1
    book._content.package = Package({**package.parts, BOXES: replace(part, data=data)})


def test_a_box_that_only_says_its_size_keeps_it(tmp_path: Path) -> None:
    book = opened(tmp_path)
    change_box(book, rb"<x:Anchor>[^<]*</x:Anchor>", b"")
    change_box(book, rb"width:108pt;height:60pt", b"width:200px;height:100px")
    book.paste_cells(1, Area.parse("D20"), Paste(0, Area.parse("B2")))
    note = book.annotations.of_sheet(1).notes[0]
    assert note.box.corners is not None
    assert book.annotations.box_size(1, note) == (200, 100)


def test_a_note_without_a_box_is_pasted_without_one(tmp_path: Path) -> None:
    book = opened(tmp_path)
    change_box(book, rb"<v:shape .*?</v:shape>", b"")
    book.paste_cells(1, Area.parse("D20"), Paste(0, Area.parse("B2")))
    assert texts(book, 1) == {"D20": "Prueba:\nRevisar esta cifra"}
    assert book.annotations.of_sheet(1).notes[0].box is None


def test_a_paste_that_fails_with_its_notes_leaves_the_sheet_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = opened(tmp_path)

    def fail(*_: object) -> None:
        raise WorkbookFileError("no se pudo")

    monkeypatch.setattr(book.annotations, "with_notes", fail)
    with pytest.raises(WorkbookFileError):
        book.paste_cells(0, Area.parse("J20"), Paste(0, Area.parse("B2:H4")))
    assert book.sheet(0).cell(20, 10) is None
    assert [str(area) for area in book.sheet(0).merged] == ["G3:H4"]
    assert not book.has_changes


def test_undoing_does_not_bring_back_types_dropped_when_saving(tmp_path: Path) -> None:
    book = opened(tmp_path, "copying")
    book.annotations.write(1, (1, 1), "una")
    change = book.paste_cells(0, Area.parse("D20"), Paste(1, Area.parse("A1")))
    package = book._content.package
    line = rb'<Override PartName="/xl/styles.xml"[^>]*>'
    types = package.parts[CONTENT_TYPES]
    fewer = replace(types, data=re.sub(line, b"", types.data))
    assert fewer != types
    book._content.package = Package({**package.parts, CONTENT_TYPES: fewer})
    book.put_back(0, change.before)
    after = book._content.package.parts[CONTENT_TYPES].data
    assert b"styles.xml" not in after and after.count(b"comments") == 2
