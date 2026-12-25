"""Lo que una hoja protegida rechaza y lo que deja, comparado con el Excel de la VM."""

from __future__ import annotations

import json

import pytest

from app.clipboard import ClipboardDesk
from app.desk import WorkbookDesk
from app.desk_views import Spot
from app.line_sizes import LineSize
from app.pasting import Paste
from app.protection import ProtectedSheetError, unprotect
from app.validation import ValidationBook
from domain.sheets.editing import EditError
from domain.sheets.filling import FillKind
from domain.sheets.formatting import FormatChange
from domain.sheets.merging import Merge
from domain.sheets.pasting import PasteKind
from domain.sheets.references import MAX_COLUMN, MAX_ROW, Area
from domain.sheets.shifting import Shift
from domain.validation.rules import CheckKind
from paths import FIXTURES_DIR
from services.files.workbook_files import read_workbook
from tests.app.test_desk_editing import desk_for
from tests.fixtures.protected_book import SHEETS

BANK = json.loads((FIXTURES_DIR.parent / "excel_protection.json").read_text(encoding="utf-8"))
NAMES = list(SHEETS)
# Lo que la suite no tiene (poner enlaces), lo que decide la ventana (Ctrl+Enter) y un rango con
# su propia clave, que Excel pide y la suite todavía no.
SKIPPED = {"^%k", "9^{ENTER}"}
KEYED = [
    case
    for case in BANK["teclas"]
    if not SKIPPED & set(case[2]) and case[:3] != ["Rangos", "B3", ["9"]]
]
KINDS = {
    "-4104": PasteKind.ALL,
    "-4163": PasteKind.VALUES,
    "-4123": PasteKind.FORMULAS,
    "-4122": PasteKind.FORMATS,
}
# Por COM el destino es E2 y no su combinada: con teclas se elige entera. Y rellenar C3 desde C2
# sin contarla no se puede ni por COM ni arrastrando.
PASTED = [
    case
    for case in BANK["pegado"]
    if case[1:4] not in (["A2", "E2", "-4104"], ["C2", "C3", "relleno"])
]


@pytest.fixture
def desk(tmp_path) -> WorkbookDesk:
    desk = desk_for("protected.xlsx", tmp_path)
    desk.recalculate()
    return desk


def area_of(text: str) -> Area:
    first, _, last = text.partition(":")
    if first.isdigit():
        return Area(int(first), 1, int(last), MAX_COLUMN)
    if first.isalpha():
        found = Area.parse(f"{first}1:{last}1")
        return Area(1, found.left, MAX_ROW, found.right)
    return Area.parse(text)


def press(desk: WorkbookDesk, index: int, area: Area, step: str) -> None:
    """Lo que la ventana le pide al escritorio con esas teclas."""
    clipboard, spot = ClipboardDesk(desk), Spot(area.top, area.left)
    is_column = area.bottom == MAX_ROW
    rows = Area(area.top, 1, area.bottom, MAX_COLUMN)
    columns = Area(1, area.left, MAX_ROW, area.right)
    if step in ("9", "9~", "=1", " "):
        desk.edit(index, *(spot.row, spot.column), step.removesuffix("~"))
    elif step == "{F2}":
        if locked := desk.entry(index, spot.row, spot.column).locked:
            raise ProtectedSheetError(locked)
    elif step in ("{DEL}", "{BS}"):
        desk.clear(index, area)
    elif step == "^n":
        desk.format(index, area, FormatChange(bold=True))
    elif step in ("^0", "^9"):
        lines, of_rows = (rows, True) if step == "^9" else (columns, False)
        size = LineSize(hidden=True, of_rows=of_rows)
        desk.change(index, lambda book: book.resize_lines(index, lines, size))
    elif step in ("^{+}", "^-"):
        first = area.left if is_column else area.top
        desk.change_lines(index, Shift(first, 1, deletes=step == "^-", by_columns=is_column))
    elif step in ("^j", "^d"):
        clipboard.repeat(index, area, is_down=step == "^j")
    elif step == "+{F2}":
        desk.write_note(index, spot, "Nueva")
    elif step == "%=":
        desk.auto_sum(index, area, spot)
    else:
        raise AssertionError(step)


def is_refused(desk: WorkbookDesk, index: int, spot: str, steps: list[str]) -> bool:
    area = area_of(spot)
    clipboard = ClipboardDesk(desk)
    try:
        if steps[0] == "^c":
            step = 1 if "{RIGHT}" in steps[1] else -1
            target = Area(area.top, area.left + step, area.top, area.left + step)
            clipboard.paste(index, target, Paste(index, area))
        elif steps[0] == "^x":
            # Excel no deja ni cortar; la suite lo dice al pegar. C5 es libre.
            clipboard.cut(index, area, index, Area.parse("C5"))
        else:
            for step in steps:
                press(desk, index, area, step)
    except ProtectedSheetError:
        return True
    return False


@pytest.mark.parametrize("case", KEYED, ids=lambda case: " ".join([*case[:2], *case[2]]))
def test_the_same_keys_are_refused(case: list, desk: WorkbookDesk) -> None:
    name, spot, steps, seen, end = case
    has_alert = any(step and "title" in step for step in seen)
    # Lo que Excel tiene apagado no avisa: la hoja queda igual.
    is_off = end != "escribiendo" and not end["changed"] and steps != ["^x"]
    index = NAMES.index(name)
    before = shown(desk, index)
    assert is_refused(desk, index, spot, steps) is (has_alert or is_off)
    if has_alert or is_off:
        assert shown(desk, index) == before
        assert not desk.current().state.can_undo


def shown(desk: WorkbookDesk, index: int) -> list:
    layout = desk.layout(index)
    return [desk.cells(index, Area(1, 1, 12, 12)), layout.column_bands, layout.row_bands]


def looks(desk: WorkbookDesk, index: int, area: Area) -> list[list[bool]]:
    def read(book):
        sheet = book.sheet(index)
        found = [
            book.info.styles[sheet.style_at(row, column)]
            for row in range(area.top, area.bottom + 1)
            for column in range(area.left, area.right + 1)
        ]
        return [[style.is_locked, style.is_hidden, bool(style.font.bold)] for style in found]

    return desk.read(index, read)


def above(desk: WorkbookDesk, index: int, area: Area) -> dict:
    """Lo que lleva encima la última celda: cuántas reglas y de qué tipo es su validación."""
    row, column = area.bottom, area.right
    spot = Area(row, column, row, column)

    def read(book):
        rules = [
            rule
            for rule in book._content.rules(index).rules
            if any(one.contains(spot) for one in rule.areas)
        ]
        rule = ValidationBook().rule(book, index, (row, column))
        kinds = {CheckKind.WHOLE: 1, CheckKind.DECIMAL: 2}
        return {"rules": len(rules), "validation": rule and kinds[rule.kind]}

    return desk.read(index, read)


@pytest.mark.parametrize("case", PASTED, ids=lambda case: " ".join(case[:4]))
def test_pasted_cells_stay_as_free_as_they_were(case: list, desk: WorkbookDesk) -> None:
    name, source, target, how, error, _value, marks, carried = case
    index, clipboard = NAMES.index(name), ClipboardDesk(desk)
    origin, area = Area.parse(source), Area.parse(target)
    before = shown(desk, index)
    try:
        if how == "cortar":
            clipboard.cut(index, origin, index, area)
        elif how == "relleno":
            clipboard.fill(index, origin, area, FillKind.NORMAL)
        else:
            clipboard.paste(index, area, Paste(index, origin, KINDS[how]))
    except ProtectedSheetError:
        assert error
        assert shown(desk, index) == before
        return
    assert not error
    *wanted, (_, is_origin_locked, is_origin_bold) = marks
    assert looks(desk, index, area) == wanted
    is_locked, _, is_bold = looks(desk, index, origin)[0]
    assert (is_locked, is_bold) == (is_origin_locked, is_origin_bold)
    assert above(desk, index, area) == carried
    desk.undo()
    assert shown(desk, index) == before


@pytest.mark.parametrize("case", BANK["claves"], ids=lambda case: f"{case[0]} {case[1]}")
def test_the_same_passwords_open(case: list, desk: WorkbookDesk) -> None:
    name, password, stays, _error = case
    index = NAMES.index(name)
    try:
        desk.restructure(index, lambda book: unprotect(book, index, password or ""))
    except EditError:
        assert stays
        assert desk.layout(index).protection is not None
        return
    assert not stays
    assert desk.layout(index).protection is None


STEPS = {
    "{RIGHT}": (0, 1), "{TAB}": (0, 1), "{LEFT}": (0, -1), "+{TAB}": (0, -1),
    "{DOWN}": (1, 0), "~": (1, 0), "{UP}": (-1, 0),
}  # fmt: skip
# Donde se eligen las bloqueadas, las flechas y Enter van a la de al lado: solo Tab busca una libre.
MOVED = [
    case
    for case in BANK["mover"]
    if case[2][0] in STEPS and (case[0] == "SinElegir" or "TAB" in case[2][0])
]


@pytest.mark.parametrize("case", MOVED, ids=lambda case: " ".join([*case[:2], *case[2]]))
def test_keys_go_to_the_same_free_cell(case: list, desk: WorkbookDesk) -> None:
    name, spot, (key,), wanted = case
    index, start = NAMES.index(name), Area.parse(spot)
    found = desk.read(
        index,
        lambda book: desk.protection.step(book, index, (start.top, start.left), *STEPS[key]),
    )
    end = Area.parse(wanted)
    assert found == (end.top, end.left)


def test_the_file_keeps_what_excel_keeps(desk: WorkbookDesk, tmp_path) -> None:
    """Sin tocarla, la protección queda idéntica; al quitarla, como la deja Excel."""
    import re

    from tests.fixtures.protected_book import OLD_PASSWORD, PASSWORD

    def tags(path) -> dict[str, str]:
        parts = read_workbook(path).parts
        rx = re.compile(r"<sheetProtection[^>]*>|<protectedRange.*</protectedRanges>")
        return {
            name: "".join(rx.findall(parts[f"xl/worksheets/sheet{number}.xml"].data.decode()))
            for number, name in enumerate(NAMES, 1)
        }

    def attributes(text: str) -> list[list[str]]:
        return [sorted(re.findall(r'\w+="[^"]*"', tag)) for tag in re.findall("<[^>]*>", text)]

    original = tags(FIXTURES_DIR / "protected.xlsx")
    desk.edit(0, 2, 3, "9")
    desk.save_as(tmp_path / "uno.xlsx")
    assert tags(tmp_path / "uno.xlsx") == original
    passwords = {"Clave": PASSWORD, "ClaveVieja": OLD_PASSWORD}
    for index, name in enumerate(NAMES):
        password = passwords.get(name, "")
        desk.restructure(index, lambda book, i=index, p=password: unprotect(book, i, p))
    desk.save_as(tmp_path / "dos.xlsx")
    left = BANK["etiqueta"]["unprotected"]
    for name, text in tags(tmp_path / "dos.xlsx").items():
        assert attributes(text) == attributes(left[name]), name


def test_a_locked_cell_is_refused_even_with_the_same_text(desk: WorkbookDesk) -> None:
    with pytest.raises(ProtectedSheetError):
        desk.edit(0, 2, 2, "2")


def test_cells_are_not_merged_in_a_protected_sheet(desk: WorkbookDesk) -> None:
    """Excel apaga el botón aunque la hoja lo permita todo."""
    index = NAMES.index("Todo")
    before = shown(desk, index)
    with pytest.raises(ProtectedSheetError):
        desk.merge(index, Area.parse("C5:C6"), Merge.MERGE)
    assert shown(desk, index) == before


def test_unprotecting_can_be_undone(desk: WorkbookDesk) -> None:
    index = NAMES.index("Cerrada")
    desk.restructure(index, lambda book: unprotect(book, index, ""))
    desk.edit(index, 2, 2, "9")
    desk.undo()
    desk.undo()
    with pytest.raises(ProtectedSheetError):
        desk.edit(index, 2, 2, "9")
    assert not desk.current().state.unsaved


def test_the_bar_does_not_show_a_hidden_formula(desk: WorkbookDesk) -> None:
    hidden, free = desk.entry(0, 4, 2), desk.entry(0, 3, 2)
    assert (hidden.text, hidden.is_hidden) == ("", True)
    assert (free.text, free.is_hidden) == ("=B2+1", False)
    # Sin protección, la marca no esconde nada.
    assert desk.entry(NAMES.index("Restos"), 4, 2).text == "=B2*2"
