"""La validación de datos se lee como está en el archivo, también la de la extensión x14."""

from __future__ import annotations

import pytest

from domain.sheets.references import Area
from domain.validation.rules import CheckKind, Message, Severity, Validation, rule_at
from services.ooxml.package import PackageError
from services.ooxml.validation_reader import read_validations
from tests.fixtures.validated_book import CHECKS, LISTED, TYPED, VALUES, validated
from tests.fixtures.xlsx_package import MAIN, MC, X14, build_parts

AC = "http://schemas.microsoft.com/office/spreadsheetml/2011/1/ac"


def read(rules: str) -> tuple[Validation, ...]:
    data = (
        f'<worksheet xmlns="{MAIN}" xmlns:mc="{MC}" xmlns:x14="{X14}" xmlns:x12ac="{AC}">'
        f"<sheetData/>{rules}</worksheet>"
    )
    return read_validations(data.encode(), "xl/worksheets/sheet1.xml")


def sheet_rules(number: int) -> tuple[Validation, ...]:
    return read_validations(
        build_parts(validated())[f"xl/worksheets/sheet{number + 1}.xml"], "hoja"
    )


def test_every_rule_of_the_book_is_read_with_its_formulas_and_cells():
    found = sheet_rules(0)
    # Las de la extensión van al final.
    checks = sorted(CHECKS, key=lambda check: check.more == "x14")
    assert [rule.kind.value for rule in found] == [check.kind for check in checks]
    assert [rule.allows_blank for rule in found] == [check.blank for check in checks]
    assert found[0] == Validation(
        CheckKind.WHOLE,
        (Area(1, 1, len(VALUES), 1),),
        formulas=("1", "7"),
        allows_blank=True,
        severity=Severity.STOP,
        prompt=Message(),
    )
    assert found[-1].formulas == ("Datos!$C$1:$C$3",)
    column = CHECKS.index(checks[-1]) + 1
    assert found[-1].areas == (Area(1, column, len(VALUES), column),)


def test_the_warning_and_the_message_are_read():
    rules = dict(zip(TYPED, sheet_rules(1), strict=True))
    assert rules["B4"].severity is Severity.WARNING
    assert rules["B5"].severity is Severity.INFORMATION
    assert rules["B8"].severity is None
    assert rules["B3"].error == Message("Ojo", "Va de 1 a 7.")
    assert rules["B9"].prompt == Message("Cantidad", "Un entero\nde 1 a 7.")


def test_a_list_says_its_items_and_whether_it_has_an_arrow():
    rules = dict(zip([*LISTED, "B18"], sheet_rules(2), strict=True))
    assert rules["B2"].items == ("uno", "dos", "tres")
    assert rules["B11"].items == ("abc", " 5 ", "7.5", "TRUE", "", "01/02/2026")
    assert rules["B3"].items is None and rules["B3"].formulas == ("Limpia",)
    assert [ref for ref, rule in rules.items() if not rule.has_arrow] == ["B12"]


def test_items_with_a_comma_come_from_the_choice_of_newer_versions():
    (rule,) = read(
        '<dataValidations count="1"><dataValidation type="list" sqref="A1 C3:C4"><mc:AlternateContent>'
        '<mc:Choice Requires="x12ac"><x12ac:list>"7,5",8</x12ac:list></mc:Choice>'
        '<mc:Fallback><formula1>"7,5,8"</formula1></mc:Fallback></mc:AlternateContent>'
        "</dataValidation></dataValidations>"
    )
    assert rule.items == ("7,5", "8")
    assert rule_at((rule,), 4, 3) is rule
    assert rule_at((rule,), 3, 1) is None


def test_without_its_flags_a_rule_neither_warns_nor_shows_a_message():
    (rule,) = read(
        '<dataValidations><dataValidation error="x" prompt="y" sqref="A1"/></dataValidations>'
    )
    assert (rule.kind, rule.severity, rule.prompt) == (CheckKind.ANY, None, None)
    assert not rule.allows_blank and rule.has_arrow


def test_a_sheet_without_rules_is_not_parsed_and_a_broken_one_is_an_error():
    assert read_validations(b"<nada", "hoja") == ()
    with pytest.raises(PackageError):
        read_validations(b"<dataValidation", "hoja")
