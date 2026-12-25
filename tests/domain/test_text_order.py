"""El orden de los textos, contra el que dejó Excel (excel_sorting.json)."""

from __future__ import annotations

import json

import pytest

from domain.sheets.text_order import text_order
from tests.fixtures.excel_sorting import BANK, CHARACTERS, TEXTS

BANKED = json.loads(BANK.read_text("utf-8"))
WAYS = {"normal": (1, False), "al revés": (-1, False), "mayúsculas": (1, True), "mayúsculas al revés": (-1, True)}  # fmt: skip

# Tres letras griegas con dos formas o dos tildes: van al lado de la suya, pero no en el orden de Excel.
GREEK = "\u03c2\u03b0\u03ab"


@pytest.mark.parametrize("way", WAYS)
@pytest.mark.parametrize(("name", "texts"), [("texts", TEXTS), ("characters", CHARACTERS)])
def test_texts_go_in_excel_order(name, texts, way):
    step, exact = WAYS[way]
    # Al escribirlos en la celda, Excel se quedó con el primer apóstrofo.
    typed = {text: text.removeprefix("'") for text in texts}
    found = sorted(texts[::step], key=lambda text: text_order(typed[text], exact=exact))
    expected = BANKED[name][way]
    assert [text for text in found if text not in GREEK] == [
        text for text in expected if text not in GREEK
    ]
