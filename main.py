from __future__ import annotations

import argparse
import logging
import sys
import tomllib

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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    setup_logging(level_from_debug(args.debug))
    logger.info("Suite Ofimática %s: todavía no hay ventana que abrir", read_version())
    return 0


if __name__ == "__main__":
    sys.exit(main())
