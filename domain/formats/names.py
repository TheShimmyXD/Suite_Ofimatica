"""Meses, días y a. m. / p. m. en cada región, como los escribe el Excel 2024 del autor."""

from __future__ import annotations

from dataclasses import dataclass

MONTHS = (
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
)
# En el orden de los números de serie: el día 0 de Excel es sábado.
_DAYS = ("sábado", "domingo", "lunes", "martes", "miércoles", "jueves", "viernes")
_ENGLISH_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_ENGLISH_DAYS = ("Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday")
_SHORT = 3


@dataclass(frozen=True)
class DateNames:
    months: tuple[str, ...]
    short_months: tuple[str, ...]
    days: tuple[str, ...]
    short_days: tuple[str, ...]
    morning: str
    afternoon: str


def _short(names: tuple[str, ...], end: str = "", length: int = _SHORT) -> tuple[str, ...]:
    return tuple(name[:length] + end for name in names)


# Un formato que no nombra región: la de Windows, español de Colombia.
OWN_NAMES = DateNames(MONTHS, _short(MONTHS), _DAYS, _short(_DAYS), "a.\u00a0m.", "p.\u00a0m.")
_COLOMBIA = DateNames(
    MONTHS, _short(MONTHS, "."), _DAYS, _short(_DAYS, "."), "a.\u00a0m.", "p.\u00a0m."
)
_MEXICO = DateNames(MONTHS, _short(MONTHS, "."), _DAYS, _short(_DAYS, "."), "a. m.", "p. m.")
_SPAIN = DateNames(MONTHS, _short(MONTHS, "."), _DAYS, _short(_DAYS, ".", 2), "AM", "PM")
_ENGLISH = DateNames(
    _ENGLISH_MONTHS, _short(_ENGLISH_MONTHS), _ENGLISH_DAYS, _short(_ENGLISH_DAYS), "AM", "PM"
)
# Las regiones medidas en Excel, por el código que va en [$-240A].
REGIONS = {
    "240A": _COLOMBIA,
    "80A": _MEXICO,
    "C0A": _SPAIN,
    "40A": _SPAIN,
    "409": _ENGLISH,
    "809": _ENGLISH,
}
