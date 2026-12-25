# Libros de prueba

Creados el 2026-12-22 con `tests/fixtures/build_xlsx.py`, con XML escrito a mano según
ECMA-376 y, para el botón ActiveX, MS-OFORMS. Todo el texto es inventado: ninguno sale de un
libro real. No se editan a mano; se cambia el generador y se corre
`.venv/bin/python -m tests.fixtures.build_xlsx`.

| Libro | Qué tiene |
|---|---|
| `cells.xlsx` | Textos compartidos, fecha, combinadas, anchos, paneles fijos y fórmula compartida |
| `shapes.xlsx` | Cuadro de texto |
| `images.xlsx` | Imagen PNG |
| `charts.xlsx` | Gráfico de barras |
| `conditional_formats.xlsx` | Una regla normal y una barra de datos `x14` |
| `validations.xlsx` | Una lista normal y una lista `x14` que apunta a otra hoja |
| `comments.xlsx` | Una nota |
| `activex.xlsx` | Un botón ActiveX sin macro |
| `formulas.xlsx` | Fórmulas con otra hoja, nombres, una tabla, una matriz, otro libro y una función sin soporte |
| `formats.xlsx` | Celdas con y sin formato, una con todo puesto y sin bloqueo, una combinada y un alto fijo |
| `drawings.xlsx` | Imágenes, un grupo, formas y cuadros de texto, con tema propio y una columna oculta |
| `charted.xlsx` | Seis gráficos hechos por la suite: columnas, barras, líneas, áreas, circular y anillo. Excel 2024 lo abre sin reparar (2026-12-25) |
| `structure.xlsx` | Todo lo que se corre al insertar o borrar: 35 formas de referencia, nombres, reglas, validaciones, notas, saltos, dibujos, gráfico y tres tablas |
| `table.xlsx` | Una sola tabla con totales y columna calculada, y las fórmulas que la usan |
| `reading.xlsx` | Rangos con filas y columnas ocultas, un filtro, nombres, zoom guardado y textos con varios formatos |
| `helping.xlsx` | Una tabla, nombres (uno oculto y uno de hoja), una hoja con espacio en el nombre, zonas que sumar y un filtro |
| `sheets.xlsx` | Cinco hojas, una con color, y fórmulas y nombres que suman de una hoja a otra (`Hoja1:Hoja3!B2`) |
| `rules.xlsx` | Formato condicional: comparaciones, fórmulas, repetidos, aspecto y barras; su banco es `excel_rules.json` (2026-12-23) |
| `sizes.xlsx` | Anchos y altos propios, filas y columnas ocultas, con estilo y agrupadas; su banco es `excel_sizes.json` (2026-12-24) |
| `sorting.xlsx` | Una lista con textos, fechas, fórmulas, formatos, nota, enlace, regla y fila oculta; un valor de cada tipo; y combinadas. Su banco es `excel_sorting.json` (2026-12-24) |
| `protected.xlsx` | Las mismas celdas, libres y bloqueadas, en 20 hojas: con clave nueva y antigua, un permiso por hoja, sin poder elegir y con rangos editables. Las claves son de prueba y están en `protected_book.py`; su banco es `excel_protection.json` (2026-12-24) |
| `notes.xlsx` | Cuatro notas (con formatos, larga, en una combinada y siempre a la vista), enlaces de ocho clases y una hoja sin notas |
| `validated.xlsx` | Validación de datos: 130 reglas de todos los tipos contra 30 valores, avisos, mensajes y listas desplegables; su banco es `excel_validation.json` (2026-12-24) |
| `printing.xlsx` | Impresión: 47 hojas, una por regla (papel, márgenes, escala, ajuste, títulos, áreas, saltos, centrado, encabezados), con la dirección escrita en sus celdas; su banco es `excel_pages.json` (2026-12-25) |

Comprobado el 2026-12-22: Excel 2024 (16.0.17932) abre los 9 sin reparar nada y ve la forma, la
imagen, el gráfico, las 2 reglas, la nota y el control.
`drawings.xlsx` también lo abre y lo pinta (2026-12-22): de ahí salen los colores de las pruebas.
`structure.xlsx`, `table.xlsx` y `activex.xlsx` tienen además su banco, `excel_structure.json`
(2026-12-22): qué deja Excel en cada uno tras insertar o borrar filas, columnas y hojas.
`sheets.xlsx` y otras nueve tienen el banco `excel_sheets.json` (2026-12-23): qué deja Excel al
cambiar nombre, orden, color y visibilidad de las hojas, y al duplicarlas; y qué nombres admite.
