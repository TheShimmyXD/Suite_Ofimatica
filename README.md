# Suite Ofimática

Suite de ofimática de escritorio propia. Empieza por las hojas de cálculo de Excel: abrir,
editar y guardar un libro sin dañar lo que no se editó. Después, Word y PowerPoint.

Estado: abre un libro, lee y edita sus celdas y lo guarda en un archivo nuevo. Todavía no calcula fórmulas ni tiene
ventana.

## Requisitos

- Python 3.12 o superior
- `jacck_common` en la carpeta hermana `../jacck_common`

## Instalación

```bash
python3 -m venv .venv
.venv/bin/pip install -e "../jacck_common[webapi]"
.venv/bin/pip install -e ".[dev]"
```

## Ejecución

```bash
.venv/bin/python main.py --version
# Abre un libro y lo guarda sin cambios en un archivo nuevo
.venv/bin/python main.py copiar libro.xlsx copia.xlsx
# Muestra los valores de un rango de la segunda hoja
.venv/bin/python main.py ver libro.xlsx --hoja 2 --rango A1:F20
```

## Carpetas

| Carpeta | Qué tiene |
|---|---|
| `domain/` | Lógica pura: celdas, fórmulas y deshacer |
| `services/` | Lectura y escritura de los archivos de Office, y respaldos |
| `app/` | Casos de uso |
| `entrypoints/` | Puertas de entrada, como la API local de la ventana |
| `tests/fixtures/xlsx/` | Libros de prueba propios, sin datos de nadie |
| `bench/resultados/` | Medidas de tiempo |
| `libros/`, `salida/` | Copias de libros reales y lo que se escribe con ellas; Git las ignora |

## Desarrollo

```bash
.venv/bin/ruff format .
.venv/bin/ruff check .
.venv/bin/pytest
```

## Glosario de dominio

Términos de negocio y su nombre en el código (el código va en inglés).

| Español (negocio) | Inglés (código) |
|---|---|
| libro | workbook |
| hoja | sheet |
| celda | cell |
| fórmula | formula |
| celdas combinadas | merged cells |
| formato condicional | conditional format |
| validación de datos | data validation |
| parte (archivo dentro del .xlsx) | part |
