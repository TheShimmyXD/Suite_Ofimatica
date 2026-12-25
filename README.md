# Suite Ofimática

Suite de ofimática de escritorio propia. Empieza por las hojas de cálculo de Excel: abrir,
editar y guardar un libro sin dañar lo que no se editó. Después, Word y PowerPoint.

Estado: la ventana abre un libro, lo muestra como Excel (formatos, también los condicionales, combinadas,
paneles fijos, imágenes y formas), recalcula sus fórmulas y permite editarlo, deshacer y guardar. Los botones de formato
cambian letra, colores, bordes, alineación, número y combinadas. Con clic derecho se insertan y eliminan
filas, columnas y hojas, y se ocultan o se les da medida, también arrastrando su borde; en las pestañas se cambia el nombre, el orden y el color de una hoja, y se
duplica, se oculta o se muestra. Tiene barra de estado, cuadro de nombres y zoom. Al escribir
una fórmula ofrece funciones y nombres, muestra los argumentos y señala celdas con el teclado. Guarda con
otro nombre, recuerda los libros recientes, recupera lo que no se guardó si se cierra de golpe y vuelve al
respaldo. Los resultados recalculados quedan en el archivo. Las notas se ven al pasar el ratón y se
crean, editan y eliminan con clic derecho; Ctrl+clic abre un enlace tras mostrar a dónde va. También
empieza un libro nuevo, con estilos sobrios. Copia, corta y pega con las fórmulas como en Excel, también
desde y hacia otros programas, copia formatos y rellena al arrastrar la esquina de lo elegido. Las celdas con
validación ofrecen su lista y avisan si lo escrito no cumple. Una hoja protegida solo deja editar sus
celdas libres, dice por qué en las demás, y se desprotege desde su pestaña, con su clave si la tiene.
Ordena y filtra listas con las flechas de cada columna, y busca y reemplaza sin tapar la hoja.
Imprime y exporta a PDF con vista previa, con los mismos cortes de página que Excel.
Todavía no muestra gráficos.

## Requisitos

- Python 3.12 o superior
- `jacck_common` en la carpeta hermana `../jacck_common`
- Para compilar la ventana: Node (npm) y Rust (cargo)

## Instalación

```bash
python3 -m venv .venv
.venv/bin/pip install -e "../jacck_common[webapi]"
.venv/bin/pip install -e ".[dev]"
# La ventana; la primera vez tarda más
cd web && npm ci && npm run tauri build -- --no-bundle
```

## Ejecución

```bash
.venv/bin/python main.py --version
# Abre la ventana, vacía o con un libro
.venv/bin/python main.py ventana libro.xlsx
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
| `web/` | Interfaz de la ventana (React y TypeScript) |
| `desktop/` | Ventana de Tauri: abre la interfaz y lanza la API |
| `tests/fixtures/xlsx/` | Libros de prueba propios, sin datos de nadie |
| `bench/resultados/` | Medidas de tiempo |
| `libros/`, `salida/` | Copias de libros reales y lo que se escribe con ellas; Git las ignora |

## Desarrollo

```bash
.venv/bin/ruff format .
.venv/bin/ruff check .
.venv/bin/pytest
# Interfaz: tipos, estilo y pruebas
cd web && npm run typecheck && npm run lint && npm test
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
