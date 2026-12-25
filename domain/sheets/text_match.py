"""Los comodines de Excel: * es cualquier texto, ? una letra y ~ quita lo especial del que sigue."""

from __future__ import annotations

import re
from functools import lru_cache

_RX_PIECE = re.compile(r"~[*?~]|.", re.DOTALL)
_SPECIAL = {"*": ".*", "?": "."}


@lru_cache(maxsize=1024)
def wildcards(text: str) -> re.Pattern[str]:
    """El texto como patrón. Distingue mayúsculas: quien no quiera, pasa las dos partes iguales."""
    parts = _RX_PIECE.findall(text)
    return re.compile("".join(_SPECIAL.get(p) or re.escape(p[-1]) for p in parts), re.DOTALL)


def has_wildcards(text: str) -> bool:
    return any(piece in _SPECIAL for piece in _RX_PIECE.findall(text))


def without_marks(text: str) -> str:
    """El texto que se busca con ~* o ~?, sin la marca."""
    return "".join(piece[-1] for piece in _RX_PIECE.findall(text))
