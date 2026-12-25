"""
Mide el recálculo tras editar una celda: el dato del que dependen más fórmulas de cada libro.

Uso: python -m bench.recalculate [carpeta]. Los libros salen por número, sin su nombre.
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

from app.workbooks import EditError, OpenWorkbook, open_workbook
from paths import SAMPLES_DIR

ROUNDS = 5
# Celdas con número que se prueban por libro para hallar la de más dependientes.
CANDIDATES = 300


def number_cells(book: OpenWorkbook) -> list[tuple[int, int, int]]:
    """Celdas con un número escrito a mano, repartidas por todo el libro."""
    found = [
        (index, row, column)
        for index in range(len(book.info.sheets))
        for row, cells in book.sheet(index).rows.items()
        for column, cell in cells.items()
        if cell.formula is None and isinstance(cell.value, float)
    ]
    return found[:: max(1, len(found) // CANDIDATES)]


def edit(book: OpenWorkbook, spot: tuple[int, int, int]) -> tuple[int, float]:
    """Suma 1 a la celda. Devuelve cuántas fórmulas cambiaron y los segundos que tardó."""
    index, row, column = spot
    value = book.sheet(index).cell(row, column).value
    start = time.perf_counter()
    book.set_cell(index, row, column, value + 1)
    changed = book.recalculate()
    return sum(map(len, changed.values())), time.perf_counter() - start


def measure(path: Path) -> tuple[int, float, int, float]:
    book = open_workbook(path)
    for index in range(len(book.info.sheets)):
        book.sheet(index)
    start = time.perf_counter()
    book.load_formulas()
    load = time.perf_counter() - start
    loaded = book.count_formulas()
    results = []
    for spot in number_cells(book):
        try:
            results.append((edit(book, spot)[0], spot))
        except EditError:
            continue
    if not results:
        return loaded, load, 0, 0.0
    count, spot = max(results)
    return loaded, load, count, statistics.median(edit(book, spot)[1] for _ in range(ROUNDS))


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLES_DIR
    print("| Libro | Fórmulas | Cargar el motor | Fórmulas que cambian | Editar y recalcular |")
    print("|---|---|---|---|---|")
    for number, path in enumerate(sorted(folder.glob("*.xls[xm]")), 1):
        loaded, load, count, seconds = measure(path)
        print(f"| {number} | {loaded} | {load:.3f} s | {count} | {seconds * 1000:.1f} ms |")


if __name__ == "__main__":
    main()
