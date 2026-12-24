"""Escribir en una celda con validación: qué queda en el libro y qué se avisa."""

from __future__ import annotations

import pytest

from app.desk import WorkbookDesk
from app.validation_desk import ValidationDesk, Written
from domain.sheets.references import Area
from tests.app.test_desk_editing import desk_for, shown

TYPED, LISTED = 1, 2


@pytest.fixture
def desk(tmp_path) -> WorkbookDesk:
    return desk_for("validated.xlsx", tmp_path)


@pytest.fixture
def rules(desk) -> ValidationDesk:
    return ValidationDesk(desk)


def spot(reference: str) -> tuple[int, int]:
    area = Area.parse(reference)
    return area.top, area.left


def write(rules: ValidationDesk, reference: str, text: str, sheet: int = TYPED) -> Written:
    return rules.write(sheet, spot(reference), text)


def test_what_is_admitted_is_written_like_any_edit(desk, rules):
    written = write(rules, "B2", "5")
    assert written.alert is None and str(written.edited.area) == "B2"
    assert (shown(desk, "B2", TYPED), written.edited.state.can_undo) == ("5", True)


def test_what_is_refused_leaves_the_book_as_it_was(desk, rules):
    desk.edit(TYPED, 2, 7, "=B2*10")
    desk.undo()
    desk.redo()
    before = desk.current().state
    written = write(rules, "B2", "9")
    assert (written.edited, written.alert.severity) == (None, "stop")
    # También vuelve lo que dependía de la celda.
    assert (shown(desk, "B2", TYPED), shown(desk, "G2", TYPED)) == ("3", "30")
    assert desk.current().state == before


def test_a_refused_first_edit_leaves_nothing_to_save_or_undo(desk, rules):
    assert write(rules, "B2", "9").alert is not None
    state = desk.current().state
    assert not (state.unsaved or state.can_undo or state.can_redo)


def test_a_refused_text_does_not_forget_what_was_undone(desk, rules):
    write(rules, "B2", "5")
    desk.undo()
    write(rules, "B2", "9")
    desk.redo()
    assert shown(desk, "B2", TYPED) == "5"


def test_a_formula_is_judged_by_its_result(desk, rules):
    assert write(rules, "B2", "=5+4").alert is not None
    assert write(rules, "B2", "=5+1").edited is not None
    assert shown(desk, "B2", TYPED) == "6"


def test_writing_the_same_that_was_wrong_is_refused_too(desk, rules):
    # B3 ya traía un 9: Excel avisa al entrar y dar Enter, aunque no se cambie nada.
    assert write(rules, "B3", "9").alert.title == "Ojo"
    assert write(rules, "B3", "9,0").alert is not None
    assert shown(desk, "B3", TYPED) == "9"


def test_an_accepted_text_is_written_without_asking(desk, rules):
    assert write(rules, "B4", "9").alert.severity == "warning"
    written = rules.write(TYPED, spot("B4"), "9", accepted=True)
    assert written.alert is None and shown(desk, "B4", TYPED) == "9"


def test_clearing_does_not_ask(desk):
    desk.edit(TYPED, 10, 2, "5")
    desk.clear(TYPED, Area.parse("B10"))
    assert shown(desk, "B10", TYPED) == ""


def test_the_arrow_the_message_and_the_items(rules):
    assert rules.cell_view(LISTED, spot("B2")).has_list
    assert rules.cell_view(LISTED, spot("B12")) is None
    assert rules.cell_view(TYPED, spot("B9")).title == "Cantidad"
    choices = rules.choices(LISTED, spot("B2"))
    assert (choices.items, choices.picked) == (["uno", "dos", "tres"], 1)


def test_a_list_follows_the_cell_it_names(desk, rules):
    # B7 ofrece INDIRECT(A7).
    before = rules.choices(LISTED, spot("B7")).items
    desk.edit(LISTED, 7, 1, "Fila")
    assert rules.choices(LISTED, spot("B7")).items == ["abc", "5", "10"] != before
