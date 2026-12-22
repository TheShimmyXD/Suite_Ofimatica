from __future__ import annotations

import argparse
import logging
import sys
import tomllib
from pathlib import Path

from app.workbooks import WorkbookFileError, copy_workbook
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
    return parser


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
    logger.info("Suite Ofimática %s: todavía no hay ventana que abrir", read_version())
    return 0


if __name__ == "__main__":
    sys.exit(main())
