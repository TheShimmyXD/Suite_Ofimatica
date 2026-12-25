<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/cabecera-dark.png">
    <img src="docs/cabecera-light.png" alt="Suite Ofimática: abre, edita y guarda archivos de Excel en tu equipo, sin Office ni nube">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/TheShimmyXD/Suite_Ofimatica/actions/workflows/ci.yml"><img src="https://github.com/TheShimmyXD/Suite_Ofimatica/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licencia-MIT-1F5266" alt="Licencia MIT"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/python-3.12%2B-1F5266" alt="Python 3.12 o superior"></a>
</p>

Una suite de ofimática de escritorio propia, hecha en Python y React, sin LibreOffice por debajo.
Empieza por las hojas de cálculo: abre un libro de Excel, lo muestra como Excel, lo edita y lo
guarda. Si el libro trae algo que la suite todavía no muestra, como un gráfico o una macro, no lo
borra: al volver a Excel sigue ahí.

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/capturas/formula-dark.png">
        <img src="docs/capturas/formula-light.png" alt="Una fórmula SUMAR.SI a medio escribir, con la ayuda de sus argumentos debajo">
      </picture>
      Fórmulas en español, con la ayuda de sus argumentos
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/capturas/buscar-dark.png">
        <img src="docs/capturas/buscar-light.png" alt="El cuadro de buscar y reemplazar con la lista de celdas encontradas">
      </picture>
      Buscar y reemplazar sin tapar la hoja
    </td>
  </tr>
  <tr>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/capturas/imprimir-dark.png">
        <img src="docs/capturas/imprimir-light.png" alt="La pantalla de imprimir con papel, márgenes, escala y vista previa">
      </picture>
      Vista previa, impresión y PDF
    </td>
    <td align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/capturas/comparar-dark.png">
        <img src="docs/capturas/comparar-light.png" alt="Dos versiones de un libro lado a lado y la lista de sus cambios">
      </picture>
      Comparar un libro con su respaldo, celda por celda
    </td>
  </tr>
</table>

*El libro de las capturas es inventado.*

## Qué hace y qué no, todavía

| | Hoy | Todavía no |
|---|---|---|
| **Ver** | Formatos de número y de celda, combinadas, paneles fijos, formato condicional (reglas de comparar, de fórmula, repetidos y barras), imágenes, formas y notas | Gráficos, escalas de color y conjuntos de iconos: se conservan en el archivo |
| **Editar** | Valores y fórmulas, en español o en inglés, formato, filas, columnas y hojas, copiar, pegar y rellenar, notas y enlaces, deshacer y rehacer | Crear tablas, reglas de formato condicional y validaciones |
| **Datos** | Ordenar, filtrar, buscar y reemplazar, listas de validación, hojas protegidas, abrir y guardar CSV | Tablas dinámicas: se conservan en el archivo |
| **Archivo** | Respaldo al guardar, recuperación tras un cierre inesperado, comparar versiones, imprimir y exportar a PDF | Archivos `.xls` y libros con contraseña |
| **Suite** | Hojas de cálculo, en Linux | Word, PowerPoint y Windows 11 |

## Cifras medidas

Con seis libros reales, el 2026-12-22. El detalle y cómo repetirlas, en
[`bench/resultados/`](bench/resultados/).

| Medida | Valor |
|---|---|
| Fórmulas con el mismo resultado que guardó Excel | 3 470 de 3 471 (la otra es la fecha de hoy) |
| Leer un libro de 127 727 celdas en 21 hojas | 0,55 s (con openpyxl, 1,40 s) |
| Recorrer ese libro en la ventana | 16 ms por cuadro (mediana) |
| Editar una celda y recalcular, con 2 323 fórmulas en el libro | 2,2 ms |

Para parecerse a Excel, los casos se repiten en Excel 2024 y se guarda lo que hizo. Esos casos están en `tests/fixtures/` y las pruebas los comparan uno por uno.

## Qué no toca

- **Tus libros no salen del equipo.** La ventana habla con un proceso local, en un puerto al azar y
  con una clave nueva cada vez. No hay cuenta, ni telemetría, ni nube.
- **No ejecuta macros.** Las conserva en el archivo, sin correrlas.
- **Lo que no editas queda como estaba.** Solo se reescriben las partes del archivo que cambiaron, y
  antes de guardar encima queda un respaldo al lado.

## Instalación

En Linux. Hace falta Python 3.12 o superior, [Node](https://nodejs.org) (npm),
[Rust](https://rustup.rs) (cargo) y WebKitGTK. En Debian, Ubuntu o Mint:

```bash
sudo apt install python3-venv build-essential pkg-config libwebkit2gtk-4.1-dev
```

Después, sin `sudo`:

```bash
git clone https://github.com/TheShimmyXD/Suite_Ofimatica.git
cd Suite_Ofimatica
./install.sh
```

`install.sh` crea `.venv/` en la carpeta, compila la ventana y deja **Suite Ofimática** en el menú de
aplicaciones y en "Abrir con", sin cambiar tu programa predeterminado. Si mueves la carpeta, vuelve a
correrlo.

En Windows 11 todavía no se ha probado la ventana.

### Desinstalar

Borra la carpeta, `~/.local/share/applications/suite-ofimatica.desktop` y
`~/.local/share/icons/hicolor/256x256/apps/suite-ofimatica.png`.

## Uso

```bash
# Abre la ventana, vacía o con un libro
.venv/bin/python main.py ventana libro.xlsx
# Muestra los valores de un rango de la segunda hoja, en la terminal
.venv/bin/python main.py ver libro.xlsx --hoja 2 --rango A1:F20
# Cuenta las fórmulas que se pueden calcular y las que no
.venv/bin/python main.py formulas libro.xlsx
```

Los atajos son los de Excel en español: `Ctrl+B` busca, `Ctrl+L` reemplaza, `Ctrl+J` rellena a la
derecha y `Alt+Enter` parte la línea dentro de la celda.

## Cómo está hecha

| Carpeta | Qué tiene |
|---|---|
| `domain/` | Lógica pura: celdas, fórmulas, formatos, impresión y comparación |
| `services/` | Lectura y escritura de los archivos de Office, motor de fórmulas y PDF |
| `app/` | Casos de uso |
| `entrypoints/` | La API local de la ventana |
| `web/` | La interfaz (React y TypeScript), con cuadrícula propia sobre canvas |
| `desktop/` | La ventana de Tauri: abre la interfaz y lanza la API |
| `tests/` | Pruebas, libros de muestra propios y lo medido en Excel |
| `vendor/` | Copia de `jacck_common`, una librería propia: la API local y el arranque de la ventana |

Las fórmulas las calcula [Formualizer](https://pypi.org/project/formualizer/) con las reglas de Excel
puestas encima, y los PDF salen con [ReportLab](https://pypi.org/project/reportlab/).

## Desarrollo

```bash
python3 -m venv .venv
.venv/bin/pip install "./vendor/jacck_common[webapi]"
.venv/bin/pip install -e ".[dev]"
.venv/bin/ruff check . && .venv/bin/pytest
# Interfaz: tipos, estilo y pruebas
cd web && npm ci && npm run typecheck && npm run lint && npm test
# La ventana
npm run tauri build -- --no-bundle
```

En el código los nombres van en inglés y los comentarios en español: libro es `workbook`, hoja es
`sheet`, celda es `cell`, y cada archivo dentro del `.xlsx` es una `part`. Los cambios de cada versión,
en [`CHANGELOG.md`](CHANGELOG.md).

## Licencia

[MIT](LICENSE). Las letras Carlito van con su licencia OFL, junto a sus archivos.

Excel, Word, PowerPoint y Windows son marcas de Microsoft. Este proyecto es independiente y no tiene
relación con Microsoft.
