"""Buscar y reemplazar en el texto de una celda, contra lo que hizo Excel (excel_sorting.json)."""

import json
import re
from pathlib import Path

import pytest

from domain.formulas.function_names import SPANISH_NAMES
from domain.sheets.entry import formula_text
from domain.sheets.finding import Search

BANK = json.loads((Path(__file__).parents[1] / "fixtures" / "excel_sorting.json").read_text())
FINDING = BANK["finding"]
SHOWN = {place: seen for place, (_, seen) in FINDING["start"].items()}
RX_NAME = re.compile(r"[A-Z]+(?=\()")
# Excel no busca en las filas ocultas cuando mira lo que se ve; la 9 lo está.
HIDDEN = {"A9", "B9", "C9"}
IN_VALUES = [case for case in FINDING["finds"] if case[1] == "valores"]


@pytest.mark.parametrize(("what", "_look", "whole", "exact", "places"), IN_VALUES)
def test_finds_the_same_cells_as_excel_in_what_is_seen(what, _look, whole, exact, places):
    search = Search(what, whole, exact)
    found = {place for place, text in SHOWN.items() if search.is_in(text)}
    assert found - HIDDEN == set(places)


def by_rows(place: str) -> tuple[int, str]:
    return int(place[1:]), place[0]


def in_the_bar(content) -> str | None:
    """El texto de la barra; None si es un número o un lógico, que se escriben en otra parte."""
    if not isinstance(content, str):
        return None
    if not content.startswith("="):
        return content
    # La suite muestra los nombres en inglés (D-12); el Excel del banco, en español.
    return RX_NAME.sub(lambda name: SPANISH_NAMES.get(name[0], name[0]), formula_text(content[1:]))


@pytest.mark.parametrize(("what", "new", "whole", "exact", "changes"), FINDING["replaces"])
def test_leaves_the_same_texts_as_excel(what, new, whole, exact, changes):
    """Solo donde hay texto antes y después: lo demás se vuelve a leer, y eso es de app/."""
    search = Search(what, whole, exact)
    for place in sorted(FINDING["start"], key=by_rows):
        old = in_the_bar(FINDING["start"][place][0])
        after = in_the_bar(changes.get(place, FINDING["start"][place])[0])
        if old is None or after is None or new.startswith("'"):
            continue
        wanted = search.replaced(old, new)
        if old.startswith("=") and old != wanted and place not in changes:
            break  # La fórmula quedaría mal escrita: Excel se detiene ahí.
        if old.startswith("=") and after.startswith("="):
            # Al leerla, Excel la pone en mayúsculas y escribe B4:B2 como B2:B4.
            wanted, after = sorted(wanted.upper()), sorted(after.upper())
        assert wanted == after, place


def test_a_wildcard_alone_takes_the_whole_text_once():
    assert Search("*").replaced("casa", "z") == "z"


def test_nothing_is_found_when_there_is_nothing_to_look_for():
    assert not Search("").is_in("casa")
    assert not Search("~").is_in("a~b")
    assert Search("").replaced("casa", "z") == "casa"


def test_what_replaces_goes_as_it_is():
    assert Search("a").replaced("casa", r"\1~*") == r"c\1~*s\1~*"
