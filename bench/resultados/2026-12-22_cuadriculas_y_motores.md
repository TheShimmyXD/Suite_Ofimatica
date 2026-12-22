# Cuadrículas y motores de fórmulas

Medido el 2026-12-22. Versiones, licencias y fechas: npm y PyPI, el mismo día.

## Cuadrículas

La misma hoja de 5 000 filas x 26 columnas (130 000 celdas), en el MiniBrowser de WebKitGTK
2.52.6, ventana de 1024 x 730, pantalla de 60 Hz. Desplazamiento de 3 filas por cuadro durante
3 s. Dos rondas; se dan las dos cifras cuando cambian. Los datos ya estaban en el navegador:
falta medir la espera al pedir rangos a Python.

| Cuadrícula | Licencia | Combinadas | Fila superior fija | Cuadro mediano | Cuadro p95 | Peor cuadro | Carga | Memoria |
|---|---|---|---|---|---|---|---|---|
| Propia sobre canvas (prototipo) | propia | sí | sí | 21 ms | 22 ms | 23-24 ms | 0,1-0,3 s | 309 MB |
| Univer 1.6.3 | Apache-2.0 | sí | sí | 40-42 ms | 52-86 ms | 99-222 ms | 2,0-2,1 s | 700 MB |
| RevoGrid 4.35.0 | MIT; combinar es de pago | no | sí | 16 ms | 160-167 ms | 174-180 ms | 0,2 s | 445 MB |

El prototipo propio solo pinta y se desplaza: no selecciona, no edita ni copia. Univer trae
todo eso, y su JavaScript pesa 6,7 MB. Importar .xlsx es de su versión de pago.

Descartadas sin medir: Glide Data Grid 6.0.3 (combina solo en horizontal y no fija filas de
arriba, según sus tipos), AG Grid 37 (rangos y portapapeles son de pago) y Handsontable 19
(licencia propia, no libre).

## Motores de fórmulas

Recalculan 3 471 fórmulas de 4 libros guardados por Excel y se comparan con el valor guardado
(tolerancia relativa 1e-9).

| Motor | Licencia | Iguales | Recalculo del libro más cargado (2 323 fórmulas) | Conoce las 36 funciones |
|---|---|---|---|---|
| Formualizer 0.18.0 (2026-12-17) | MIT | 3 323 (95,7 %) | 10 ms | sí |
| IronCalc 0.9.1 (2026-10-21) | MIT o Apache-2.0 | 3 313 (95,4 %) | 43 ms | sí |

En los dos, 146 diferencias salen de 73 fórmulas `MINA(IF(...))` matriciales y de las 73 que
dependen de ellas: Excel ignora los FALSO de la matriz y los motores los cuentan como 0. En
Formualizer se corrige registrando una `MINA` propia desde Python. Sus otras 2 diferencias son
`TODAY`, que cambia con el día, y un `VLOOKUP`.

IronCalc no abrió un libro guardado por otro programa. Formualizer lo lleva casi una sola
persona (2 381 contribuciones; la segunda, 56). Quietos o con copyleft: `pycel` (2021),
`xlcalculator` (2023) y `formulas` (EUPL).
