# Carga de libros

Medido el 2026-12-22 con `python -m bench.load_workbooks` sobre los 6 libros de muestra, en
Python 3.13.5. Mediana de 5 corridas (3 en openpyxl 3.1.5), con el archivo ya en la memoria del
sistema.

| Libro | Celdas | Primera hoja | Todas las hojas | openpyxl |
|---|---|---|---|---|
| 1 | 152 | 0,002 s | 0,002 s | 0,007 s |
| 2 | 8 973 | 0,038 s | 0,061 s | 0,335 s |
| 3 | 8 228 | 0,030 s | 0,053 s | 0,326 s |
| 4 | 87 | 0,001 s | 0,001 s | 0,005 s |
| 5 | 127 727 | 0,026 s | 0,553 s | 1,400 s |
| 6 | 2 161 | 0,010 s | 0,010 s | 0,186 s |

"Primera hoja" es abrir el libro y leer solo su primera pestaña: las demás se leen cuando se
piden. La comparación con openpyxl es orientativa: él también lee dibujos, notas y validaciones,
que aquí todavía no se leen.
