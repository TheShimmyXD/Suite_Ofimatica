"""Espacios de nombres de la norma y lectura de los valores que se repiten en ella."""

from __future__ import annotations

import re

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
# Los dibujos se miden en EMU; a 96 ppp, un píxel son 9525.
EMU_PER_PIXEL = 9525

_RX_ESCAPE = re.compile(r"_x([0-9A-Fa-f]{4})_")


def is_true(text: str | None, default: bool = False) -> bool:
    """Un booleano de la norma: 1, true u on. Sin atributo, el valor por defecto."""
    return default if text is None else text in ("1", "true", "on")


def unescape(text: str) -> str:
    """Caracteres que el XML no admite, escritos como _x000D_ (ECMA-376, ST_Xstring)."""
    if "_x" not in text:
        return text
    return _RX_ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), text)
