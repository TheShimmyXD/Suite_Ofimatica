"""El libro helping.xlsx: nombres, una tabla y zonas que sumar, para escribir fórmulas con ayuda."""

from __future__ import annotations

from tests.fixtures.xlsx_package import HEAD, MAIN, SHEET_TYPE, Book

SHEETS = ["Hoja1", "Mi hoja", "Sumas", "Filtro"]
# Uno empieza como una función, otro no se ve y otro es solo de la segunda hoja.
NAMES = {
    "Tasa": "'Mi hoja'!$B$1",
    "Sumando": "Hoja1!$A$1:$A$3",
    "Venta_media": "Hoja1!$B$2",
    "Constante": "0.19",
}
COLUMNS = ("Mes", "Costo total", "Nota #1", "Costo")

# Zonas de Sumas: esquina y filas. Un texto que empieza por = es fórmula; None, vacía.
ZONES: dict[str, list[list[object]]] = {
    "A1": [[1], [2], [3]],
    "C1": [[1], [2], [3], [None], [None], [7]],
    "E1": [[1], ["x"], [3], [4]],
    "G1": [[1], [2], ["=SUM(G1:G2)"], [4], [5]],
    "I1": [["Total"], [2], [3]],
    "K1": [["=1+1"], ["=K1*2"]],
    "M1": [[1], [2], ["=SUM(M1:M2)"], [4], ["=SUM(M4:M4)"]],
    "O1": [["x"], ["y"]],
    "A20": [[1, 2, 3]],
    "A22": [["n", 2, 3]],
    "A24": [[1, None, 3]],
    "A30": [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
    "F30": [[1, 2, "=SUM(F30:G30)"], [4, 5, "=SUM(F31:G31)"], [7, 8, None]],
    "K30": [["a", "b"], [1, 2], [3, 4]],
    "A40": [["=1/0"], [2]],
    "C40": [[True], [2]],
    # Subtotales: uno solo, con un vacío en medio, con un texto en medio, y en una fila.
    "A50": [[1], [2], ["=SUM(A50:A51)"]],
    "C50": [[1], ["=SUM(C50:C50)"], [None], [2], ["=SUM(C53:C53)"]],
    "K50": [[1], ["=SUM(K50:K50)"], ["x"], [4], ["=SUM(K53:K53)"]],
    "S50": [[1, "=SUM(S50:S50)", 3, "=SUM(U50:U50)"], [None, 1, 2, "=SUM(T51:U51)"]],
    # Fórmulas que suman pero no son solo una suma.
    "G50": [[1], ["=SUM(G50:G50)+1"], [3]],
    "I50": [[1], ["=SUBTOTAL(9,I50:I50)"], [3]],
}


def _letters(column: int) -> str:
    return chr(64 + column)


def _cell(spot: str, value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return f'<c r="{spot}" t="b"><v>{int(value)}</v></c>'
    if isinstance(value, str) and value.startswith("="):
        return f'<c r="{spot}"><f>{value[1:]}</f></c>'
    if isinstance(value, str):
        return f'<c r="{spot}" t="inlineStr"><is><t>{value}</t></is></c>'
    return f'<c r="{spot}"><v>{value}</v></c>'


def _sheet(zones: dict[str, list[list[object]]], hidden: tuple[int, ...] = ()) -> str:
    """Las zonas puestas en su sitio. Ninguna pasa de la columna Z."""
    rows: dict[int, dict[int, str]] = {}
    for corner, lines in zones.items():
        left, top = ord(corner[0]) - 64, int(corner[1:])
        for row, line in enumerate(lines, top):
            for column, value in enumerate(line, left):
                rows.setdefault(row, {})[column] = _cell(f"{_letters(column)}{row}", value)
    text = "".join(
        f'<row r="{row}"{" hidden=" + chr(34) + "1" + chr(34) if row in hidden else ""}>'
        + "".join(cell for _, cell in sorted(cells.items()))
        + "</row>"
        for row, cells in sorted(rows.items())
    )
    return f"<sheetData>{text}</sheetData>"


def helping() -> Book:
    first = _sheet(
        {
            "A1": [[1, 10], [2, 20], [3, 30]],
            "H3": [list(COLUMNS), ["ene", 100, "a", 1], ["feb", 200, "b", 2], ["mar", 300, "c", 3]],
        }
    )
    merged = '<mergeCells count="1"><mergeCell ref="D5:E6"/></mergeCells>'
    columns = "".join(f'<tableColumn id="{i}" name="{name}"/>' for i, name in enumerate(COLUMNS, 1))
    table = (
        f'{HEAD}<table xmlns="{MAIN}" id="1" name="Ventas" displayName="Ventas" ref="H3:K6"'
        ' totalsRowShown="0"><autoFilter ref="H3:K6"/>'
        f'<tableColumns count="{len(COLUMNS)}">{columns}</tableColumns></table>'
    )
    filtered = _sheet({"A1": [["n"], [1], [2], [1], [2]]}, hidden=(3, 5)) + (
        '<autoFilter ref="A1:A5"><filterColumn colId="0"><filters><filter val="1"/></filters>'
        "</filterColumn></autoFilter>"
    )
    names = "".join(f'<definedName name="{n}">{text}</definedName>' for n, text in NAMES.items())
    names += '<definedName name="Local" localSheetId="1">\'Mi hoja\'!$A$1</definedName>'
    names += '<definedName name="Oculto" hidden="1">Hoja1!$A$1</definedName>'
    names += (
        '<definedName name="_xlnm._FilterDatabase" localSheetId="3" hidden="1">'
        "Filtro!$A$1:$A$5</definedName>"
    )
    return Book(
        [
            f'{first}{merged}<tableParts count="1"><tablePart r:id="rId1"/></tableParts>',
            _sheet({"A1": [[5, 0.19], [6, None], [7, None]]}),
            _sheet(ZONES),
            filtered,
        ],
        {"xl/tables/table1.xml": table},
        [("table", "../tables/table1.xml")],
        {"xl/tables/table1.xml": f"{SHEET_TYPE}.table+xml"},
        book_extra=f"<definedNames>{names}</definedNames>",
        sheet_names=SHEETS,
    )
