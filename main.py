from __future__ import annotations

import argparse
import logging
import sys
import tomllib
from pathlib import Path

from app.workbooks import WorkbookFileError, copy_workbook, open_workbook
from domain.sheets.cells import CellError, Value
from domain.sheets.references import Area
from logging_config import level_from_debug, setup_logging
from paths import ROOT

logger = logging.getLogger(__name__)


def read_version() -> str:
    """Versión del proyecto, con pyproject.toml como fuente única."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="suite-ofimatica", description="Suite de ofimática de escritorio propia"
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {read_version()}")
    parser.add_argument("--debug", action="store_true", help="muestra mensajes de depuración")
    orders = parser.add_subparsers(dest="order", title="órdenes")
    copy = orders.add_parser("copiar", help="abre un libro y lo guarda sin cambios en otro archivo")
    copy.add_argument("origen", type=Path)
    copy.add_argument("destino", type=Path, help="archivo nuevo; si ya existe, no se toca")
    view = orders.add_parser("ver", help="muestra los valores de un rango en la terminal")
    view.add_argument("libro", type=Path)
    view.add_argument("--hoja", type=int, default=1, help="posición de la hoja, desde 1")
    view.add_argument("--rango", type=Area.parse, default=Area.parse("A1:H20"))
    formulas = orders.add_parser(
        "formulas", help="cuenta las fórmulas que se pueden calcular y las que no, sin sus valores"
    )
    formulas.add_argument("libro", type=Path)
    return parser


def run_view(path: Path, number: int, area: Area) -> int:
    """Escribe el rango con una fila por línea y las columnas separadas por tabulador."""
    try:
        book = open_workbook(path)
        if not 1 <= number <= len(book.info.sheets):
            raise WorkbookFileError(f"{path.name} tiene {len(book.info.sheets)} hojas.")
        sheet = book.sheet(number - 1)
    except WorkbookFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"{book.info.sheets[number - 1].name}, {area}")
    for row in range(area.top, area.bottom + 1):
        cells = (sheet.cell(row, column) for column in range(area.left, area.right + 1))
        print("\t".join(show_value(cell.value if cell else None) for cell in cells))
    return 0


def run_formulas(path: Path) -> int:
    """Cuenta las fórmulas; de las que no se calculan, dice el motivo y cuántas son."""
    try:
        calculation = open_workbook(path).load_formulas()
    except WorkbookFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    reasons = calculation.reasons()
    print(f"{calculation.loaded} fórmulas cargadas, {reasons.total()} sin calcular")
    for reason, count in reasons.most_common():
        print(f"  {count}\t{reason}")
    return 0


def show_value(value: Value) -> str:
    """El valor sin su formato de número: una fecha se ve como su número de serie."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "VERDADERO" if value else "FALSO"
    if isinstance(value, float):
        return f"{value:.15g}"
    return value.code if isinstance(value, CellError) else value


def run_copy(source: Path, target: Path) -> int:
    """Copia un libro y lo cuenta en una línea; devuelve 1 si no se pudo."""
    try:
        count = copy_workbook(source, target)
    except WorkbookFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"{count} partes copiadas sin cambios en {target}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(level_from_debug(args.debug))
    if args.order == "copiar":
        return run_copy(args.origen, args.destino)
    if args.order == "ver":
        return run_view(args.libro, args.hoja, args.rango)
    if args.order == "formulas":
        return run_formulas(args.libro)
    logger.info("Suite Ofimática %s: todavía no hay ventana que abrir", read_version())
    return 0


if __name__ == "__main__":
    sys.exit(main())
