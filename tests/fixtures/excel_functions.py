"""
Lo que da el Excel 2024 en español (Colombia) en casos límite de las funciones que usa el autor.

Cada banco trae los datos de la hoja y cada fórmula con su resultado; entre llaves, una
matricial. FUNCTIONS son casos escritos a mano; SAMPLES, rejillas de formatos de TEXT y casos al
azar de DATEDIF y MATCH. Excel calculó el mismo libro que arma build_book.
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from domain.sheets.cells import CellError, Value
from domain.sheets.references import parse_cell
from paths import ROOT
from tests.fixtures.xlsx_package import Book, build_parts

FUNCTIONS = ROOT / "tests" / "fixtures" / "excel_functions.json"
SAMPLES = ROOT / "tests" / "fixtures" / "excel_samples.json"
# La fórmula n va en la fila n de esta columna: ROW() depende de ella.
FORMULA_COLUMN = "Z"


def read_cases(source: Path = FUNCTIONS) -> tuple[dict[str, object], list[tuple[str, Value]]]:
    """Datos por celda, y fórmulas con el resultado de Excel."""
    content = json.loads(source.read_text(encoding="utf-8"))
    cases = [
        (formula, CellError(result["error"]) if isinstance(result, dict) else result)
        for formula, result in content["cases"]
    ]
    return content["data"], cases


def read_date(source: Path = FUNCTIONS) -> datetime:
    """El día en que Excel calculó el banco."""
    return datetime.fromisoformat(json.loads(source.read_text(encoding="utf-8"))["date"])


def build_book(source: Path = FUNCTIONS) -> bytes:
    """El libro con los datos y las fórmulas, sin resultados guardados."""
    data, cases = read_cases(source)
    rows: dict[int, dict[int, str]] = {}
    formulas = {f"{FORMULA_COLUMN}{row}": f"={text}" for row, (text, _) in enumerate(cases, 1)}
    for reference, content in {**data, **formulas}.items():
        row, column = parse_cell(reference)
        rows.setdefault(row, {})[column] = _cell(reference, content)
    body = "".join(
        f'<row r="{row}">{"".join(xml for _, xml in sorted(cells.items()))}</row>'
        for row, cells in sorted(rows.items())
    )
    book = Book([f"<sheetData>{body}</sheetData>"], book_extra='<calcPr fullCalcOnLoad="1"/>')
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as package:
        for name, part in build_parts(book).items():
            package.writestr(name, part)
    return raw.getvalue()


def _cell(reference: str, content: object) -> str:
    if isinstance(content, str) and content.startswith("={"):
        array = f'<f t="array" ref="{reference}">{escape(content[2:-1])}</f>'
        return f'<c r="{reference}">{array}</c>'
    if isinstance(content, str) and content.startswith("="):
        return f'<c r="{reference}"><f>{escape(content[1:])}</f></c>'
    if isinstance(content, bool):
        return f'<c r="{reference}" t="b"><v>{int(content)}</v></c>'
    if isinstance(content, str):
        text = f'<is><t xml:space="preserve">{escape(content)}</t></is>'
        return f'<c r="{reference}" t="inlineStr">{text}</c>'
    return f'<c r="{reference}"><v>{content}</v></c>'
