"""
Los casos de CSV que se midieron en el Excel del autor: qué lee y qué bytes escribe.

Los mide Agente_Suite_Ofimatica/juez/delimitados.py y quedan en excel_delimited.json. Su Excel usa
punto y coma como separador, coma decimal y punto de miles.
"""

from __future__ import annotations

import base64

_ANSI, _UTF8 = 6, 62

_TEXTS = {
    "ceros": "007;1;1,50;1.234,5;1.5;-3;+4;12%;$ 5\r\n",
    "fechas": "2026-12-25;25/12/2026;12:30;3-4;1/2;mar 5;1E3;2026-12-25 10:20\r\n",
    "logicos": "VERDADERO;TRUE;#N/A;#N/D;=1+2;+A1;-A1;@SUMA(1)\r\n",
    "comillas": 'a;"b;c";"d ""e""";f"g"h; "i;j";"k"l;"";""""\r\n',
    "comillas_y_mas": '"a""b"c;"d" ;"e"f"g";"h;i"j;k\r\n',
    "numero_entre_comillas": '"007";"1,5";"=1+2";"25/12/2026"\r\n',
    "salto": '"uno\r\ndos";3\r\n"cuatro\ncinco";6\r\n',
    "sin_cerrar": 'a;"b;c\r\nd;e\r\n',
    "espacios": " a ; 5 ;  ;\tb\r\n",
    "comas": "a,b,1\r\n2,3,4\r\n",
    "tabuladores": "a\tb\t1\r\n2\t3\t4\r\n",
    "sep_coma": "sep=,\r\na,b,1.5\r\n2,3,4\r\n",
    "solo_lf": "a;b\nc;d\n",
    "solo_cr": "a;b\rc;d\r",
    "mezclados": "a;b\nc;d\r\ne;f\rg;h",
    "vacias": "a;b\r\n\r\n;;\r\nc\r\n",
    "largo": "12345678901234567890;1234567890123456;0,1234567890123456789\r\n",
    "apostrofo": "'007;'a;=\"007\"\r\n",
}
_ACCENTS = "año;niñez \u20ac\r\n"

_CELLS = [
    [1, 1, "año;x", None],
    [1, 2, 'di "e"', None],
    [1, 3, "dos\nlineas", None],
    [1, 4, " borde ", None],
    [1, 5, "a,b", None],
    [1, 6, "a\tb", None],
    [2, 1, 1.5, None],
    [2, 2, 1234.5, "#.##0,00"],
    [2, 4, True, None],
    [2, 5, 0.125, "0%"],
    [2, 6, 7, "000"],
    [4, 2, 0.1234567890123, None],
    [4, 3, 12345678901234, None],
    [4, 5, "\u03c9\u2192", None],
    [6, 1, "a\rb", None],
    [6, 2, "007", "@"],
    [6, 3, "=NA()", None],
    [6, 4, -5, "0;[Rojo](0)"],
]


def _packed(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


CASES = {
    "reads": [
        *({"name": name, "bytes": _packed(text.encode("cp1252"))} for name, text in _TEXTS.items()),
        {"name": "tilde_cp1252", "bytes": _packed(_ACCENTS.encode("cp1252"))},
        {"name": "tilde_utf8_sin_bom", "bytes": _packed(_ACCENTS.encode())},
        {"name": "tilde_utf8_bom", "bytes": _packed(_ACCENTS.encode("utf-8-sig"))},
        {"name": "sep_con_bom", "bytes": _packed("sep=,\r\na,ñ\r\n".encode("utf-8-sig"))},
    ],
    "writes": [
        {"name": "ansi", "kind": _ANSI, "cells": _CELLS},
        {"name": "utf8", "kind": _UTF8, "cells": _CELLS},
        {"name": "una_vacia", "kind": _UTF8, "cells": [[2, 2, "a", None]]},
    ],
}
