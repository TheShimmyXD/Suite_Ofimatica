"""
Escribe helping_helps.json: lo que la API ofrece al escribir en helping.xlsx.

Lo usan las pruebas de la ventana; tests/app/test_formula_helps.py avisa si se queda viejo.

Uso, desde la raíz del proyecto: .venv/bin/python -m tests.fixtures.build_helps
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from app.formula_helps import helps_of
from app.workbooks import open_workbook
from paths import FIXTURES_DIR

TARGET = Path(__file__).with_name("helping_helps.json")


def offered() -> str:
    """Una función, un nombre o una tabla por línea."""
    found = asdict(helps_of(open_workbook(FIXTURES_DIR / "helping.xlsx")))
    parts = []
    for key, items in found.items():
        lines = ",\n".join(json.dumps(item, ensure_ascii=False) for item in items)
        parts.append(f'"{key}": [\n{lines}\n]')
    return "{\n" + ",\n".join(parts) + "\n}\n"


if __name__ == "__main__":
    TARGET.write_text(offered(), encoding="utf-8")
