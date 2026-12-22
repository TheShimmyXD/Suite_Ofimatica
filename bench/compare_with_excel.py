"""
Compara cada fórmula con el último valor que guardó Excel: cuántas difieren y qué funciones usan.

Uso: python -m bench.compare_with_excel [carpeta]. Los libros salen por número, sin valores. Los
que guardó otro programa no sirven de juez y se saltan.
"""

from __future__ import annotations

import math
import re
import sys
from collections import Counter
from pathlib import Path

from app.workbooks import open_workbook
from domain.formulas.inspection import formulas_in, functions_in
from paths import SAMPLES_DIR
from services.files.workbook_files import read_workbook

TOLERANCE = 1e-9
_RX_PROGRAM = re.compile(rb"<Application>Microsoft Excel</Application>")


def saved_by_excel(path: Path) -> bool:
    part = read_workbook(path).parts.get("docProps/app.xml")
    return part is not None and _RX_PROGRAM.search(part.data) is not None


def compare(path: Path) -> tuple[int, Counter[str]]:
    """Cuántas fórmulas tiene y, de las que difieren, cuántas usan cada grupo de funciones."""
    book = open_workbook(path)
    engine, total, different = book.load_formulas().engine, 0, Counter()
    for index, info in enumerate(book.info.sheets):
        sheet = book.sheet(index)
        for position, _, text in formulas_in(sheet):
            total += 1
            saved, result = sheet.cell(*position).value, engine.value(info.name, *position)
            if isinstance(saved, float) and isinstance(result, float):
                equal = math.isclose(saved, result, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
            else:
                equal = saved == result
            if not equal:
                different[", ".join(sorted(functions_in(text))) or "sin función"] += 1
    return total, different


def main() -> None:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLES_DIR
    for number, path in enumerate(sorted(folder.glob("*.xls[xm]")), 1):
        if not saved_by_excel(path):
            print(f"{number}: no lo guardó Excel")
            continue
        total, different = compare(path)
        print(f"{number}: {total} fórmulas, {different.total()} difieren {dict(different)}")


if __name__ == "__main__":
    main()
