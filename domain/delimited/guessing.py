"""Con qué está escrito un CSV: separador, signo decimal, saltos de línea y comillas."""

from __future__ import annotations

import re
from collections import Counter

from domain.delimited.records import QUOTE, Layout, Record, read_records

# En orden: si dos parten igual de bien, gana el primero. La coma va al final porque en español
# también es el signo decimal.
DELIMITERS = ("\t", ";", "|", ",")
# Con esto se decide; leer entero un archivo grande por cada separador sería lento.
_SAMPLE = 65_536
_RX_ANNOUNCED = re.compile(r"sep=([^\r\n\"])(\r\n|\r|\n|\Z)", re.IGNORECASE)
_RX_LINE_END = re.compile(r"\r\n|\r|\n")
# 1.234 y 1,234 no dicen nada: pueden ser mil doscientos o uno y pico.
_RX_DECIMAL = re.compile(r"[+-]?(?:\d+|\d{1,3}(?:([.,])\d{3})+)([.,])(\d+)")
_GROUP = 3


def split_announcement(text: str) -> tuple[str | None, str]:
    """El separador que dice la primera línea (sep=;), si lo dice, y el resto del texto."""
    match = _RX_ANNOUNCED.match(text)
    return (match[1], text[match.end() :]) if match else (None, text)


def guess_delimiter(text: str) -> str:
    """El que parte más filas en la misma cantidad de campos. Sin ninguno, el de Excel."""
    sample = _sample(text)
    best, found = 0, Layout().delimiter
    for delimiter in DELIMITERS:
        sizes = Counter(len(record.fields) for record in read_records(sample, delimiter))
        sizes.pop(1, None)
        rows = max(sizes.values(), default=0)
        if rows > best:
            best, found = rows, delimiter
    return found


def guess_layout(text: str, records: list[Record], delimiter: str, announces: bool) -> Layout:
    """El resto, a partir de las filas ya leídas con ese separador."""
    ends = Counter(record.end for record in records if record.end)
    return Layout(
        delimiter=delimiter,
        decimal=_guess_decimal(records, delimiter),
        line_end=ends.most_common(1)[0][0] if ends else Layout().line_end,
        announces=announces,
        quotes_all=bool(records) and all(_is_all_quoted(record, delimiter) for record in records),
        closes_last=not records or bool(records[-1].end),
    )


def _guess_decimal(records: list[Record], delimiter: str) -> str:
    votes: Counter[str] = Counter()
    for record in records:
        for field in record.fields:
            match = _RX_DECIMAL.fullmatch(field.strip())
            if match is None or match[1] == match[2]:
                continue
            if match[1] or len(match[3]) != _GROUP:
                votes[match[2]] += 1
    if votes[","] == votes["."]:
        return "." if delimiter == "," else ","
    return "," if votes[","] > votes["."] else "."


def _is_all_quoted(record: Record, delimiter: str) -> bool:
    """Si volver a escribir la fila entre comillas da lo mismo que había."""
    quoted = (f"{QUOTE}{field.replace(QUOTE, QUOTE * 2)}{QUOTE}" for field in record.fields)
    return record.raw == delimiter.join(quoted)


def _sample(text: str) -> str:
    """El comienzo del texto, hasta un salto de línea para no contar una fila a medias."""
    if len(text) <= _SAMPLE:
        return text
    ends = [match.start() for match in _RX_LINE_END.finditer(text, 0, _SAMPLE)]
    return text[: ends[-1]] if ends else text[:_SAMPLE]
