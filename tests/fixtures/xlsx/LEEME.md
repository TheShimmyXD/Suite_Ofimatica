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

Comprobado el 2026-12-22: Excel 2024 (16.0.17932) abre los 9 sin reparar nada y ve la forma, la
imagen, el gráfico, las 2 reglas, la nota y el control.
`drawings.xlsx` también lo abre y lo pinta (2026-12-22): de ahí salen los colores de las pruebas.
