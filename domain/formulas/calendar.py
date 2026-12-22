"""
Fechas como números de serie, y DATEDIF y WORKDAY como los calcula Excel.

Medido en tests/fixtures/excel_functions.json; DATEDIF, además, con 1 320 casos al azar.
"""

from __future__ import annotations

import datetime
import math
from collections.abc import Collection

# El 31/12/9999.
LAST_DAY = 2958465
# Excel cree que 1900 fue bisiesto: el 29/2/1900 es el día 60. Y el día 0 es el 0/1/1900.
_DAY_ZERO = datetime.date(1899, 12, 30)
_FALSE_LEAP_DAY = 60
_MONTHS = 12
_WEEK = 7
# Con ese calendario, el resto entre 7 es 0 en sábado y 1 en domingo.
_WEEKEND = (0, 1)


def to_serial(year: int, month: int, day: int) -> int | None:
    """None si la fecha no existe o es anterior al 1/1/1900."""
    if (year, month, day) == (1900, 2, 29):
        return _FALSE_LEAP_DAY
    try:
        serial = (datetime.date(year, month, day) - _DAY_ZERO).days
    except ValueError:
        return None
    if serial <= _FALSE_LEAP_DAY:
        serial -= 1
    return serial if serial > 0 else None


def from_serial(serial: int) -> tuple[int, int, int]:
    """Año, mes y día."""
    if serial == 0:
        return 1900, 1, 0
    if serial == _FALSE_LEAP_DAY:
        return 1900, 2, 29
    date = _DAY_ZERO + datetime.timedelta(serial + (serial < _FALSE_LEAP_DAY))
    return date.year, date.month, date.day


def datedif(start: float, end: float, unit: str) -> int | None:
    """None donde Excel da #NUM!."""
    first, last = math.floor(start), math.floor(end)
    if not 0 <= first <= last <= LAST_DAY:
        return None
    (year, month, day), (last_year, last_month, last_day) = from_serial(first), from_serial(last)
    months = (last_year - year) * _MONTHS + last_month - month - (last_day < day)
    if last_day >= day:
        days = last_day - day
    else:
        # Puede dar negativo: del 31 de enero al 1 de marzo hay -1 días.
        days = last - _overflowing(last_year, last_month - 1, day)
    results = {
        "d": last - first,
        "m": months,
        "y": months // _MONTHS,
        "ym": months % _MONTHS,
        "md": days,
        # Los meses se suman a la fecha inicial, y al final los días que sobran.
        "yd": _overflowing(year, month + months % _MONTHS, day) - first + days,
    }
    return results.get(unit.lower())


def workday(start: float, days: float, holidays: Collection[int]) -> int | None:
    """El día laboral que está a esa distancia. None donde Excel da #NUM!."""
    day, left = math.floor(start), math.floor(days)
    step = 1 if left > 0 else -1
    while left and 0 <= day <= LAST_DAY:
        day += step
        if day % _WEEK not in _WEEKEND and day not in holidays:
            left -= step
    return day if 0 <= day <= LAST_DAY else None


def _overflowing(year: int, month: int, day: int) -> int:
    """El 31 de febrero es el 2 o el 3 de marzo, y el mes 13, enero del año siguiente."""
    years, month = divmod(month - 1, _MONTHS)
    first = (datetime.date(year + years, month + 1, 1) - _DAY_ZERO).days
    return first - (first <= _FALSE_LEAP_DAY) + day - 1
