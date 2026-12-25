# Changelog

Todos los cambios relevantes de Suite Ofimática se registran aquí.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones
[SemVer](https://semver.org/lang/es/): MAYOR.MENOR.PARCHE.

## [Sin publicar]

### Agregado
- Estructura inicial del proyecto.
- Libros de prueba propios, uno por característica, con su generador.
- Gráficos nativos de Excel (columnas, barras, líneas, áreas, circular y anillo): se leen y se
  escriben, con el estilo de la suite. Aún no se ven ni se crean desde la ventana.
- Abrir un libro `.xlsx` o `.xlsm` y guardarlo sin cambios en un archivo nuevo: `main.py copiar`.
- Lectura de celdas, textos, fórmulas, estilos, combinadas, anchos y altos: `main.py ver`.
- Edición de celdas (valor, fórmula o borrar) que cambia solo su hoja y lo que depende de ella.
- Mensajes claros para lo que no es un libro: `.xls` antiguo, con contraseña, página web, zip dañado.
- Recálculo de lo que depende de cada celda editada, con las referencias circulares como en Excel.
- Las fórmulas que la suite no calcula conservan su texto y su valor al guardar, y se rechaza la que
  impediría a Excel abrir el libro, con un mensaje que dice qué corregir.
- Fórmulas y valores escritos como en el Excel en español: `=SUMA(A1;2,5)`, `=SUM(A1;2,5)`, fechas,
  horas, pesos y porcentajes, que toman su formato.
- Edición en la ventana, en la celda y en la barra, con deshacer, rehacer, borrar un rango, guardar y
  aviso al salir sin guardar.
- Formatos de número, letras, rellenos, bordes, combinadas y paneles fijos en la ventana.
- Salto de línea dentro de la celda con Alt+Enter, y la fila crece con su texto.
- Ancho de columna y alto de fila con el ratón, autoajuste con doble clic en el borde, y con clic
  derecho escribir la medida, ocultar y mostrar. Los botones de formato sirven en filas y columnas
  enteras.
- `SUBTOTALES` y `AGREGAR` cambian al ocultar, mostrar o filtrar filas, como en Excel.
- Hojas protegidas como en Excel: las celdas bloqueadas no se editan y un aviso dice por qué, Tab va de
  una celda libre a la siguiente, y la protección se quita con clic derecho en la pestaña, con su clave
  si la tiene. Al guardar queda intacta.
- Los resultados recalculados y la fecha del libro quedan escritos al guardar, sin tocar las fórmulas.
- Ventana que abre un libro y muestra sus hojas, en tema claro u oscuro: `main.py ventana`.
- Imágenes, grupos, formas y cuadros de texto en su sitio, como en Excel (solo se ven).
- Botones de formato en la ventana: letra, tamaño, colores, bordes, alineación, combinar, formato de
  número y decimales, con los colores del tema de cada libro.
- Barra de estado con promedio, recuento y suma de lo elegido, con las reglas de Excel.
- Insertar y eliminar filas, columnas y hojas con clic derecho, con fórmulas, tablas, notas, reglas e
  imágenes al día como en Excel. Se deshace, y lo que no se puede correr se rechaza diciendo por qué.
- Cuadro de nombres: lleva a una celda, un rango, otra hoja o un nombre del libro.
- Zoom de 10 a 400 %, con botones, deslizador o Ctrl+rueda; cada hoja se abre con el guardado.
- Textos con varios formatos en una misma celda.
- Guardar como (Ctrl+Mayús+S o F12), y libros recientes en la flecha de Abrir y en la pantalla de inicio.
- Copia de recuperación: si la suite se cierra de golpe, al reabrir ofrece lo que no se guardó.
- Volver al respaldo, como un cambio que se puede deshacer y que no toca el disco hasta guardar.
- Ayuda al escribir una fórmula: lista de funciones, nombres, tablas y columnas, y los argumentos a la vista.
- Alt+= propone la suma de lo que hay al lado o escribe las de un rango, y F4 cambia los `$`.
- Señalar celdas con las flechas y en otra hoja mientras se escribe una fórmula, y Ctrl+AvPág y Ctrl+RePág
  para cambiar de hoja.
- Pestañas como en Excel: doble clic para el nombre, arrastrar para el orden, y con clic derecho
  duplicar, ocultar, mostrar y color. Las fórmulas y los nombres del libro quedan al día, y se deshace.
- Imprimir con Ctrl+P, como en Excel: vista previa de cada página, impresora, copias, la hoja o todo el
  libro, orientación, papel, márgenes y escala, que se guardan con el libro, y exportar a PDF. Las
  páginas se cortan donde las corta Excel. Imprimir, por ahora solo en Linux; exportar, también sin
  impresora.
- Comparar el libro con su respaldo o con otro archivo, desde la flecha de Guardar: las dos versiones
  lado a lado y la lista de lo que cambió, celda por celda.
- Formato condicional a la vista y al día tras cada cambio: comparaciones, fórmulas, valores repetidos y
  barras de datos. Lo que no se muestra se conserva, y un aviso lo dice.
- Notas: la marca en la esquina, el texto al pasar el ratón, y crear, editar y eliminar con clic
  derecho o con Shift+F2, con deshacer.
- Enlaces: al pasar el ratón se ve a dónde van, y Ctrl+clic lleva a la celda o abre la página después
  de preguntar.
- Libro nuevo con Nuevo o Ctrl+U: una hoja en blanco sin cuadrícula, en Calibri 11, con estilos sobrios
  (título, encabezado de tabla, última fila, total y nota) en los Estilos de celda de Excel. No crea
  ningún archivo hasta guardarlo, y la primera vez pregunta dónde.
- Copiar, cortar y pegar con Ctrl+C, Ctrl+X y Ctrl+V o con clic derecho: las fórmulas quedan como en
  Excel, y se pueden pegar solo valores, fórmulas o formato, o traspuesto. Ctrl+D y Ctrl+J rellenan.
- Botones de pegar, cortar, copiar y copiar formato en la cinta. Copiar formato sirve una vez con un
  clic y varias con doble clic.
- Arrastrar la esquina de lo elegido rellena celdas y series, y un botón deja cambiar cómo se rellenó.
  Como en Excel: con doble clic rellena hasta donde llega lo de al lado, con Ctrl copia en vez de
  seguir la serie, y hacia adentro borra.
- Enter pega lo copiado, y escribir en otra celda lo suelta.
- Ordenar y filtrar como en Excel: las flechas de cada columna, con su lista de valores y sus
  condiciones, el cuadro para ordenar por varias columnas y el grupo Datos de la cinta.
- Buscar y reemplazar (Ctrl+B y Ctrl+L) en un cuadro que se arrastra y deja seguir trabajando en la
  hoja. Con varias celdas elegidas, solo mira en ellas. "Buscar todos" las lista con su valor y su
  fórmula, y un clic lleva a cada una. La negrita queda en Ctrl+N.
- Validación de datos: la flecha con su lista (también Alt+abajo y al teclear), el mensaje de la celda,
  y el aviso que rechaza o pregunta cuando lo escrito no cumple, con los botones de Excel.
- Pegar texto de otros programas, que se lee como si se escribiera, y copiar hacia ellos.
- Archivos CSV: se abren como un libro de una hoja, con el separador, los decimales y la codificación
  que se elijan, sin perder los ceros a la izquierda. Al guardar, las filas que no se editaron quedan
  idénticas. Un libro se guarda como CSV desde la flecha de Guardar.

- Instalador para Linux (`install.sh`) y acceso en el menú de aplicaciones: `main.py acceso`.
- Logo de la suite, licencia MIT y pruebas en cada push.

### Cambiado
- El repositorio trae todo lo que necesita: la librería propia de la ventana va en `vendor/`.
- Al escribir una fórmula, las flechas señalan o dejan lo escrito, como en Excel; para mover el cursor
  dentro, F2 o un clic.

### Corregido
- Rehacer un cambio sobre la primera celda de una fórmula compartida dejaba un libro que Excel no
  abría.
- Guardar sobre otro libro fallaba si el archivo abierto ya no existía.
- El icono del tema claro muestra todos sus rayos.
- Los tonos claros y oscuros de un color del tema salen idénticos a los de Excel.
- Guardar una hoja en la que solo cambió el alto de una fila ya no falla.
- Excel ya no pierde los espacios de los extremos en el resultado de una fórmula.
- `BUSCARV` y `BUSCARH` sin el último argumento encuentran el mismo valor que Excel cuando la tabla
  mezcla números y textos.
- Un rango donde va un solo valor, como `=LARGO(A1:A9)`, toma la celda de su fila en vez de derramarse.
- Una fórmula que el archivo trae sin resultado se calcula al abrir, en vez de verse vacía.
