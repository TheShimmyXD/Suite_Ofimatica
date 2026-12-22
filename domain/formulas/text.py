"""TRIM, CLEAN y SUBSTITUTE como los calcula Excel. Medido en excel_functions.json."""

from __future__ import annotations

import re

_RX_SPACES = re.compile(" {2,}")
# Los controles del 1 al 31 y del 128 al 159. El 127 se queda.
_RX_CONTROLS = re.compile("[\x00-\x1f\x80-\x9f]")


def trim(text: str) -> str:
    """Solo el espacio corriente: el que no se parte, el tabulador y el salto se quedan."""
    return _RX_SPACES.sub(" ", text.strip(" "))


def clean(text: str) -> str:
    return _RX_CONTROLS.sub("", text)


def substitute(text: str, old: str, new: str, instance: int | None = None) -> str:
    """instance cuenta también las veces que se montan: en 'banana' hay dos 'ana'."""
    if not old:
        return text
    if instance is None:
        return text.replace(old, new)
    position = -1
    for _ in range(instance):
        position = text.find(old, position + 1)
        if position < 0:
            return text
    return text[:position] + new + text[position + len(old) :]
