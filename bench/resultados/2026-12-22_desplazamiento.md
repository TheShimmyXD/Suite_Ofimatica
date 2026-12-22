# Recorrer el libro más grande en la ventana

Medido el 2026-12-22 con `python -m bench.scroll_window <libro>` en la ventana compilada de Tauri
(WebKitGTK 2.52.6, Wayland, NVIDIA GTX 1660 SUPER con controlador 580.196.07, pantalla de 60 Hz,
cuadrícula de 1280 x 691). El libro tiene 21 hojas y 127 727 celdas; la hoja mayor, 44 220.

El banco abre cada hoja sin celdas traídas y la recorre de arriba abajo y hacia la derecha a 6000
píxeles por segundo. Después da 20 saltos lejanos en la hoja con más filas. La máquina tenía otra
tarea encima (carga de 6 en 12 hilos): con ella libre no debería salir peor.

| Recorrido | Cuadros | Mediana ms | p99 | Máximo | De más de 50 ms | Con celdas sin llegar |
|---|---|---|---|---|---|---|
| Hacia abajo | 2 236 | 16 | 27 | 56 | 1 | 11 (0,5 %) |
| Hacia la derecha | 470 | 16 | 44 | 112 | 1 | 70 (15 %) |

Tras un salto, las celdas se ven en 28 ms de mediana y 80 como máximo. Los dos cuadros largos son
de la hoja 15, la primera vez que se ven sus textos largos. Hacia la derecha a esa velocidad pasan
unas 90 columnas por segundo: las celdas nuevas aparecen unos cuadros después que la cuadrícula.

## Qué lo hacía lento

La primera medida, de todo el libro (cuadrícula de 1536 x 782, por X11): mediana de 70 ms hacia
abajo y 490 de 635 cuadros de más de 50 ms. Había dos causas.

| Hoja 17, hacia abajo, Wayland | Mediana ms | De más de 50 ms |
|---|---|---|
| Corriendo lo pintado, con el renderizador DMABUF de WebKit | 39 | 71 de 333 |
| Pintando todo en cada cuadro, sin DMABUF | 26 | 4 de 536 |
| Corriendo lo pintado, sin DMABUF | 16 | 0 de 911 |

## Lo corrido es igual a lo pintado entero

Con `--comparar`, 189 comparaciones de píxeles en las 21 hojas: 183 idénticas. En las otras 6
difiere el borde de una sola letra (6 x 7 píxeles), que WebKit redondea a otra fracción de píxel.
Control: con la franja nueva 6 píxeles más corta salen 24 767 píxeles distintos en 2 hojas.

## Con la selección y el editor encima (F3.4)

Hojas 15 y 17, cuadrícula de 1280 x 663: mediana de 16 ms hacia abajo (922 cuadros, p99 19) y 16
hacia la derecha (38 cuadros). Tras un salto, 28 ms de mediana y 77 como máximo. Con `--comparar`,
18 comparaciones y ningún píxel distinto.
