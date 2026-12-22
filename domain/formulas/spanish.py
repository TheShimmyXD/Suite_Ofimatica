"""
Cómo convierte el Excel en español entre número, lógico y texto.

Todo salió de tests/fixtures/excel_functions.json. Lo que no está medido no se convierte: queda
como un texto cualquiera.
"""

from __future__ import annotations

import datetime
import math
import re

TRUE, FALSE = "VERDADERO", "FALSO"
# El código del archivo y el que se ve en pantalla.
ERROR_TEXTS = {
    "#N/A": "#N/D",
    "#DIV/0!": "#¡DIV/0!",
    "#NAME?": "#¿NOMBRE?",
    "#NULL!": "#¡NULO!",
    "#NUM!": "#¡NUM!",
    "#REF!": "#¡REF!",
    "#VALUE!": "#¡VALOR!",
}
_ERROR_CODES = {shown: code for code, shown in ERROR_TEXTS.items()}

# Excel guarda 15 cifras, y al pasar a texto escribe hasta 18 decimales sin exponente.
DIGITS = 15
_MOST_DECIMALS = 18
_FIRST_WITH_EXPONENT = 1e20

# El punto separa miles, con 3 cifras o más detrás: 1.0000 es 10000, y 1.00 no es un número.
_RX_NUMBER = re.compile(
    r"(?P<sign>[+-]?)\s*[$€]?\s*(?P<before>%?)\s*(?P<inner>[+-]?)\s*"
    r"(?P<digits>(?:[1-9]\d*(?:\.\d{3,})+|\d+)(?:,\d*)?|,\d+)(?P<power>[eE][+-]?\d+)?"
    r"\s*(?P<after>[%$€]?)",
    re.ASCII,
)
_RX_FRACTION = re.compile(r"(\d+) (\d+)/(\d+)", re.ASCII)
_RX_TIME = re.compile(r"(\d+):(\d+)(?::(\d+(?:,\d+)?))?(?:\s*([AP])M)?", re.ASCII | re.IGNORECASE)
_RX_DATE_FORMS = (
    re.compile(r"(?P<day>\d{1,2})[-/ ](?P<month>\d{1,2}|[a-z]+)[-/ ](?P<year>\d{4}|\d\d)", re.I),
    re.compile(r"(?P<year>\d{4})[-/](?P<month>\d{1,2})[-/](?P<day>\d{1,2})"),
    re.compile(r"(?P<month>\d{1,2})/(?P<year>\d{4})"),
    re.compile(r"(?P<month>[a-z]+)-(?P<year>\d{4}|\d\d)", re.I),
)
_MONTHS = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
_SHORT_MONTH = 3
# Un año de dos cifras: 29 es 2029 y 30 es 1930.
_FIRST_YEAR_OF_1900 = 30
# Excel cree que 1900 fue bisiesto: el 29/2/1900 es el día 60.
_DAY_ZERO = datetime.date(1899, 12, 30)
_FALSE_LEAP_DAY = 60
_HOURS, _MINUTES, _SECONDS = 24, 24 * 60, 24 * 60 * 60
_NOON = 12

_RX_CRITERION = re.compile(r"(<>|<=|>=|=|<|>)?(.*)", re.DOTALL)
# Lo que el motor leería como número con punto decimal.
_RX_POINT_NUMBER = re.compile(r"\s*[+-]?[\d,]*\.\d*(?:[eE][+-]?\d+)?%?\s*", re.ASCII)


def number_to_text(number: float) -> str:
    """2.5 es '2,5'. Con muchos decimales o cifras pasa a exponente: 1,5E-19."""
    if number == 0:
        return "0"
    mantissa, _, power = f"{abs(number):.{DIGITS - 1}e}".partition("e")
    figures = mantissa.replace(".", "").rstrip("0")
    exponent = int(power)
    decimals = max(0, len(figures) - 1 - exponent)
    if decimals > _MOST_DECIMALS or abs(number) >= _FIRST_WITH_EXPONENT:
        rest = f",{figures[1:]}" if figures[1:] else ""
        text = f"{figures[0]}{rest}E{exponent:+03d}"
    else:
        text = figures.rjust(decimals + 1, "0").ljust(exponent + 1, "0")
        if decimals:
            text = f"{text[:-decimals]},{text[-decimals:]}"
    return f"-{text}" if number < 0 else text


def text_to_logical(text: str) -> bool | None:
    """None si no es VERDADERO ni FALSO."""
    return {TRUE: True, FALSE: False}.get(text.upper())


def text_to_number(text: str) -> float | None:
    """El número, la fecha o la hora que Excel lee en un texto; None si no es ninguno."""
    text = text.strip()
    if text.startswith("(") and text.endswith(")"):
        inside = text[1:-1].strip()
        number = None if inside[:1] in ("+", "-") else _plain_number(inside)
        return None if number is None else -number
    number = _plain_number(text)
    if number is not None:
        return number
    if fraction := _RX_FRACTION.fullmatch(text):
        whole, top, bottom = map(int, fraction.groups())
        return whole + top / bottom if bottom else None
    return _date_and_time(text)


def criterion_to_engine(text: str) -> str:
    """
    Un criterio de COUNTIF o SUMIF escrito como lo leería un Excel en inglés.

    '>2,5' es '>2.5'. Un texto que en inglés sería un número, un lógico o un error lleva un ?
    para que siga siendo texto: '2.5' es '2?5'.
    """
    match = _RX_CRITERION.fullmatch(text)
    operator, rest = (match.group(1) or "", match.group(2)) if match else ("", text)
    logical = text_to_logical(rest)
    if logical is not None:
        return operator + str(logical).upper()
    if rest.upper() in _ERROR_CODES:
        return operator + _ERROR_CODES[rest.upper()]
    number = text_to_number(rest)
    if number is not None:
        return operator + (str(int(number)) if number.is_integer() else repr(number))
    if operator in ("", "=", "<>"):
        if _RX_POINT_NUMBER.fullmatch(rest):
            return operator + rest.replace(".", "?")
        if rest.upper() in ("TRUE", "FALSE", *ERROR_TEXTS):
            return f"{operator}{rest[:2]}?{rest[3:]}"
    return text


def _plain_number(text: str) -> float | None:
    match = _RX_NUMBER.fullmatch(text)
    if match is None or (match["sign"] and match["inner"]):
        return None
    digits = match["digits"].replace(".", "").replace(",", ".")
    number = float(digits + (match["power"] or ""))
    if "%" in (match["before"], match["after"]):
        number /= 100
    if "-" in (match["sign"], match["inner"]):
        number = -number
    return number if math.isfinite(number) else None


def _date_and_time(text: str) -> float | None:
    """Fecha, hora o las dos, en cualquier orden."""
    time = _RX_TIME.search(text)
    if time is None:
        return _date(text)
    hours, minutes, seconds, half = time.groups()
    hour = int(hours)
    if half:
        if not 1 <= hour <= _NOON:
            return None
        hour = hour % _NOON + (_NOON if half.upper() == "P" else 0)
    fraction = hour / _HOURS + int(minutes) / _MINUTES
    fraction += float((seconds or "0").replace(",", ".")) / _SECONDS
    before, after = text[: time.start()], text[time.end() :]
    if not before and not after:
        return fraction
    if before and after or not (before.endswith(" ") or after.startswith(" ")):
        return None
    day = _date((before or after).strip())
    return None if day is None else day + fraction


def _date(text: str) -> float | None:
    """El número de serie de una fecha escrita día/mes/año o año-mes-día."""
    for form in _RX_DATE_FORMS:
        if match := form.fullmatch(text):
            found = match.groupdict()
            month, year = _month(found["month"]), int(found["year"])
            if len(found["year"]) == 2:
                year += 1900 if year >= _FIRST_YEAR_OF_1900 else 2000
            return None if month is None else _serial(year, month, int(found.get("day") or 1))
    return None


def _month(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    names = [n for n in _MONTHS if text.lower() in (n, n[:_SHORT_MONTH])]
    return _MONTHS.index(names[0]) + 1 if names else None


def _serial(year: int, month: int, day: int) -> float | None:
    if (year, month, day) == (1900, 2, 29):
        return float(_FALSE_LEAP_DAY)
    try:
        serial = (datetime.date(year, month, day) - _DAY_ZERO).days
    except ValueError:
        return None
    if serial <= _FALSE_LEAP_DAY:
        serial -= 1
    return float(serial) if serial > 0 else None
