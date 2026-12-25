"""
Qué vale un campo de un CSV, y cómo se escribe una celda en él.

Excel lee 007 como 7 y al guardar escribe 7. Aquí un campo solo es un número, una fecha o un
lógico si volver a escribirlo da el mismo texto; si no, se queda como texto. Por eso no se pierden
ceros a la izquierda, cifras ni la forma de una fecha. Una fórmula también es texto: un CSV de
otro no ejecuta nada al abrirlo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from domain.formats.file_code import to_local
from domain.formats.format_code import FormatError, parse_format
from domain.formats.formatting import plain_text_of
from domain.formulas.calendar import to_serial
from domain.formulas.spanish import DIGITS, ERROR_TEXTS, FALSE, TRUE, number_to_text
from domain.sheets.cell_text import DAYS_TO_1904
from domain.sheets.cells import CellError, Value

GENERAL = "General"
_SWAP = str.maketrans(",.", ".,")
_RX_NUMBER = re.compile(
    r"-?(?P<whole>\d+|(?P<grouped>\d{1,3}(?:\.\d{3})+))(?:,(?P<decimals>\d+))?(?P<percent>%?)"
)
_RX_DAY = re.compile(
    r"(?P<year>\d{4})-(?P<month>\d\d)-(?P<day>\d\d)"
    r"|(?P<day2>\d{1,2})(?P<mark>[/-])(?P<month2>\d{1,2})(?P=mark)(?P<year2>\d{4})"
)
_RX_TIME = re.compile(r"(\d\d?):(\d\d)(?::(\d\d))?")
_SECONDS = 86_400
# Lo que separa el día de la hora, y cómo lo escribe el formato.
_BETWEEN = {" ": " ", "T": "\\T"}


@dataclass(frozen=True, slots=True)
class FieldValue:
    """El valor de un campo y su formato, escrito como en el archivo de Excel (en inglés)."""

    value: Value
    code: str = GENERAL


def read_field(text: str, decimal: str) -> FieldValue:
    """El campo, como número, fecha o lógico si no pierde nada; si no, como texto."""
    if not text:
        return FieldValue(None)
    if text in (TRUE, FALSE):
        return FieldValue(text == TRUE)
    if not (text[0].isdecimal() or text[0] == "-"):
        return FieldValue(text)
    found = _number(text if decimal == "," else text.translate(_SWAP)) or _moment(text)
    if found and field_text(found.value, found.code, decimal) == text:
        return found
    return FieldValue(text)


def field_text(value: Value, code: str, decimal: str, uses_1904: bool = False) -> str:
    """
    Una celda, como va en el archivo: lo que muestra, pero con todas sus cifras. Si su formato no
    puede con el número, sale el número: la hoja muestra ####, que en un archivo no sirve.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return TRUE if value else FALSE
    if isinstance(value, CellError):
        return ERROR_TEXTS.get(value.code, value.code)
    is_number, is_plain = isinstance(value, float), code == GENERAL
    if not is_plain:
        try:
            parsed = parse_format(to_local(code))
            is_date = is_number and any(section.is_date for section in parsed.numbers)
            shown = plain_text_of(value + DAYS_TO_1904 if is_date and uses_1904 else value, parsed)
            is_number = is_number and not is_date
        except FormatError:
            is_plain = True
    if is_plain:
        shown = number_to_text(value) if is_number else value
    return shown.translate(_SWAP) if is_number and decimal == "." else shown


def _number(text: str) -> FieldValue | None:
    """Con coma decimal y punto de miles; el formato conserva los miles y los ceros finales."""
    match = _RX_NUMBER.fullmatch(text)
    if match is None:
        return None
    decimals, percent = match["decimals"] or "", match["percent"]
    figures = (match["whole"].replace(".", "") + decimals).lstrip("0")
    if len(figures) > DIGITS:
        return None
    number = float(text.rstrip("%").replace(".", "").replace(",", "."))
    if percent:
        number = float(f"{number / 100:.{DIGITS}g}")
    if not (match["grouped"] or percent or decimals.endswith("0")):
        return FieldValue(number)
    whole = "#,##0" if match["grouped"] else "0"
    return FieldValue(number, whole + (f".{'0' * len(decimals)}" if decimals else "") + percent)


def _moment(text: str) -> FieldValue | None:
    """Una fecha, una hora o las dos, separadas por un espacio o una T."""
    match = _RX_DAY.match(text)
    if match is None:
        return _time(text)
    if match["year"]:
        year, month, day, code = match["year"], match["month"], match["day"], "yyyy-mm-dd"
    else:
        year, month, day, mark = match["year2"], match["month2"], match["day2"], match["mark"]
        code = f"{'d' * len(day)}{mark}{'m' * len(month)}{mark}yyyy"
    serial = to_serial(int(year), int(month), int(day))
    if serial is None:
        return None
    rest = text[match.end() :]
    if not rest:
        return FieldValue(float(serial), code)
    time = _time(rest[1:]) if rest[0] in _BETWEEN else None
    if time is None:
        return None
    return FieldValue(serial + time.value, code + _BETWEEN[rest[0]] + time.code)


def _time(text: str) -> FieldValue | None:
    match = _RX_TIME.fullmatch(text)
    if match is None:
        return None
    hour, minute, second = match.groups()
    seconds = (int(hour) * 60 + int(minute)) * 60 + int(second or 0)
    code = "h" * len(hour) + ":mm" + (":ss" if second else "")
    return FieldValue(seconds / _SECONDS, code)
