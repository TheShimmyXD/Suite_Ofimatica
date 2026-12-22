"""
Lo que se escribe en una celda y lo que muestra la barra al editarla.

Medido en tests/fixtures/excel_typing.json, con las teclas de verdad en el Excel 2024 del autor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, Context, Decimal

from domain.formats.format_code import Kind, Section
from domain.formats.formatting import format_value
from domain.formulas.local import LocalFormulaError, to_file, to_screen
from domain.formulas.spanish import (
    DIGITS,
    ERROR_CODES,
    ERROR_TEXTS,
    FALSE,
    TRUE,
    number_to_text,
    text_to_logical,
    text_to_number,
)
from domain.sheets.cell_text import DAYS_TO_1904, parsed_format
from domain.sheets.cells import CellError, Formula, Value
from domain.sheets.editing import EditError
from domain.sheets.styles import CellStyle

# Números de los formatos de fábrica (ECMA-376, parte 1, 18.8.30).
_GENERAL, _THOUSANDS, _THOUSANDS_DECIMALS = 0, 3, 4
_PESOS, _PESOS_DECIMALS = 6, 8
_PERCENT, _PERCENT_DECIMALS = 9, 10
_SCIENTIFIC, _FRACTION = 11, 12
_DATE, _DAY_MONTH_YEAR, _DAY_MONTH, _MONTH_YEAR = 14, 15, 16, 17
_TIME_12, _TIME_12_SECONDS, _TIME, _TIME_SECONDS, _DATE_TIME = 18, 19, 20, 21, 22
_ELAPSED, _TIME_DECIMALS = 46, 47
_TEXT = 49
_DATES = {_DATE, _DAY_MONTH_YEAR, _DAY_MONTH, _MONTH_YEAR, _DATE_TIME}
# Los de una misma clase no se cambian entre sí; los que no están aquí nunca se cambian.
_CLASSES = (
    {_GENERAL},
    {_PERCENT, _PERCENT_DECIMALS},
    {_SCIENTIFIC},
    {_FRACTION, 13},
    _DATES,
    {_TIME_12, _TIME_12_SECONDS, _TIME, _TIME_SECONDS, 45, _ELAPSED, _TIME_DECIMALS},
)

_NUMBER = r"[+-]?\s*(?:\d[\d.]*(?:,\d*)?|,\d+)"
_RX_PLAIN = re.compile(_NUMBER)
_RX_SCIENTIFIC = re.compile(rf"{_NUMBER}E[+-]?\d+", re.IGNORECASE)
_RX_FRACTION = re.compile(r"\d+ \d+/\d+")
_RX_TIME = re.compile(r"\d+:(\d+)(:\d+)?(,\d+)?(\s*[AP]M)?", re.IGNORECASE)
_RX_NAMED_DAY = re.compile(r"\d{1,2}[-/ ][a-z]+[-/ ]\d+", re.IGNORECASE)
_RX_DAY_MONTH = re.compile(r"\d{1,2}(?:[-/]\d{1,2}|[-/ ][a-z]+)", re.IGNORECASE)
_RX_MONTH_YEAR = re.compile(r"\d{1,2}/\d{4}|[a-z]+[- ]\d+", re.IGNORECASE)
_RX_MONTH_SPACE = re.compile(r"([a-z]+) (\d+)", re.IGNORECASE)
# Excel solo lee a. m. con un espacio que no se parte; aquí vale cualquiera.
_RX_HALF_DAY = re.compile(r"\b([ap])\.?\s?m\.?$", re.IGNORECASE)
_RX_FORMULA_SIGN = re.compile(r"[+-](?!\s*$)")
_RX_AT_FUNCTION = re.compile(r"@([^\W\d][\w.]*\(.*)", re.DOTALL)
# Una fórmula que da una fecha o una hora: FECHA(...), HOY()+1.
_RX_DATE_FORMULA = re.compile(r"(TODAY|DATE|TIME)\([^()]*\)(?:[+-]\d+)?")
_HOURS = 24
_MOST_MINUTES = 59
_DAY_LETTERS = "dmyeb"
# El día 0 no existe en el calendario, pero la barra lo muestra.
_DAY_ZERO = "0/01/1900"


@dataclass(frozen=True, slots=True)
class Entry:
    """Qué guardar. number_format es el formato de fábrica que pide lo escrito; None, ninguno."""

    content: Value | Formula
    number_format: int | None = None


def read_entry(text: str, style: CellStyle, today: date, uses_1904: bool = False) -> Entry:
    """Lo escrito, como lo entiende Excel. EditError si es una fórmula que no se puede leer."""
    if not text:
        return Entry(None)
    if text.startswith("'"):
        return Entry(text[1:])
    if style.number_format_id == _TEXT:
        return Entry(text)
    if formula := _formula(text, today):
        return Entry(formula, _allowed(_formula_format(formula.text), style))
    if "\n" in text:
        # Con un salto de línea todo es texto, también un número solo.
        return Entry(text)
    logical = text_to_logical(text)
    if logical is not None:
        return Entry(logical)
    if text.upper() in ERROR_CODES:
        return Entry(CellError(ERROR_CODES[text.upper()]))
    found = _number(text.strip(), today)
    if found is None:
        return Entry(text)
    number, wanted = found
    if wanted == _GENERAL and _is_percent(style):
        number = float(Decimal(repr(number)) / 100)
    if uses_1904 and wanted in _DATES:
        number -= DAYS_TO_1904
    return Entry(number, _allowed(wanted, style))


def entry_text(value: Value, style: CellStyle, uses_1904: bool = False) -> str:
    """Un valor como lo muestra la barra. Volver a escribirlo da el mismo valor."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return TRUE if value else FALSE
    if isinstance(value, CellError):
        return ERROR_TEXTS.get(value.code, value.code)
    if isinstance(value, float):
        return _number_text(value, style, uses_1904)
    # Un texto que se leería como otra cosa lleva el apóstrofo que lo deja en texto.
    return f"'{value}" if _would_change(value, style) else value


def formula_text(text: str) -> str:
    return f"={to_screen(text)}"


def _formula(text: str, today: date) -> Formula | None:
    inside = ""
    if text.startswith("="):
        inside = text[1:]
    elif match := _RX_AT_FUNCTION.fullmatch(text):
        inside = match[1]
    elif _RX_FORMULA_SIGN.match(text) and _number(text.strip(), today) is None:
        # +5+3 se guarda como 5+3, y +A1 conserva su signo.
        inside = text[1:] if text[0] == "+" and text[1:2].isdigit() else text
    if not inside.strip():
        return None
    try:
        return Formula(to_file(inside))
    except LocalFormulaError as exc:
        raise EditError(str(exc)) from exc


def _formula_format(text: str) -> int:
    match = _RX_DATE_FORMULA.fullmatch(text)
    if match is None:
        return _GENERAL
    return _TIME_12 if match[1] == "TIME" else _DATE


def _number(text: str, today: date) -> tuple[float, int] | None:
    """El número y el formato que pide; None si es un texto."""
    text = _RX_HALF_DAY.sub(r"\1m", text)
    if text[-1:] == "$":
        return None
    if text.startswith(_DAY_ZERO):
        text = text.removeprefix(_DAY_ZERO).strip()
        if not text:
            return 0.0, _DATE
    if match := _RX_MONTH_SPACE.fullmatch(text):
        # mar 5 es marzo de 2005: la forma con guion ya se sabe leer.
        text = f"{match[1]}-{match[2].zfill(2)}"
    wanted = _format_of(text)
    if wanted == _DAY_MONTH:
        separator = "/" if "/" in text else "-" if "-" in text else " "
        number = text_to_number(f"{text}{separator}{today.year}")
    else:
        number = text_to_number(text)
    if number is None:
        return None
    if _RX_PLAIN.fullmatch(text):
        # Excel corta en la cifra 15, sin redondear.
        number = float(Context(prec=DIGITS, rounding=ROUND_DOWN).create_decimal(repr(number)))
    return number, wanted


def _format_of(text: str) -> int:
    decimals = "," in text
    if "%" in text:
        return _PERCENT_DECIMALS if decimals else _PERCENT
    if "$" in text:
        return _PESOS_DECIMALS if decimals else _PESOS
    if ":" in text:
        return _time_format(text)
    if _RX_SCIENTIFIC.fullmatch(text):
        return _SCIENTIFIC
    if _RX_FRACTION.fullmatch(text):
        return _FRACTION
    if _RX_NAMED_DAY.fullmatch(text):
        return _DAY_MONTH_YEAR
    if _RX_MONTH_YEAR.fullmatch(text):
        return _MONTH_YEAR
    if _RX_DAY_MONTH.fullmatch(text):
        return _DAY_MONTH
    if "/" in text or "-" in text[1:].strip():
        return _DATE if text[-1:].isdigit() else _GENERAL
    if "." in text:
        return _THOUSANDS_DECIMALS if decimals else _THOUSANDS
    return _GENERAL


def _time_format(text: str) -> int:
    match = _RX_TIME.fullmatch(text)
    if match is None:
        return _DATE_TIME
    minutes, seconds, decimals, half = match.groups()
    if int(minutes) > _MOST_MINUTES:
        return _GENERAL
    if half:
        return _TIME_12_SECONDS if seconds else _TIME_12
    if decimals:
        return _TIME_DECIMALS
    if int(text.partition(":")[0]) >= _HOURS:
        return _ELAPSED
    return _TIME_SECONDS if seconds else _TIME


def _allowed(wanted: int, style: CellStyle) -> int | None:
    """El formato nuevo, o None si la celda conserva el suyo."""
    now = style.number_format_id
    if wanted == _GENERAL or not style.number_format_is_builtin:
        return None
    if now == _GENERAL:
        return wanted
    known = next((group for group in _CLASSES if now in group), None)
    if known is None or wanted in known or wanted in (_THOUSANDS, _THOUSANDS_DECIMALS):
        return None
    return wanted


def _is_percent(style: CellStyle) -> bool:
    return any(section.has(Kind.PERCENT) for section in parsed_format(style).numbers)


def _number_text(value: float, style: CellStyle, uses_1904: bool) -> str:
    sections = parsed_format(style).numbers
    if not sections:
        return number_to_text(value)
    if sections[0].has(Kind.PERCENT):
        return f"{number_to_text(float(Decimal(repr(value)) * 100))}%"
    if not sections[0].is_date or value < 0:
        return number_to_text(value)
    if uses_1904:
        value += DAYS_TO_1904
    time = format_value(value, "h:mm:ss AM/PM")
    has_day, has_time = _date_parts(sections[0])
    if value < 1 and not has_day:
        return time
    day = format_value(value, "d/mm/yyyy")
    return f"{day}  {time}" if value % 1 or has_time else day


def _date_parts(section: Section) -> tuple[bool, bool]:
    """Si el formato tiene día, mes o año, y si tiene hora."""
    letters = {token.text[:1].lower() for token in section.tokens if token.kind is Kind.DATE}
    has_time = section.has(Kind.MINUTES, Kind.ELAPSED, Kind.HALF_DAY)
    return bool(letters & set(_DAY_LETTERS)), has_time or bool(letters - set(_DAY_LETTERS))


def _would_change(text: str, style: CellStyle) -> bool:
    if text.startswith("'"):
        return True
    try:
        # Que sea una fecha o no, no depende del año.
        return read_entry(text, style, date(2000, 1, 1)).content != text
    except EditError:
        return True
