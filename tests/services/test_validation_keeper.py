"""Dejar en una hoja las validaciones de antes sin tocar lo demás de su cola."""

from __future__ import annotations

import pytest

from domain.sheets.history import SheetExtras
from services.ooxml.validation_keeper import with_old_validations
from tests.fixtures.xlsx_package import MAIN, X14

START = f'<worksheet xmlns="{MAIN}" xmlns:x14="{X14}"><sheetData/>'
RULES = '<conditionalFormatting sqref="A1"/>'
NORMAL = '<dataValidations count="1"><dataValidation sqref="{}"/></dataValidations>'
OTHER = '<ext uri="{{otra}}"><x14:slicerList/></ext>'.replace("{{", "{").replace("}}", "}")
FAR = '<ext uri="lejos"><x14:dataValidations count="1"/></ext>'
NEW_FAR = FAR.replace('count="1"', 'count="2"')
MARGINS = '<pageMargins left="1"/>'


def kept(now: str, old: str) -> str:
    """La cola que queda, sin el cierre de la hoja."""
    tail, before = (SheetExtras(f"{text}</worksheet>".encode(), None) for text in (now, old))
    found = with_old_validations(START.encode() + tail.tail, tail, before).tail.decode()
    return found.removesuffix("</worksheet>")


def listed(*items: str) -> str:
    return f"<extLst>{''.join(items)}</extLst>"


@pytest.mark.parametrize(
    ("now", "old", "wanted"),
    [
        (RULES + NORMAL.format("B1") + MARGINS, NORMAL.format("A1") + MARGINS,
         RULES + NORMAL.format("A1") + MARGINS),
        (RULES + NORMAL.format("B1") + MARGINS, MARGINS, RULES + MARGINS),
        (RULES + MARGINS, NORMAL.format("A1") + MARGINS, RULES + NORMAL.format("A1") + MARGINS),
        (MARGINS + listed(OTHER, NEW_FAR), MARGINS + listed(FAR), MARGINS + listed(OTHER, FAR)),
        (MARGINS + listed(OTHER, NEW_FAR), MARGINS, MARGINS + listed(OTHER)),
        (MARGINS + listed(NEW_FAR), MARGINS, MARGINS),
        (MARGINS + listed(OTHER), listed(FAR), MARGINS + listed(OTHER, FAR)),
        (MARGINS, listed(OTHER, FAR), MARGINS + listed(FAR)),
    ],
)  # fmt: skip
def test_only_the_validations_go_back(now: str, old: str, wanted: str) -> None:
    assert kept(now, old) == wanted
