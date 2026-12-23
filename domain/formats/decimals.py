"""
Los botones de más y menos decimales, como los de Excel.

Medidos en tests/fixtures/excel_formats.json, casos "boton mas decimales" y "boton menos decimales".
"""

from __future__ import annotations

from domain.formats.file_code import is_date_section, split_sections

# A Excel no le caben más.
_MOST = 127
_DIGITS = frozenset("0#?")


def with_decimals(code: str, step: int, shown: str | None) -> str | None:
    """
    El formato con un decimal más (step 1) o uno menos (-1); None si ese formato no cambia.

    shown es lo que muestra la celda si es un número: en General se parte de los decimales que
    se ven, que dependen del ancho de la columna.
    """
    if code.lower() == "general":
        return _from_general(shown, step)
    sections = [_section(pieces, step) for pieces in split_sections(code)]
    new = ";".join("".join(pieces) for pieces in sections)
    return None if new == code else new


def _from_general(shown: str | None, step: int) -> str | None:
    if shown is None:
        return None
    mantissa, exponent, _ = shown.partition("E")
    decimals = len(mantissa.partition(",")[2]) + step
    if decimals < 0:
        return None
    return "0" + ("." + "0" * decimals if decimals else "") + ("E+00" if exponent else "")


def _section(pieces: list[str], step: int) -> list[str]:
    """Una fecha, una fracción o una sección sin cifras propias quedan como están."""
    end = next((i for i, piece in enumerate(pieces) if piece in ("E", "e")), len(pieces))
    digits = [i for i in range(end) if pieces[i] in _DIGITS]
    has_own = any(pieces[i] != "?" for i in digits)
    if not has_own or "/" in pieces or is_date_section(pieces):
        return pieces
    if "." not in pieces[:end]:
        after = digits[-1] + 1
        return [*pieces[:after], ".", "0", *pieces[after:]] if step > 0 else pieces
    point = pieces.index(".")
    last = point
    while last + 1 < end and pieces[last + 1] in _DIGITS:
        last += 1
    if step > 0:
        added = pieces[last] if last > point else "0"
        return [*pieces[: last + 1], added, *pieces[last + 1 :]] if last - point < _MOST else pieces
    if last - point > 1:
        return pieces[:last] + pieces[last + 1 :]
    # Sin decimales, la coma también se va.
    return pieces[:point] + pieces[last + 1 :]
