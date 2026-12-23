"""Los formatos de número que ofrece la ventana, y cómo se llama el que tiene una celda."""

from __future__ import annotations

from dataclasses import dataclass

from domain.formats.file_code import LOCAL_FORMATS, to_local


@dataclass(frozen=True, slots=True)
class NumberChoice:
    """code va como lo guarda el archivo; key es como lo pide la ventana."""

    key: str
    name: str
    code: str


NUMBER_CHOICES = (
    NumberChoice("general", "General", "General"),
    NumberChoice("number", "Número", "0.00"),
    NumberChoice("currency", "Moneda", LOCAL_FORMATS[7]),
    NumberChoice("accounting", "Contabilidad", LOCAL_FORMATS[44]),
    NumberChoice("comma", "Millares", LOCAL_FORMATS[43]),
    NumberChoice("percent", "Porcentaje", "0%"),
    NumberChoice("short_date", "Fecha corta", "mm-dd-yy"),
    NumberChoice("long_date", "Fecha larga", "[$-F800]dddd\\,\\ mmmm\\ dd\\,\\ yyyy"),
    NumberChoice("time", "Hora", "[$-F400]h:mm:ss\\ AM/PM"),
    NumberChoice("fraction", "Fracción", "# ?/?"),
    NumberChoice("scientific", "Científica", "0.00E+00"),
    NumberChoice("text", "Texto", "@"),
)
_NAMES = {choice.code: choice.name for choice in NUMBER_CHOICES} | {
    LOCAL_FORMATS[14]: "Fecha corta"
}


def format_name(code: str) -> str:
    """El nombre de la lista; si no está en ella, el formato como lo escribe el autor."""
    return _NAMES.get(code) or to_local(code)
