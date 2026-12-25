from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

from app.workbooks import WorkbookFileError, copy_workbook, open_workbook
from domain.sheets.display import plain_text
from domain.sheets.references import Area
from logging_config import level_from_debug, setup_logging
from paths import ROOT
from services.desktop.launcher import data_home, install_launcher
from services.desktop.window import WindowError, open_window, window_binary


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
    window = orders.add_parser("ventana", help="abre la ventana; es lo que se hace sin orden")
    window.add_argument("libro", type=Path, nargs="?")
    orders.add_parser("acceso", help="agrega la suite al menú de aplicaciones (Linux)")
    api = orders.add_parser("api", help="la API que lanza la ventana; no se usa a mano")
    api.add_argument("libro", type=Path, nargs="?")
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
        print("\t".join(plain_text(cell.value if cell else None) for cell in cells))
    return 0


def run_formulas(path: Path) -> int:
    """Cuenta las fórmulas; de las que no se calculan, dice el motivo y cuántas son."""
    try:
        book = open_workbook(path)
        calculation, loaded = book.load_formulas(), book.count_formulas()
    except WorkbookFileError as exc:
        print(exc, file=sys.stderr)
        return 1
    reasons = calculation.reasons()
    print(f"{loaded} fórmulas cargadas, {reasons.total()} sin calcular")
    for reason, count in reasons.most_common():
        print(f"  {count}\t{reason}")
    return 0


def run_window(path: Path | None) -> int:
    """Abre la ventana, con un libro si se da, y espera a que se cierre."""
    try:
        return open_window(window_binary(ROOT), ROOT, path)
    except WindowError as exc:
        print(exc, file=sys.stderr)
        return 1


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
    if args.order == "acceso":
        # sys.executable va sin resolver: el Python de .venv es un enlace al del sistema.
        print(install_launcher(ROOT, Path(sys.executable), data_home()))
        return 0
    if args.order == "api":
        # Se importa aquí: FastAPI tarda y las demás órdenes no lo usan.
        from entrypoints.api.run import run_api

        return run_api(args.libro, read_version())
    return run_window(args.libro if args.order == "ventana" else None)


if __name__ == "__main__":
    sys.exit(main())
