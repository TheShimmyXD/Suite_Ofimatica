"""Buscar y reemplazar un texto en lo que muestra una celda (medido en Excel el 2026-12-24)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from domain.sheets.text_match import wildcards

_RX_MARK = re.compile(r"~([*?~]?)")


@dataclass(frozen=True, slots=True)
class Search:
    """
    Lo que se busca. Admite comodines y las tildes cuentan.

    whole pide que sea el texto entero de la celda; match_case, que coincidan las mayúsculas.
    """

    what: str
    whole: bool = False
    match_case: bool = False
    _pattern: re.Pattern[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        # Una ~ que no va delante de un comodín no cuenta: a~b no encuentra a~b.
        text = _RX_MARK.sub(lambda mark: mark[0] if mark[1] else "", self.what)
        flags = re.DOTALL | (0 if self.match_case else re.IGNORECASE)
        object.__setattr__(
            self, "_pattern", re.compile(wildcards(text, shortest=True).pattern, flags)
        )

    def is_in(self, text: str) -> bool:
        """Si está en ese texto. En uno vacío no hay nada, ni con *."""
        if not text or not self._pattern.pattern:
            return False
        find = self._pattern.fullmatch if self.whole else self._pattern.search
        return find(text) is not None

    def replaced(self, text: str, new: str) -> str:
        """El texto con new en cada sitio donde está. new va tal cual, sin comodines."""
        if not self.is_in(text):
            return text
        if self.whole:
            return new
        # Un * también cabe en el vacío que queda al final, y ahí Excel no pone nada.
        return self._pattern.sub(lambda found: new if found[0] else "", text)
