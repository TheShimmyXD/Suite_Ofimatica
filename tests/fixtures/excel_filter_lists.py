"""
Qué lista de valores muestra Excel al abrir la flecha de un filtro.

Cada caso es una lista desde A1 con un encabezado: rows son las filas de datos, y cada celda va como
su valor, o como [valor, formato]. Un texto que empieza por = es una fórmula. column es la flecha que
se abre; outside, cuántas de las últimas quedan fuera del filtro; chosen, las fechas marcadas en ella por año, mes, día y hora; filters, lo que ya filtra ([campo, argumentos de Range.AutoFilter]), y hidden, las filas de
la hoja ocultas a mano. El banco lo escribe Agente_Suite_Ofimatica/juez/listas.py.
"""

from __future__ import annotations

import io
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.filters import DateGroupItem, FilterColumn, Filters

BANK = Path(__file__).with_name("excel_filter_lists.json")
DATE = "dd/mm/yyyy"
MONEY = '"$"#,##0.00'


def one(*cells: object) -> list[list]:
    """Una lista de una sola columna."""
    return [[cell] for cell in cells]


MIXED = one("pera", 10, True, "Árbol", None, 2, "arbol", "#N/A", False, "PERA", -3.5, "#DIV/0!")
DATES = one([46052, DATE], [46023, DATE], [45658, DATE], [46081.75, f"{DATE} hh:mm"], [45658, DATE])
LETTERS = one("ñame", "nube", "Zapote", "co-op", "coop", "mes 10", "mes 2", "*raro*", "a?b", "~x")
# Dos columnas: la primera es la que filtra en varios casos, y la segunda, la que se abre.
PAIRS = [["a", 1], ["b", 2], ["a", 3], [None, 4], ["c", 5], ["b", 1]]

CASES: dict[str, dict] = {
    "de todo": {"rows": MIXED},
    "letras": {"rows": LETTERS},
    "igual valor y otro formato": {
        "rows": one([1, MONEY], 1, [1, "0.0"], [1.04, "0.0"], [0.96, "0.0"], [2, MONEY], 2)
    },
    "numero y texto iguales": {"rows": one(12, "12", "3", 3, "x")},
    "espacios": {"rows": one(" pera", "pera", "pera ", "  ", "", "uva  verde", "uva verde")},
    "formula vacia": {"rows": one('=""', "x", 3)},
    "sin vacias": {"rows": one("b", "a")},
    "solo vacias": {"rows": [["x", None], ["y", None]], "column": 2},
    "fechas": {"rows": DATES},
    "fechas con lo demás": {
        "rows": [*DATES, *one(None, "sin fecha", 7, True, "#N/A", [46052, "0"], [0.5, "hh:mm"])]
    },
    "fechas con otro formato": {
        "rows": one([46052, DATE], [46052, "d mmm yy"], [46052, "mmmm yyyy"], [46053, "dddd"])
    },
    "horas del mismo dia": {
        "rows": one([46052.25, DATE], [46052.5, DATE], [46052.500694, f"{DATE} hh:mm:ss"])
    },
    "fecha negativa": {"rows": one([-5, DATE], [46052, DATE], [0, DATE], [60, DATE])},
    "negativos y rojos": {"rows": one([-5, "0;[Red]0"], [5, "0;[Red]0"], [5, "0"], [0, "0;0;"])},
    "saltos": {"rows": one("a\nb", "a b", "c")},
    "muy largo": {"rows": one("x" * 300, "y")},
    "errores": {
        "rows": one("#NAME?", "#N/A", "#REF!", "#NUM!", "#VALUE!", "#NULL!", "#DIV/0!", "#N/A")
    },
    "mismo texto, primero el mayor": {"rows": one([1.04, "0.0"], [0.96, "0.0"], 1, 1.03)},
    "mismo texto, primero el menor": {"rows": one([0.96, "0.0"], [1.04, "0.0"], 1, 0.97)},
    "empate de número": {"rows": one([1, "0.0"], 1, [1, MONEY], [1, "0.00"])},
    "empate de texto": {"rows": one("a-b", "ab", "AB", "a-B", "á", "A", "a")},
    "texto que parece lógico": {"rows": one("VERDADERO", True, "x", False, "FALSO")},
    "logico y texto": {"rows": one(True, "VERDADERO", "x")},
    "fecha y su texto": {"rows": one([46052, DATE], "30/01/2026", "x")},
    "filas debajo": {"rows": one("b", "a", "d", "c"), "outside": 2},
    # Qué filas cuentan, y qué sale marcado.
    "filtra la otra": {"rows": PAIRS, "column": 2, "filters": [[1, ["a"]]]},
    "filtra ella": {"rows": PAIRS, "column": 2, "filters": [[2, [["1", "3"], 7]]]},
    "filtran las dos": {
        "rows": PAIRS,
        "column": 2,
        "filters": [[1, ["<>c"]], [2, [["1", "3"], 7]]],
    },
    "la otra filtra después": {
        "rows": PAIRS,
        "column": 2,
        "filters": [[2, [["1", "3"], 7]], [1, ["b"]]],
    },
    "oculta a mano": {"rows": PAIRS, "column": 2, "hidden": [4]},
    "oculta a mano y filtra la otra": {
        "rows": PAIRS,
        "column": 2,
        "hidden": [4],
        "filters": [[1, ["<>c"]]],
    },
    "con condición": {"rows": PAIRS, "column": 2, "filters": [[2, [">2"]]]},
    "con los primeros": {"rows": PAIRS, "column": 2, "filters": [[2, ["2", 3]]]},
    "con comodín": {"rows": LETTERS, "filters": [[1, ["*o*"]]]},
    "solo las vacias": {"rows": PAIRS, "filters": [[1, ["="]]]},
    "sin las vacias": {"rows": PAIRS, "filters": [[1, ["<>"]]]},
    "distinto de uno": {"rows": PAIRS, "filters": [[1, ["<>c"]]]},
    "distinto de dos": {"rows": PAIRS, "filters": [[1, ["<>c", 1, "<>a"]]]},
    "igual a dos": {"rows": PAIRS, "filters": [[1, ["=c", 2, "=a"]]]},
    "igual con comodín": {"rows": PAIRS, "filters": [[1, ["=c*"]]]},
    "igual a algo que no está": {"rows": PAIRS, "filters": [[1, ["=z"]]]},
    "un cero que no se ve": {
        "rows": one([0, "0;0;"], [1, "0;0;"], None, 3),
        "filters": [[1, ["="]]],
    },
    "un año": {"rows": DATES, "chosen": [[2025]]},
    "un mes": {"rows": DATES, "chosen": [[2026, 1]]},
    "un dia": {"rows": DATES, "chosen": [[2026, 1, 30], [2025]]},
    "una hora": {"rows": DATES, "chosen": [[2026, 2, 28, 18]]},
}


# De qué es una columna, por los textos del menú de su flecha ("Filtros de texto"...). Visto en
# el Excel de la VM el 2026-12-25, con listas.py --foto.
KINDS: dict[str, tuple[str, dict]] = {
    "números": ("number", {"rows": one(1, 2, 3)}),
    "más textos": ("text", {"rows": one("a", "b", 3)}),
    "más números": ("number", {"rows": one(1, "b", 3)}),
    "un texto y un número": ("text", {"rows": one("a", 3)}),
    "un número y un texto": ("text", {"rows": one(3, "a")}),
    "más fechas": ("date", {"rows": one([46052, DATE], [46053, DATE], 3)}),
    "una fecha y un número": ("number", {"rows": one([46052, DATE], 3)}),
    "un número y una fecha": ("number", {"rows": one(3, [46052, DATE])}),
    "una fecha y un texto": ("text", {"rows": one([46052, DATE], "a")}),
    "lógicos": ("number", {"rows": one(True, False)}),
    "lógicos y un número": ("number", {"rows": one(True, False, 3)}),
    "errores": ("text", {"rows": one("#N/A", "#DIV/0!")}),
    "más errores": ("number", {"rows": one("#N/A", "#DIV/0!", 3)}),
    "vacías": ("text", {"rows": [["x", None], ["y", None]], "column": 2}),
    "un número repetido": ("number", {"rows": one(3, 3, 3, "a", "b")}),
    "fecha entre dos empatados": ("text", {"rows": one(1, 2, [46052, DATE], "a", "b")}),
    "lo que esconde otra columna": (
        "number",
        {
            "rows": [["p", 1], ["q", "a"], ["q", "b"], ["q", "c"]],
            "column": 2,
            "filters": [[1, ["p"]]],
        },
    ),
    "vacías y un número": ("number", {"rows": [["a", None], ["b", None], ["c", 3]], "column": 2}),
}


def book_bytes(cases: dict[str, dict]) -> bytes:
    """Un libro con una hoja por caso, con sus flechas puestas."""
    book = Workbook()
    book.remove(book.active)
    for number, case in enumerate(cases.values(), 1):
        sheet, rows = book.create_sheet(f"C{number}"), case["rows"]
        width = max(map(len, rows))
        for column in range(1, width + 1):
            sheet.cell(1, column, f"Título {column}")
        for row, cells in enumerate(rows, 2):
            for column, found in enumerate(cells, 1):
                value, number_format = found if isinstance(found, list) else (found, None)
                if value is None:
                    continue
                cell = sheet.cell(row, column, value)
                if number_format:
                    cell.number_format = number_format
        last = chr(ord("A") + width - 1)
        sheet.auto_filter.ref = f"A1:{last}{len(rows) + 1 - case.get('outside', 0)}"
        if chosen := case.get("chosen"):
            sheet.auto_filter.filterColumn.append(FilterColumn(colId=0, filters=_chosen(chosen)))
    data = io.BytesIO()
    book.save(data)
    return data.getvalue()


def _chosen(dates: list[list[int]]) -> Filters:
    parts = ("year", "month", "day", "hour")
    return Filters(
        dateGroupItem=[
            DateGroupItem(
                **dict(zip(parts, date, strict=False)), dateTimeGrouping=parts[len(date) - 1]
            )
            for date in dates
        ]
    )
