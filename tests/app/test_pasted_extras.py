"""Reglas, validaciones y enlaces de lo pegado: guardar, deshacer y lo que se ve."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from app.pasting import Paste
from app.workbooks import OpenWorkbook, open_workbook
from domain.sheets.merging import Merge
from domain.sheets.pasting import PasteKind
from domain.sheets.references import MAX_ROW, Area
from paths import FIXTURES_DIR
from services.ooxml.relations import read_relations
from services.ooxml.sheet_tail import read_tail
from services.ooxml.structure.sheet_parts import areas_of
from services.ooxml.xml_tree import Node


def opened(name: str, folder: Path) -> OpenWorkbook:
    return open_workbook(shutil.copy(FIXTURES_DIR / f"{name}.xlsx", folder / "libro.xlsx"))


def nodes(book: OpenWorkbook, index: int, kind: str) -> list[Node]:
    package = book.current_package()
    tail = read_tail(package.parts[book.info.sheets[index].part].data)
    return [node for node in tail.root.walk() if node.local == kind]


def paste(
    book: OpenWorkbook, source: str, target: str, to: int = 0, kind: PasteKind = PasteKind.ALL
) -> object:
    return book.paste_cells(to, Area.parse(target), Paste(0, Area.parse(source), kind))


def test_pasted_rule_is_seen_at_once_and_stops_being_seen_when_undone(tmp_path: Path) -> None:
    book = opened("copying", tmp_path)
    book.recalculate()
    change = paste(book, "A2:B5", "J2")
    book.recalculate()
    area = Area.parse("J2:J5")
    # La regla pide $B > 50, y la columna B vale 20, 40, 60 y 80.
    assert set(book.met_rules(0, area)) == {(4, 10), (5, 10)}
    book.put_back(0, change.before)
    book.recalculate()
    assert book.met_rules(0, area) == {}


def test_undoing_after_saving_brings_the_old_rules_back(tmp_path: Path) -> None:
    book = opened("structure", tmp_path)
    before = read_tail(book.on_disk.parts[book.info.sheets[0].part].data).to_bytes()
    change = paste(book, "B2:D9", "J20")
    book.save()
    assert not book.has_changes
    book.put_back(0, change.before)
    book.save()
    again = open_workbook(book.path)
    part = again.info.sheets[0].part
    assert read_tail(again.on_disk.parts[part].data).to_bytes() == before


def test_merged_cells_saved_in_between_are_not_lost_when_undoing(tmp_path: Path) -> None:
    book = opened("copying", tmp_path)
    change = paste(book, "A2:B3", "G2")
    book.save()
    assert book.sheet(0).merged == []
    book.put_back(0, change.before)
    book.save()
    again = open_workbook(book.path)
    assert [str(area) for area in again.sheet(0).merged] == ["G2:H3"]
    assert not nodes(again, 0, "conditionalFormatting")[1:]


def test_merged_cells_split_after_undoing_a_saved_paste_do_not_come_back(tmp_path: Path) -> None:
    book = opened("copying", tmp_path)
    change = paste(book, "A2:B3", "G2")
    book.save()
    book.put_back(0, change.before)
    book.merge_cells(0, Area.parse("G2:H3"), Merge.SPLIT)
    book.save()
    assert open_workbook(book.path).sheet(0).merged == []


def test_redoing_brings_back_the_address_of_a_link(tmp_path: Path) -> None:
    book = opened("structure", tmp_path)
    part = book.info.sheets[2].part
    change = paste(book, "D4:D9", "J4", 2)
    relations = read_relations(book.current_package(), part)
    book.put_back(2, change.before)
    assert read_relations(book.current_package(), part) != relations
    book.put_back(2, change.after)
    assert read_relations(book.current_package(), part) == relations


def test_rule_that_leaves_the_sheet_enters_by_the_other_side(tmp_path: Path) -> None:
    # Medido en Excel 2024, 2026-12-23: AO1 compara la última fila de la hoja con la primera.
    book = opened("rules", tmp_path)
    book.recalculate()
    book.paste_cells(1, Area.parse("AO1"), Paste(1, Area.parse("AO2")))
    book.recalculate()
    spot = Area.parse("AO1")
    assert not book.met_rules(1, spot)
    first = book.sheet(1).cell(1, 1).value
    book.set_cell(1, MAX_ROW, 1, first)
    book.set_cell(1, 2, 1, first)
    book.recalculate()
    # La fórmula está escrita para AO1; AO2, que compara A1 con A2, la lee desde ahí.
    assert book.met_rules(1, Area.parse("AO1:AO2")).keys() == {(1, 41), (2, 41)}


def test_nothing_to_carry_is_not_a_change_of_the_rules(tmp_path: Path) -> None:
    book = opened("copying", tmp_path)
    assert paste(book, "A10:B12", "J30").before.extras is None


def test_pasted_bar_has_its_own_name_in_both_places(tmp_path: Path) -> None:
    book = opened("structure", tmp_path)
    for target, to in (("J4", 0), ("L4", 0), ("J4", 1)):
        paste(book, "D4:D9", target, to)
    for index, count in ((0, 3), (1, 1)):
        plain = [node.text for node in nodes(book, index, "id")]
        extended = [n.get("id") for n in nodes(book, index, "cfRule") if n.get("id")]
        assert sorted(plain) == sorted(extended)
        assert len(set(plain)) == len(plain) == count


def test_pasted_rules_go_after_the_others_and_priorities_do_not_double(tmp_path: Path) -> None:
    book = opened("structure", tmp_path)
    old = {int(n.get("priority")) for n in nodes(book, 0, "cfRule") if n.get("priority")}
    for row in range(20, 60, 10):
        paste(book, "B2:D9", f"J{row}")
    found = [int(n.get("priority")) for n in nodes(book, 0, "cfRule") if n.get("priority")]
    assert len(set(found)) == len(found)
    assert max(found) == max(old) + len(found) - len(old)


def test_link_to_a_page_goes_to_another_sheet_with_its_address(tmp_path: Path) -> None:
    book = opened("structure", tmp_path)
    paste(book, "D4:D9", "J4", 1)
    paste(book, "D4:D9", "L4", 1)
    package, parts = book.current_package(), [sheet.part for sheet in book.info.sheets]
    addresses = [
        {r.target for r in read_relations(package, part).values() if r.external}
        for part in parts[:2]
    ]
    assert addresses[0] == addresses[1] != set()
    links = nodes(book, 1, "hyperlink")
    assert [link.get("ref") for link in links] == ["C3", "J5:J6", "L5:L6"]
    # Los dos pegados usan la misma relación.
    external = [r.target for r in read_relations(package, parts[1]).values() if r.external]
    assert len(external) == len(set(external))


def test_only_values_leaves_everything_the_target_had(tmp_path: Path) -> None:
    book = opened("copying", tmp_path)
    before = [n.to_bytes() for n in nodes(book, 0, "worksheet")]
    change = paste(book, "D10:E12", "A2", kind=PasteKind.VALUES)
    assert change.before.extras is None
    assert [n.to_bytes() for n in nodes(book, 0, "worksheet")] == before


def test_what_is_not_touched_stays_byte_by_byte(tmp_path: Path) -> None:
    book = opened("structure", tmp_path)
    part = book.info.sheets[0].part
    old = read_tail(book.current_package().parts[part].data).root
    paste(book, "B6", "J20")
    new = read_tail(book.current_package().parts[part].data).root
    kept = {node.to_bytes() for node in new.children}
    for node in old.children:
        if node.local not in ("dataValidations", "hyperlinks"):
            assert node.to_bytes() in kept, node.local


def test_no_list_is_left_empty_and_counts_match(tmp_path: Path) -> None:
    book = opened("copying", tmp_path)
    # J1:N30 está vacía: pegarla encima quita la regla, la validación y el enlace.
    paste(book, "M1:Q20", "A1")
    kinds = {n.local for n in nodes(book, 0, "worksheet")[0].children}
    assert not kinds & {"conditionalFormatting", "dataValidations", "hyperlinks", "extLst"}
    book = opened("structure", tmp_path)
    paste(book, "B6", "J20", 1)
    lists = nodes(book, 1, "dataValidations")
    assert lists
    assert all(int(item.get("count")) == len(item.children) for item in lists)
    pasted = [n for n in nodes(book, 1, "dataValidation") if str(areas_of(n)[0]) == "J20"]
    assert len(pasted) == 1


@pytest.mark.parametrize("name", ["copying", "structure", "rules"])
def test_undoing_leaves_the_book_as_it_was(name: str, tmp_path: Path) -> None:
    book = opened(name, tmp_path)
    changes = [(1, paste(book, "A1:H12", "D3", 1)), (0, paste(book, "A1:C9", "B2"))]
    assert book.has_changes
    for index, change in reversed(changes):
        book.put_back(index, change.before)
    assert not book.has_changes
