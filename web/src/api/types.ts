// Lo que devuelve la API. Las claves van igual que en Python (app/desk.py).
import type { FilterView } from "./lists";
import type { SheetProtection } from "./protection";
import type { CellRule } from "./validation";

export interface ApiSession {
  port: number | null;
  token: string;
  error: string | null;
}

export interface SheetTab {
  /** Posición en el libro, contando las ocultas. */
  index: number;
  name: string;
  has_cells: boolean;
  /** En #rrggbb; null sin color. */
  color: string | null;
  /** Cómo se le quita la protección: open, sin clave; key, con ella. null si no tiene. */
  lock?: "open" | "key" | null;
}

export interface EditState {
  unsaved: boolean;
  can_undo: boolean;
  can_redo: boolean;
}

export interface BookView {
  name: string;
  path: string;
  /** Aún no tiene archivo: path es solo el nombre que se propone. */
  is_new: boolean;
  /** Las hojas a la vista. */
  tabs: SheetTab[];
  /** Las que se pueden volver a mostrar. */
  hidden: SheetTab[];
  state: EditState;
  /** Con qué está escrito, si es un CSV. */
  text?: TextFormat | null;
}

/** encoding es como la llama Python. */
export interface TextFormat {
  delimiter: string;
  decimal: string;
  encoding: string;
}

export interface CurrentBook {
  book: BookView | null;
  /** El libro con que se lanzó la ventana y que todavía no se ha abierto. */
  requested: string | null;
}

/** Una celda, contando desde 1. */
export interface Spot {
  row: number;
  column: number;
}

/** Rectángulo de celdas, con los cuatro bordes incluidos y contando desde 1. */
export interface Area {
  top: number;
  left: number;
  bottom: number;
  right: number;
}

/** Lo que dejó un cambio: las hojas donde cambió algo y el área tocada; null si no cambió nada. */
/** Qué se pega de lo copiado. */
export type PasteKind = "all" | "values" | "formulas" | "formats";

/** Cómo se rellena al arrastrar. opposite: con Ctrl. */
export type FillKind = "normal" | "copy" | "series" | "formats" | "no_formats" | "opposite";

export interface Edited {
  sheets: number[];
  sheet: number | null;
  area: Area | null;
  /** Cuántos estilos tiene ya el libro. */
  styles: number;
  /** Si alguna fila cambió de alto. */
  resized: boolean;
  state: EditState;
  /** Solo si entraron o salieron filas, columnas u hojas: lo recordado del libro ya no sirve. */
  book: BookView | null;
  /** Si cambiaron las notas o los enlaces de sheet. */
  annotated?: boolean;
}

/** Una nota y su caja. Sin start, el archivo no dice dónde va: queda junto a su celda. */
export interface NoteView extends Spot {
  author: string;
  runs: CellRun[];
  fill: string;
  always_shown: boolean;
  /** Ancho y alto, en píxeles. */
  size: [number, number];
  start: Corner | null;
  end: Corner | null;
}

/** place lleva a un sitio del libro; other es un archivo o algo que la suite no abre. */
export interface LinkView {
  area: Area;
  address: string;
  kind: "web" | "place" | "other";
  tip: string;
}

export interface SheetAnnotations {
  notes: NoteView[];
  links: LinkView[];
  /** Quién firma las notas nuevas. */
  author: string;
  /** Por qué no se pueden cambiar las notas; null si se puede. */
  locked: string | null;
}

/** Filas o columnas enteras y seguidas. */
export interface Lines {
  first: number;
  count: number;
  by_columns: boolean;
}

/** Una medida nueva para las filas (of_rows) o columnas de first a last. Lleva solo una. */
export interface LineResize {
  first: number;
  last: number;
  of_rows: boolean;
  pixels?: number;
  /** Escrita: el ancho en caracteres o el alto en puntos. */
  typed?: number;
  /** Autoajustar. */
  fits?: boolean;
  hidden?: boolean;
  /** Con pixels, cuántas de las que siguen se ocultan. */
  hides_next?: number;
}

/** Lo que muestran la barra de fórmulas y los botones. */
export interface CellEntry {
  text: string;
  /** Posición en la lista de estilos. */
  style: number;
  /** Por qué la suite no calcula la fórmula. */
  note: string | null;
  /** Su validación, si hay algo que mostrar al elegirla. */
  rule?: CellRule | null;
  /** La hoja está protegida y no deja ver su contenido: text viene vacío. */
  is_hidden?: boolean;
}

/** Filas o columnas seguidas con la misma medida en píxeles; 0 es que están ocultas. */
export interface Band {
  first: number;
  last: number;
  size: number;
}

export interface SheetLayout {
  rows: number;
  columns: number;
  row_size: number;
  column_size: number;
  row_bands: Band[];
  column_bands: Band[];
  merged: Area[];
  row_styles: StyleBand[];
  column_styles: StyleBand[];
  /** Última fila y columna fijas; 0 si no hay. */
  frozen_rows: number;
  frozen_columns: number;
  /** El guardado, en porcentaje. Las medidas de aquí son las del 100. */
  zoom: number;
  shows_grid: boolean;
  /** De atrás hacia adelante. */
  drawings: Drawing[];
  /** Qué formato condicional tiene que no se ve; null si se ve todo. */
  rules_note: string | null;
  /** null si no está protegida. */
  protection?: SheetProtection | null;
  /** El filtro de la hoja y los de sus tablas. */
  filters?: FilterView[];
}

/** Un punto de la hoja: su celda y cuánto se aleja de su esquina, en píxeles. */
export interface Corner extends Spot {
  down: number;
  right: number;
}

/** Un objeto encima de las celdas. Sin end mide size, ancho y alto (domain/sheets/drawings.py). */
export interface Drawing {
  start: Corner;
  end: Corner | null;
  size: [number, number] | null;
  shapes: Shape[];
}

export interface Gradient {
  degrees: number;
  /** Posición de 0 a 1 y color. */
  stops: [number, string][];
}

export interface Shape {
  kind: "rect" | "roundRect" | "ellipse" | "line";
  /** Su sitio dentro del ancla, de 0 a 1. */
  frame: { left: number; top: number; width: number; height: number };
  radius: number;
  degrees: number;
  flip_across: boolean;
  flip_down: boolean;
  fill: string | null;
  gradient: Gradient | null;
  outline: { width: number; color: string } | null;
  /** crop es lo que se quita a cada lado, de 0 a 1: izquierda, arriba, derecha y abajo. */
  picture: { part: string; crop: Sides } | null;
  text: TextBox | null;
}

export type Sides = [number, number, number, number];

export interface TextBox {
  paragraphs: Paragraph[];
  anchor: string;
  margins: Sides;
  wrap: boolean;
  /** Si lo que no cabe se corta a lo ancho y a lo alto. */
  clips: [boolean, boolean];
}

export interface Paragraph {
  runs: Run[];
  align: string;
  /** El alto de letra de un párrafo sin texto. */
  size: number;
}

/** Un tramo con un solo formato. El texto "\n" es un salto de línea. */
export interface Run {
  text: string;
  family: string;
  size: number;
  bold: boolean;
  italic: boolean;
  underline: boolean;
  strike: boolean;
  color: string;
}

/** Filas o columnas seguidas con el mismo estilo, para donde no hay celda. */
export interface StyleBand {
  first: number;
  last: number;
  style: number;
}

export interface LineView {
  style: string;
  color: string;
}

/** Cómo se pinta una celda: colores en #rrggbb y medidas en píxeles (app/cell_look.py). */
export interface StyleView {
  family: string;
  size: number;
  line: number;
  bold: boolean;
  italic: boolean;
  strike: boolean;
  underline: string | null;
  color: string | null;
  fill: string | null;
  gradient: Gradient | null;
  left: LineView | null;
  right: LineView | null;
  top: LineView | null;
  bottom: LineView | null;
  horizontal: string | null;
  vertical: string | null;
  wrap: boolean;
  shrink: boolean;
  indent: number;
  /** El tamaño de la letra, en puntos. */
  points: number;
  /** Su nombre en la lista, o el formato escrito. */
  number_format: string;
}

export interface BorderChange {
  edges: ("left" | "right" | "top" | "bottom" | "inside_h" | "inside_v")[];
  /** null los quita. */
  line: "thin" | "medium" | "double" | null;
}

/** Lo que se cambia de un rango: lo que no va, queda como estaba. Los colores, en RRGGBB. */
export interface FormatChange {
  font?: string;
  size?: number;
  bold?: boolean;
  italic?: boolean;
  underline?: boolean;
  strike?: boolean;
  /** También "auto". */
  color?: string;
  /** También "none". */
  fill?: string;
  horizontal?: "general" | "left" | "center" | "right";
  vertical?: "top" | "center" | "bottom";
  /** Cuántos pasos se suman o se quitan. */
  indent?: number;
  wrap?: boolean;
  number_format?: string;
  borders?: BorderChange;
}

/** center es un botón que se pulsa y se suelta. */
export type MergeKind = "center" | "across" | "merge" | "split";

export interface NumberChoice {
  key: string;
  name: string;
  code: string;
}

/** Lo que ofrecen los botones. colors: por color del tema del libro, sus tonos. */
export interface FormatChoices {
  numbers: NumberChoice[];
  colors: string[][];
}

export interface CellView {
  row: number;
  column: number;
  text: string;
  kind: "number" | "text" | "logical" | "error" | "empty";
  style: number;
  /** El que pide el formato de número; manda sobre el de la letra. */
  color: string | null;
  /** Dónde va el relleno del formato y con qué carácter: parte el texto en izquierda y derecha. */
  fill: [number, string] | null;
  /** Los tramos de un texto con varios formatos; vacío si todo va con la letra de la celda. */
  runs: CellRun[];
  /** Cómo se ve con el formato condicional, en vez de style; null si ninguna regla lo cambia. */
  look: StyleView | null;
  bar: BarView | null;
}

/** La barra de datos de una celda (app/cell_look.py). */
export interface BarView {
  /** Dónde está el 0, de 0 a 1 del ancho. */
  origin: number;
  /** Cuánto ocupa de su lado, de 0 a 1. */
  share: number;
  /** Va del 0 hacia atrás. */
  backwards: boolean;
  color: string;
  gradient: boolean;
  border: string | null;
  /** El color de la línea del 0; null si no lleva. */
  axis: string | null;
  /** Todo se cuenta desde la derecha. */
  right_to_left: boolean;
}

/** Un tramo del texto de una celda, con las medidas en píxeles. */
export interface CellRun {
  text: string;
  family: string;
  size: number;
  line: number;
  bold: boolean;
  italic: boolean;
  strike: boolean;
  underline: string | null;
  color: string | null;
  script: string | null;
}

/** Lo que dice la barra de estado de un rango; null es lo que no dice. */
export interface SummaryView {
  count: number | null;
  average: string | null;
  total: string | null;
}

/** A dónde lleva el cuadro de nombres. whole es que son filas o columnas enteras. */
export interface Place {
  sheet: number;
  area: Area;
  whole: boolean;
}

/** Lo que hizo la autosuma: dejar abierta una suma (draft) o escribir las que tocaban (edited). */
export interface AutoSummed {
  /** Lo que queda elegido. */
  selection: Area;
  draft: SumDraft | null;
  edited: Edited | null;
}

export interface SumDraft {
  row: number;
  column: number;
  text: string;
  /** Lo que va elegido del texto. */
  start: number;
  end: number;
  /** El rango que cambian las flechas, si es uno solo. */
  pointed: Area | null;
}

/** Lo que se ofrece mientras se escribe una fórmula. */
export interface FormulaHelps {
  functions: FunctionHelp[];
  /** sheet es la hoja que lo define; null si es de todo el libro. */
  names: { name: string; sheet: number | null }[];
  /** body son las filas de datos. */
  tables: { name: string; sheet: number; columns: string[]; body: Area }[];
}

export interface FunctionHelp {
  name: string;
  /** Como la muestra la ventana en una fórmula ya escrita. */
  english: string;
  /** Las maneras de escribirla. Entre corchetes, los argumentos que se pueden dejar. */
  forms: string[][];
  /** Hay otra más nueva: va al final de la lista. */
  older: boolean;
  /** false si solo la calcula Excel. */
  calculated: boolean;
}
