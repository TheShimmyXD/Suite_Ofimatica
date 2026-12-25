"""Los comodines de Excel: * es cualquier texto, ? una letra y ~ quita lo especial del que sigue."""

from __future__ import annotations

import re
from functools import lru_cache

_RX_PIECE = re.compile(r"~[*?~]|.", re.DOTALL)
_SPECIAL = {"*": ".*", "?": "."}


@lru_cache(maxsize=1024)
def wildcards(text: str, *, shortest: bool = False) -> re.Pattern[str]:
    """
    El texto como patrón. Distingue mayúsculas: quien no quiera, pasa las dos partes iguales.
    Con shortest, cada * toma lo menos que puede, menos el del final, que toma el resto.
    """
    parts = _RX_PIECE.findall(text)
    if shortest:
        inside = "".join(".*?" if p == "*" else _as_pattern(p) for p in parts[:-1])
        return re.compile(inside + "".join(map(_as_pattern, parts[-1:])), re.DOTALL)
    return re.compile("".join(map(_as_pattern, parts)), re.DOTALL)


def _as_pattern(piece: str) -> str:
    return _SPECIAL.get(piece) or re.escape(piece[-1])


def has_wildcards(text: str) -> bool:
    return any(piece in _SPECIAL for piece in _RX_PIECE.findall(text))


def without_marks(text: str) -> str:
    """El texto que se busca con ~* o ~?, sin la marca."""
    return "".join(piece[-1] for piece in _RX_PIECE.findall(text))
