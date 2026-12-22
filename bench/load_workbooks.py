"""
Mide cuánto tarda en abrirse cada libro de una carpeta, con y sin openpyxl al lado.

Uso: python -m bench.load_workbooks [carpeta]. Los libros salen por número, sin su nombre.
"""

from __future__ import annotations

import statistics
import sys
import time
import warnings
from collections.abc import Callable
from pathlib import Path

import openpyxl

from app.workbooks import open_workbook
from paths import SAMPLES_DIR

ROUNDS = 5


def seconds(action: Callable[[], object], rounds: int = ROUNDS) -> float:
    """Mediana de varias corridas."""
    times = []
    for _ in range(rounds):
        start = time.perf_counter()
        action()
        times.append(time.perf_counter() - start)
    return statistics.median(times)


def read_all(path: Path) -> int:
    """Abre el libro y lee todas sus hojas. Devuelve cuántas celdas guarda."""
    book = open_workbook(path)
    sheets = [book.sheet(index) for index in range(len(book.info.sheets))]
    return sum(len(cells) for sheet in sheets for cells in sheet.rows.values())


def read_first(path: Path) -> None:
    """Lo que hace falta para mostrar la primera hoja."""
    open_workbook(path).sheet(0)


def main() -> None:
    warnings.simplefilter("ignore")
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLES_DIR
    print("| Libro | Celdas | Primera hoja | Todas las hojas | openpyxl |")
    print("|---|---|---|---|---|")
    for number, path in enumerate(sorted(folder.glob("*.xls[xm]")), 1):
        times = (
            seconds(lambda path=path: read_first(path)),
            seconds(lambda path=path: read_all(path)),
            seconds(lambda path=path: openpyxl.load_workbook(path), rounds=3),
        )
        shown = " | ".join(f"{value:.3f} s" for value in times)
        print(f"| {number} | {read_all(path)} | {shown} |")


if __name__ == "__main__":
    main()
