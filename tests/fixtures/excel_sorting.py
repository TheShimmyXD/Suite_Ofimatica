"""
Qué deja el Excel 2024 del autor al ordenar y filtrar.

SORTS son los casos sobre sorting.xlsx, un libro por caso, con sus pasos unidos por ` ;; `:
  `A1:G9 ordena B`                 por la columna B, con encabezado; también `B desc` y `B,C desc`
  `A2:G9 ordena B sin encabezado`  también `con mayúsculas` y `de lado` (la clave es una fila)
  `B4 botón asc`                   elegir y pulsar el botón de la cinta: Excel busca la lista
  `A1:G9 filtra 2 >15`             por la segunda columna; `>=10 y <25`, `a* o u*`, `valores 10|20`,
                                   `primeros 3`, `últimos 2`, `primeros% 50` y `dinámico 33`
                                   `B4 pone filtro` es el botón Filtro de la cinta
  `filtro ordena B`                ordenar desde el filtro que hay puesto
  y escribir antes, como en excel_copying.py.
TEXTS son textos que se ordenan de menor a mayor, desde su orden y desde el contrario.
El banco (excel_sorting.json) lo escribe Agente_Suite_Ofimatica/juez/ordenar.py.
"""

from __future__ import annotations

from dataclasses import replace
from xml.etree import ElementTree

from paths import ROOT
from services.ooxml.package import Package, read_package
from services.ooxml.workbook_reader import read_workbook_info
from tests.fixtures.excel_copying import copying_summary

BANK = ROOT / "tests" / "fixtures" / "excel_sorting.json"

SORTS = [
    "A1:G9 ordena A", "A1:G9 ordena A desc", "A1:G9 ordena B", "A1:G9 ordena B desc", "A1:G9 ordena B,A", "A1:G9 ordena B desc,A desc",
    "A1:G9 ordena C", "A1:G9 ordena D", "A1:G9 ordena E", "A1:G9 ordena G", "A1:C9 ordena B", "A2:G9 ordena B sin encabezado", "B1:B9 ordena B",
    "A1:G9 ordena A con mayúsculas", "A20:C22 ordena 20 de lado", "A20:C22 ordena 21 de lado", "A20:C22 ordena A sin encabezado",
    "J1:J12 ordena J", "J1:J12 ordena J desc", "A30:D32 ordena A sin encabezado", "A30:D32 ordena D desc sin encabezado", "A29:D33 ordena A",
    "B4 botón asc", "A2 botón desc", "J4 botón asc", "A21 botón asc", "A30 botón asc", "L2 botón asc", "P5 botón asc", "A1:G9 botón asc", "A2:G9 botón desc",
    "A1:G9 filtra 2 >15 ;; filtro ordena B", "A1:G9 filtra 2 >15 ;; filtro ordena A desc", "A1:G9 filtra 2 >15 ;; A1:G9 ordena A", "A1:G9 filtra 2 >15 ;; B4 botón asc",
    "H2 = =A2 ;; H3 = =$A3 ;; H4 = =A$4 ;; H5 = =$A$5 ;; A1:H9 ordena B", "A2:A9 = {B2:B9*2} ;; A1:G9 ordena B", "H2:H9 = {B2:B9*2} ;; A1:H9 ordena B",
    "H2 = {SUM(B2:C2)} ;; A1:H9 ordena B", "1:12 ordena B", "A:G ordena B", "A1:G12 ordena B", "A1:G9 ordena A ;; A1:G9 ordena A",
    "B6 = =1/0 ;; A1:G9 ordena B", "A1:G9 ordena H",
]  # fmt: skip


def with_filter(area: str, column: int, chosen: str) -> Package:
    """sorting.xlsx con ese filtro escrito en su primera hoja, sin aplicar."""
    package = read_package((ROOT / "tests" / "fixtures" / "xlsx" / "sorting.xlsx").read_bytes())
    name = read_workbook_info(package).sheets[0].part
    part = package.parts[name]
    rule = f'<filterColumn colId="{column}"><filters>{chosen}</filters></filterColumn>'
    written = f'</sheetData><autoFilter ref="{area}">{rule}</autoFilter>'.encode()
    package.parts[name] = replace(part, data=part.data.replace(b"</sheetData>", written))
    return package


def sorting_summary(package: Package) -> dict[str, str]:
    """El libro como copying_summary, con lo que dice cada filtro y cada orden guardado."""
    found = copying_summary(package)
    for sheet in read_workbook_info(package).sheets:
        root = ElementTree.fromstring(package.parts[sheet.part].data)
        for node in root:
            name = node.tag.rpartition("}")[2]
            if name in ("autoFilter", "sortState"):
                found[f"{sheet.name} {name}"] = _written(node)
    for name, part in package.parts.items():
        if "/tables/" in name and name.endswith(".xml"):
            for node in ElementTree.fromstring(part.data):
                if (kind := node.tag.rpartition("}")[2]) in ("autoFilter", "sortState"):
                    found[f"{name.rpartition('/')[2]} {kind}"] = _written(node)
    return found


def _written(node: ElementTree.Element) -> str:
    """Una etiqueta y lo que lleva dentro, sin sus espacios de nombres."""
    name = node.tag.rpartition("}")[2]
    said = "".join(f" {key.rpartition('}')[2]}={value}" for key, value in sorted(node.items()))
    inside = "".join(map(_written, node))
    return f"<{name}{said}>{inside}"


# Un filtro por caso; lo que importa es qué filas esconde y cómo queda escrito.
FILTERS = [
    *(f"A1:G9 filtra 2 {rule}" for rule in (
        ">15", ">=20", "<20", "<=20", "=10", "<>10", "=", "<>", ">=10 y <25", "=5 o =30", "valores 10|20", "valores $10.00|$20.00", "valores $ 10,00|=", "valores =",
        "primeros 3", "últimos 2", "primeros 1", "últimos 3", "primeros% 50", "últimos% 30", "dinámico 33", "dinámico 34")),
    *(f"A1:G9 filtra 1 {rule}" for rule in (
        "a*", "=a*", "*an*", "<>*an*", "?ango", "MANGO", "=mango", "arbol", "nam*", ">m", "<m", ">=mango", "a* o u*", "valores pera|uva", "valores PERA", "valores p*|uva", "valores pera", "~*", "<>uva")),
    *(f"A1:G9 filtra 3 {rule}" for rule in (">46050", ">=01/01/2026 y <=31/01/2026", "=30/01/2026", "=46052", "dinámico 21", "dinámico 25", "valores 30/01/2026")),
    "A1:G9 filtra 4 >30", "A1:G9 filtra 7 =", "A1:G9 filtra 7 <>", "A1:G9 filtra 7 *partes*", "A1:G9 filtra 7 uno dos",
    *(f"J1:J12 filtra 1 {rule}" for rule in (
        "7", "=7", "12", "=12", ">0", "<0", "<>7", "=", "<>", "VERDADERO", "=VERDADERO", "TRUE", "#N/A", "=#N/A", "*", "<>*", "a", " a", "*1*", "valores 7|12", "valores =", "valores VERDADERO|#N/A", "primeros 2", ">a", "<z")),
    "A1:G9 filtra 2 >15 ;; A1:G9 filtra 1 *a*", "A1:G9 filtra 2 >15 ;; B3 = 50", "A1:G9 filtra 2 >15 ;; B2 = 1", "A1:G5 filtra 2 >15", "A1 filtra 2 >15", "B1:C9 filtra 1 >15",
]  # fmt: skip
TEXTS = [
    "a", "A", "á", "Á", "\xe0", "\xe4", "b", "B", "n", "N", "ñ", "Ñ", "o", "z", "ab", "Ab", "AB", "áb", "aB", "ac", "a b", "a-b", "a'b", "a_b", "a.b", "a,b", "ab1", "ab-1", "-ab",
    "'ab", "_ab", ".ab", " ab", "ab ", "a1", "a10", "a2", "a01", "1", "10", "2", "01", "1a", "-1", "+1", "1.5", "1,5", "%", "$", "$5", "#", "&", "(a)", "[a]", "{a}", "*", "/", "\\", ":", ";", "!", "¡",
    "?", "¿", "@", "\"", "^", "`", "\xb4", "~", "|", "<", "=", ">", "+", "\xb0", "\u20ac", "ch", "cz", "ci", "ll", "lz", "li", "canon", "cañon", "cañón", "canoso", "co-op", "coop", "co op", "coopa", "co-opa", "resume", "résumé", "Resume",
    "\xe7", "c", "d", "\xdf", "ss", "st", "\u0153", "oe", "of", "\xe6", "ae", "af", "\xf8", "p", "ü", "u", "v", "mes 1", "mes 10", "mes 2", "mes-2", "mes_2", "a\u00a0b", "a\nb", "a\tb", "\xbd", "\xb2", "\u2013", "\u2014", "\u2026", "\u2022", "\u03b1", "\u03b2", "\u044f", "\u65e5",
]  # fmt: skip
SORTS += [
    "A1:G9 ordena G desc", "A2:G9 ordena G sin encabezado", "A1:G9 ordena A ;; A1:G9 ordena B", "A1:G9 ordena A ;; A20:C22 ordena A sin encabezado",
    "A20:B22 filtra 1 * ;; A1:G9 ordena A", "A6 = zz ;; A1:G9 ordena A desc", "D3 = 7 ;; A1:G9 ordena A", "H3 = =Hoja2!B3+H2 ;; H2 = 1 ;; A1:H9 ordena A", "H5 = =SUM(B4:B6)+C5 ;; A1:H9 ordena A",
    "H8 = =A1 ;; A1:H9 ordena B", "H3 = =XFD1048576 ;; A1:H9 ordena A",
]  # fmt: skip
FILTERS += [
    "A1:G9 filtra 2 >15 ;; quita condiciones", "A1:G9 filtra 2 >15 ;; quita filtro", "A1:G9 filtra 2 >15 ;; A1:G9 filtra 2", "A1:G9 filtra 2 >15 ;; B3 = 50 ;; vuelve a aplicar",
    "A1:G9 filtra 2 >15 ;; A20:C22 filtra 1 y", "A1:G9 filtra 2 >15 ;; A1:G9 ordena A ;; quita filtro", "A1:G9 filtra 1 pera", "A1:G9 filtra 2 >15 ;; A10 = 9 ;; vuelve a aplicar", "A20 filtra 1 x",
]  # fmt: skip
FILTERS += [
    *(f"J1:J12 filtra 1 {rule}" for rule in (
        "<>12", "<>a", "<>VERDADERO", "<>#N/D", "#N/D", "=7 o >100", "=12 o >100", "a*", "?a", "a* o =7", ">=12", "<=12", ">=a", "=VERDADERO o >100", ">FALSO", "dinámico 33")),
    *(f"A1:G9 filtra 2 {rule}" for rule in (
        "=10 o >100", "=$10,00 o >100", "<>$10,00", "= o >25", "<> y <15", "primeros% 1", "primeros 500")),
    "A1:G9 filtra 2 primeros% 40", "A1:G9 filtra 2 primeros% 60", "A1:G9 filtra 3 primeros% 1", "A1:G9 filtra 3 últimos% 45",
    "A1:G9 filtra 1 primeros 2", "A1:G9 filtra 3 primeros 2", "A1:G9 filtra 3 dinámico 33", "A1:G9 filtra 3 dinámico 17",
    "A1:G9 filtra 1 *an* ;; A1:G9 filtra 2 primeros 2", "A1:G9 filtra 1 *an* ;; A1:G9 filtra 2 dinámico 33",
    "N1 = x ;; N2 = 10 ;; N3 = 40 ;; N1:N3 filtra 1 dinámico 21", "N1 = x ;; N2 = =\" \" ;; N3 = 40 ;; N1:N3 filtra 1 =",
    "B4 pone filtro", "B4:C6 pone filtro", "A1:G1 pone filtro", "Z50 pone filtro", "J3 pone filtro", "A21 pone filtro", "B:B filtra 1 >15",
    "A1:G9 filtra 2 >15 ;; B4 pone filtro", "A1:G9 filtra 2 >15 ;; J3 pone filtro", "A1:G9 filtra 2 >15 ;; A1:G9 filtra 2 <15",
]  # fmt: skip
# Sobre table.xlsx, que tiene una tabla con totales en B3:D8.
TABLE_FILTERS = [
    "B3:D7 filtra 2 >500", "C5 filtra 2 >500", "B3:D7 filtra 2 >500 ;; F3:F7 filtra 1 >15", "C5 pone filtro", "B3:D7 filtra 2 >500 ;; C5 pone filtro",
    "B3:D7 filtra 2 >500 ;; tabla sin condiciones", "B3:D7 filtra 2 >500 ;; C7 = 1 ;; tabla vuelve", "F5 pone filtro", "tabla sin flechas ;; C5 pone filtro",
]  # fmt: skip


def _dates(*groups: tuple[int, ...]) -> str:
    names = ("year", "month", "day", "hour", "minute", "second")
    return "".join(
        "<dateGroupItem "
        + "".join(f'{name}="{part}" ' for name, part in zip(names, group, strict=False))
        + f'dateTimeGrouping="{names[len(group) - 1]}"/>'
        for group in groups
    )


# Filtros escritos en el archivo, que Excel vuelve a aplicar: el rango, la columna y lo marcado.
DATE_FILTERS = {
    "mes": ("A1:G9", 2, _dates((2026, 1))),
    "año": ("A1:G9", 2, _dates((2026,))),
    "día": ("A1:G9", 2, _dates((2026, 1, 30))),
    "año y mes": ("A1:G9", 2, _dates((2025,), (2026, 1))),
    "día y texto": ("A1:G9", 2, '<filter val="28/02/2026"/>' + _dates((2026, 1, 30))),
    "hora 0": ("A1:G9", 2, _dates((2026, 1, 30, 0))),
    "hora 5": ("A1:G9", 2, _dates((2026, 1, 30, 5))),
    "número sin formato": ("J1:J12", 0, _dates((1900,))),
    "número con moneda": ("A1:G9", 1, _dates((1900, 1))),
}
# Un carácter solo, para saber en qué orden van.
CHARACTERS = [chr(code) for code in (*range(0x20, 0x7F), *range(0xA0, 0x180), 0x192, 0x218, 0x219, 0x21A, 0x21B, *range(0x2010, 0x2040), 0x20AC, 0x2116, 0x2122, *range(0x2190, 0x2196), 0x2202, 0x2206, 0x2211, 0x221A, 0x221E, 0x2248, 0x2260, 0x2264, 0x2265, 0x25A0, 0x25CF, 0x2713, *range(0x391, 0x3CA), *range(0x410, 0x450)) if chr(code).isprintable() or code == 0xA0]  # fmt: skip
# ¿La primera fila es un encabezado? Filas con sus valores, la clave y el aspecto de la primera:
# va arriba el valor más grande, que solo se queda en su sitio si Excel lo toma por encabezado.
_LOOKS = (
    "negrita",
    "cursiva",
    "relleno",
    "color",
    "tamaño",
    "borde",
    "centrado",
    "formato",
    "ajuste",
    "subrayado",
    "letra",
)
HEADINGS: dict[str, tuple[list[list[object]], int, str]] = {
    "textos": ([["zz"], ["b"], ["a"]], 1, ""),
    "texto y números": ([["zz"], [2], [1]], 1, ""),
    "número y textos": ([[9], ["b"], ["a"]], 1, ""),
    "números": ([[9], [2], [1]], 1, ""),
    "número y texto debajo": ([[9], ["2"], ["1"]], 1, ""),
    "dos filas": ([["zz"], [1]], 1, ""),
    "dos filas de texto": ([["zz"], ["a"]], 1, ""),
    "texto y otra de números": ([["zz", "yy"], ["b", 2], ["a", 1]], 1, ""),
    "clave en la de números": ([["zz", "yy"], ["b", 2], ["a", 1]], 2, ""),
    "dos de texto": ([["zz", "yy"], ["b", "d"], ["a", "c"]], 1, ""),
    "tres, una de números": ([["zz", "yy", "xx"], ["b", "d", 2], ["a", "c", 1]], 1, ""),
    "tres, dos con texto arriba": ([["zz", "yy", 5], ["b", 7, 2], ["a", 8, 1]], 1, ""),
    "tres, una con texto arriba": ([["zz", 9, 5], [3, 7, 2], [2, 8, 1]], 1, ""),
    "año arriba": ([["zz", 2025], ["b", 2], ["a", 1]], 1, ""),
    "arriba vacía": ([["zz", None], ["b", 2], ["a", 1]], 1, ""),
    "clave vacía arriba": ([[None, "zz"], ["b", 2], ["a", 1]], 1, ""),
    "segunda vacía": ([["zz"], [None], [1], [2]], 1, ""),
    "segunda vacía y otra": ([["zz", "yy"], [None, 5], [1, 4], [2, 3]], 1, ""),
    "segunda texto, luego números": ([["zz"], ["b"], [1], [2]], 1, ""),
    "segunda número, luego textos": ([["zz"], [1], ["b"], ["a"]], 1, ""),
    "booleano debajo": ([["zz"], [True], [False]], 1, ""),
    "error debajo": ([["zz"], ["=NA()"], ["=NA()"]], 1, ""),
    "fecha debajo": ([["zz"], ["=DATE(2026,1,2)"], ["=DATE(2026,1,1)"]], 1, ""),
    "fórmula de texto arriba": ([['="zz"'], [2], [1]], 1, ""),
    "iguales": ([["zz"], ["zz"], ["a"]], 1, ""),
    "largo": ([["zz un encabezado bien largo"], ["b"], ["a"]], 1, ""),
    **{f"textos con {look}": ([["zz"], ["b"], ["a"]], 1, look) for look in _LOOKS},
    **{f"números con {look}": ([[9], [2], [1]], 1, look) for look in _LOOKS},
    **{f"dos columnas, segunda con {look}": ([["zz", "yy"], ["b", "d"], ["a", "c"]], 1, f"{look} B") for look in ("negrita", "relleno", "borde")},
    **{f"número en la fila {depth}": ([["zz"], *([["b"]] * (depth - 2)), [1], ["a"]], 1, "") for depth in (4, 5, 6, 10, 20, 60)},
    "número arriba, textos debajo": ([["zz", 9], ["b", "t"], ["a", "s"]], 1, ""),
    "booleano en otra columna": ([["zz", "yy"], ["b", True], ["a", False]], 1, ""),
    "error en otra columna": ([["zz", "yy"], ["b", "=NA()"], ["a", "=NA()"]], 1, ""),
    "vacía debajo": ([["zz", "yy"], ["b", None], ["a", None]], 1, ""),
    "distinta la segunda fila": ([["zz", "yy"], ["b", "d"], ["a", "c"]], 1, "relleno B2"),
    "distinta la tercera fila": ([["zz", "yy"], ["b", "d"], ["a", "c"]], 1, "relleno B3"),
    "borde en la segunda fila": ([["zz", "yy"], ["b", "d"], ["a", "c"]], 1, "borde A2:B2"),
    "todo en negrita": ([["zz"], ["b"], ["a"]], 1, "negrita todo"),
    "negrita y número arriba": ([["zz", 9], ["b", 2], ["a", 1]], 1, "negrita"),
}  # fmt: skip
# Buscar: qué hay en cada celda (valor o fórmula, y formato), y qué se busca.
CELLS: dict[str, tuple[object, str]] = {
    "A1": ("Casa", ""), "A2": ("casa grande", ""), "A3": ("cása", ""), "A4": ("100%", "@"), "A5": ("a*b", ""), "A6": ("a?b", ""), "A7": ("a~b", ""), "A8": ("12.5", "@"), "A9": ("casa oculta", ""), "A10": ("  x", ""),
    "B1": (12.5, '"$"#,##0.00'), "B2": ("=B1*2", ""), "B3": ("=SUM(B1:B2)", ""), "B4": (0.5, "0%"), "B5": (1234567, "#,##0"), "B6": (1234567890123, ""), "B7": (0.1, ""), "B8": ("=0.1+0.2", ""), "B9": (12.5, ""), "B10": (-12, "0;(0)"),
    "C1": (46052, "dd/mm/yyyy"), "C2": (True, ""), "C3": ("=NA()", ""), "C4": ('="casa"&"2"', ""), "C5": ('=""', ""), "C6": (12, ";;;"), "C7": (46052.5, "dd/mm/yyyy hh:mm"), "C8": ("uno\ndos", ""), "C9": (123456, "0.00E+00"),
}  # fmt: skip
_WHATS = [
    "casa", "Casa", "cása", "cas*a", "casa*", "c?sa", "*a", "a*b", "a~*b", "a?b", "a~?b", "a~~b", "a~b", "12", "12.5", "12,5", "$12", "=", "=B1", "SUM", "SUMA", "B1", "46052", "30/01/2026", "2026", "VERDADERO", "TRUE", "#N/A", "NA", "50%", "0.5", "0,5",
    "1234567", "1.234.567", "1,234,567", "1234567890123", "0.1", "0,1", "0.3", "x", " x", "uno", "uno*dos", "\n", "(12)", "-12", "*", "?", "????", "1.23E+05", "12:00", "&",
]  # fmt: skip
# (qué, en fórmulas o en valores, celda entera, mayúsculas)
FINDS = [
    *((what, look, whole, False) for what in _WHATS for look in ("fórmulas", "valores") for whole in (False, True)),
    *((what, look, whole, True) for what in ("casa", "Casa", "CASA", "sum", "b1") for look in ("fórmulas", "valores") for whole in (False, True)),
]  # fmt: skip
# (qué, por qué, celda entera, mayúsculas)
REPLACES = [
    ("casa", "hogar", False, False), ("casa", "hogar", True, False), ("casa", "hogar", False, True), ("12", "99", False, False), ("12.5", "7", True, False), ("B1", "B4", False, False), ("SUM", "MAX", False, False), ("a*", "z", False, False), ("a~*b", "z", False, False), ("casa", "", False, False), ("casa", "", True, False),
    ("casa", "=1+1", True, False), ("casa", "5", True, False), ("Casa", "1/2/2026", True, True), ("casa", "'5", True, False), ("casa", "50%", True, False), ("casa", "VERDADERO", True, False), ("=", "", False, False), ("=B1*2", "=B1*", True, False), ("*2", "*", False, False), ("0.5", "0.7", False, False), ("50%", "70%", False, False), ("50", "70", False, False), ("100%", "5", False, False),
    ("46052", "46053", False, False), ("30/01/2026", "31/01/2026", False, False), ("2026", "2025", False, False), ("TRUE", "FALSE", False, False), ("VERDADERO", "FALSO", False, False), ("x", "y", False, False), ("\n", " ", False, False), ("?", "z", False, False), ("s", "S", False, False), ("a", "aa", False, False), ("1", "2", False, False), ("~~", "-", False, False), ("casa", "a&b", False, False), ("casa", "~*", False, False), ("casa", "MAYOR", False, False), ("nada de esto", "x", False, False),
]  # fmt: skip
