# Changelog

Todos los cambios relevantes de Suite Ofimática se registran aquí.
Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versiones
[SemVer](https://semver.org/lang/es/): MAYOR.MENOR.PARCHE.

## [Sin publicar]

### Agregado
- Estructura inicial del proyecto.
- Libros de prueba propios, uno por característica, con su generador.
- Abrir un libro `.xlsx` o `.xlsm` y guardarlo sin cambios en un archivo nuevo: `main.py copiar`.
- Lectura de celdas, textos, fórmulas, estilos, combinadas, anchos y altos: `main.py ver`.
- Edición de celdas (valor, fórmula o borrar) que cambia solo su hoja y lo que depende de ella.
- Mensajes claros para lo que no es un libro: `.xls` antiguo, con contraseña, página web, zip dañado.
- Recálculo de lo que depende de cada celda editada, con las referencias circulares como en Excel.
- Las fórmulas que la suite no calcula conservan su texto y su valor al guardar, y se rechaza la que
  impediría a Excel abrir el libro, con un mensaje que dice qué corregir.
- Fórmulas y valores escritos como en el Excel en español: `=SUMA(A1;2,5)`, `=SUM(A1;2,5)`, fechas,
  horas, pesos y porcentajes, que toman su formato.
- Deshacer, rehacer, borrar un rango y guardar, por la API local; la ventana aún no los muestra.
- Ventana que abre un libro y muestra sus hojas, en tema claro u oscuro: `main.py ventana`.
- Imágenes, grupos, formas y cuadros de texto en su sitio, como en Excel (solo se ven).
