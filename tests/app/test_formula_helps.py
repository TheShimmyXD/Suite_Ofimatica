"""Lo que se ofrece al escribir una fórmula, contra lo que ofrece Excel (excel_helps.json)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.desk import WorkbookDesk
from app.desk_views import DeskError
from domain.formulas.function_help import FUNCTION_HELPS, UNLISTED
from domain.formulas.function_names import SPANISH_NAMES
from paths import FIXTURES_DIR
from tests.fixtures.build_helps import TARGET, offered

BANK = json.loads((Path(__file__).parents[1] / "fixtures" / "excel_helps.json").read_text("utf-8"))
# Las de Excel que la suite rechaza al escribir, y tres que conoce con otro nombre o no conoce.
NOT_OFFERED = {"LAMBDA", "LET", "RDTR", "SERVICIOWEB", "VALOR.CAMPO"}
# Su ventana numera los argumentos que se repiten; Ctrl+Mayús+A, no.
NUMBERED = {
    "CONTAR.SI.CONJUNTO", "MAX.SI.CONJUNTO", "MIN.SI.CONJUNTO", "ORDENARPOR",
    "PROMEDIO.SI.CONJUNTO", "SI.CONJUNTO", "SUMAR.SI.CONJUNTO",
}  # fmt: skip
BY_NAME = {item.name: item for item in FUNCTION_HELPS}


@pytest.fixture(scope="module")
def desk() -> WorkbookDesk:
    desk = WorkbookDesk()
    desk.open(FIXTURES_DIR / "helping.xlsx")
    return desk


def test_functions_are_the_ones_excel_lists(desk: WorkbookDesk) -> None:
    listed = {
        label
        for (_, _, steps, _), (seen, _) in BANK["lista"]
        if re.fullmatch("=[a-z]", steps[0])
        for label in seen[0]["list"] or []
    }
    helps = desk.helps()
    others = {item.name for item in (*helps.names, *helps.tables)}
    assert set(BY_NAME) == listed - others - NOT_OFFERED
    assert {SPANISH_NAMES[name] for name in UNLISTED}.isdisjoint(listed)


def test_arguments_are_the_ones_excel_inserts() -> None:
    measured = BANK["argumentos"]
    for name, item in BY_NAME.items():
        # INDICE, BUSCAR y AGREGAR tienen dos formas: Excel abre otra ventana en vez de meterlas.
        if len(item.forms) == 1:
            plain = ";".join(argument.strip("[]") for argument in item.forms[0])
            if name in NUMBERED:
                plain = re.sub(r"1(?=;)", "", plain)
            assert f"={name}({plain})" == measured[name].replace(" ", "_")


@pytest.mark.parametrize(
    ("name", "forms"),
    # Leídas de la ventana de Excel el 2026-12-23.
    [
        ("SUMA", [("número1", "[número2]", "...")]),
        ("HOY", [()]),
        ("SI", [("prueba_lógica", "[valor_si_verdadero]", "[valor_si_falso]")]),
        ("SI.CONJUNTO", [("prueba_lógica1", "valor_si_verdadero1", "...")]),
        ("SUMAR.SI.CONJUNTO", [("rango_suma", "rango_criterios1", "criterio1", "...")]),
        ("CONTAR.SI.CONJUNTO", [("rango_criterios1", "criterio1", "...")]),
        ("ORDENARPOR", [("matriz", "por_matriz1", "[orden1]", "...")]),
        ("CAMBIAR", [("expresión", "valor1", "resultado1", "[predeterminado_o_valor2",
                      "resultado2]", "...")]),
        ("BUSCARV", [("valor_buscado", "matriz_tabla", "indicador_columnas", "[rango]")]),
        ("DESREF", [("ref", "filas", "columnas", "[alto]", "[ancho]")]),
        ("PAGO", [("tasa", "nper", "va", "[vf]", "[tipo]")]),
        ("TRUNCAR", [("número", "[núm_decimales]")]),
        ("IMAGEN", [("origen", "[texto_alternativo]", "[dimensiones]", "[alto]", "[ancho]")]),
        ("BUSCAR", [("valor_buscado", "vector_de_comparación", "[vector_resultado]"),
                    ("valor_buscado", "matriz")]),
        ("INDICE", [("matriz", "núm_fila", "[núm_columna]"),
                    ("ref", "núm_fila", "[núm_columna]", "[núm_área]")]),
    ],
)  # fmt: skip
def test_arguments_that_may_be_left_out_go_in_brackets(name: str, forms: list) -> None:
    assert list(BY_NAME[name].forms) == forms


def test_names_and_tables_of_the_book(desk: WorkbookDesk) -> None:
    helps = desk.helps()
    names = {(item.name, item.sheet) for item in helps.names}
    # El oculto y el del filtro no se ofrecen.
    assert names == {
        ("Tasa", None), ("Sumando", None), ("Venta_media", None), ("Constante", None), ("Local", 1),
    }  # fmt: skip
    (table,) = helps.tables
    assert (table.name, table.sheet) == ("Ventas", 0)
    assert table.columns == ("Mes", "Costo total", "Nota #1", "Costo")
    assert (table.body.top, table.body.bottom) == (4, 6)


def test_functions_only_excel_calculates_are_marked(desk: WorkbookDesk) -> None:
    calculated = {item.name: item.calculated for item in desk.helps().functions}
    assert calculated["SUMA"]
    assert not calculated["PRONOSTICO.ETS"]


def test_without_a_book_there_is_nothing_to_offer() -> None:
    with pytest.raises(DeskError):
        WorkbookDesk().helps()


def test_file_for_the_window_is_up_to_date() -> None:
    assert TARGET.read_text(encoding="utf-8") == offered()
