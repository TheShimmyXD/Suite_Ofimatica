# Recálculo tras una edición

Medido el 2026-12-22 con `python -m bench.recalculate` sobre los 6 libros de muestra, en Python
3.13.5 y Formualizer 0.18.0. En cada libro se prueban unas 300 celdas con número y se mide la que
cambia más fórmulas: mediana de 5 ediciones, cada una con su recálculo y sus resultados puestos.

| Libro | Fórmulas | Cargar el motor | Fórmulas que cambian | Editar y recalcular |
|---|---|---|---|---|
| 1 | 6 | 0,008 s | 3 | 0,1 ms |
| 2 | 2 323 | 0,063 s | 13 | 0,7 ms |
| 3 | 1 139 | 0,080 s | 16 | 0,8 ms |
| 4 | 3 | 0,003 s | 0 | 0,0 ms |
| 5 | 4 | 0,374 s | 0 | 0,1 ms |
| 6 | 128 | 0,010 s | 0 | 0,3 ms |

"Cargar el motor" ocurre una vez por libro, con las hojas ya leídas. Cero fórmulas que cambian
quiere decir que ninguna de las celdas probadas alimenta una fórmula.

Aparte, solo el motor: una cadena de 100 000 fórmulas se recalcula entera en 60 ms.

## Con las reglas de Excel puestas

La misma medida el 2026-12-22, después de pasar las fórmulas por `excel_rules.py`: los argumentos
que Excel convierte van por una función de Python (28 us por fórmula para reescribirla).

| Libro | Fórmulas | Cargar el motor | Fórmulas que cambian | Editar y recalcular |
|---|---|---|---|---|
| 2 | 2 323 | 0,156 s | 13 | 2,2 ms |
| 3 | 1 139 | 0,119 s | 16 | 1,8 ms |
| 5 | 4 | 0,611 s | 0 | 0,1 ms |

Contra los valores que guardó Excel (`python -m bench.compare_with_excel`): de 3 471 fórmulas
difieren 1, la de `TODAY`; antes eran 148. En los 551 casos calculados por Excel difieren 5.

## Referencias circulares en Excel 2024

Medido en Excel 2024 (16.0.17932) el 2026-12-22, con el cálculo iterativo apagado. Excel no pone
un error: avisa y deja un número.

| Caso | Excel | Aquí |
|---|---|---|
| Fórmula nueva que cierra el ciclo | 0 | 0 |
| Las demás del ciclo y lo que depende de él | conservan su último valor | igual |
| Al romper el ciclo | se recalculan todas | igual |
| Ciclo en la rama de un `IF` que no se usa | valores normales | igual |
| `IFERROR` nuevo sobre un ciclo | 0 | su segundo argumento |
