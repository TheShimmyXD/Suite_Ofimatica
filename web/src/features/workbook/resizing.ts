// Cambiar el ancho o el alto con el ratón, desde el borde de un encabezado. Sin React.
import type { LineResize } from "../../api/types";
import { MOST_COLUMNS, MOST_ROWS, type Axis } from "./axis";
import { HEAD_HEIGHT, HEAD_WIDTH, sheetPoint, type View } from "./panes";
import { fullRange, rangeOf, type Ground, type Selection } from "./selection";

/** La fila o columna de la que se toma el borde. */
export interface Edge {
  line: number;
  of_rows: boolean;
}

/** Filas o columnas enteras, de first a last. */
export interface Span {
  first: number;
  last: number;
}

/** Lo que se le pide al Python, sin decir aún si son filas. */
export type Resized = Omit<LineResize, "of_rows">;

// A cuántos píxeles del borde lo toma el puntero: un cuarto de lo que mide la fila o columna donde
// está, sin pasar de estos. Medido en Excel con líneas de 8 a 103 píxeles.
const MOST_NEAR = { rows: 5, columns: 8 };

/** El borde que está bajo el puntero, o null. x e y se cuentan desde la esquina de la cuadrícula. */
export function edgeAt(view: View, x: number, y: number): Edge | null {
  const of_rows = x < HEAD_WIDTH;
  if (of_rows === y < HEAD_HEIGHT) {
    // En la hoja, o en la esquina que elige todo.
    return null;
  }
  const point = sheetPoint(view, x, y);
  const line = of_rows
    ? lineAt(view.rows, point.y, MOST_NEAR.rows)
    : lineAt(view.columns, point.x, MOST_NEAR.columns);
  return line === null ? null : { line, of_rows };
}

/** Justo después de unas ocultas se toma la última de ellas, como en Excel. */
function lineAt(axis: Axis, pixel: number, most: number): number | null {
  const index = axis.at(pixel);
  const [start, size] = [axis.start(index), axis.size(index)];
  const near = Math.min(Math.floor(size / 4), most);
  if (index > 1 && pixel - start <= near) {
    return index - 1;
  }
  return start + size - pixel <= near ? index : null;
}

/** Las filas o columnas enteras elegidas, si esa es una de ellas; si no, solo esa. */
export function linesOf(ground: Ground, selection: Selection, { line, of_rows }: Edge): Span {
  const range = fullRange(ground, selection, rangeOf([], selection));
  const { top, left, bottom, right } = range;
  const isWhole = of_rows
    ? left === 1 && right === MOST_COLUMNS
    : top === 1 && bottom === MOST_ROWS;
  const [first, last] = of_rows ? [top, bottom] : [left, right];
  return isWhole && first <= line && line <= last ? { first, last } : { first: line, last: line };
}

/** La medida escrita, con coma o punto. null si no es un número. */
export function lineSizeFrom(text: string): number | null {
  const size = text.trim() === "" ? NaN : Number(text.trim().replace(",", "."));
  return Number.isFinite(size) ? size : null;
}

/**
 * Lo que deja soltar el borde de esa línea a by píxeles de donde estaba. Con varias elegidas todas
 * quedan de esa medida. Con una sola, si se suelta antes de su comienzo se ocultan las que se
 * pasaron, y la línea donde cae se queda con lo que hay hasta ahí. null si no se movió.
 */
export function resizedBy(axis: Axis, line: number, chosen: Span, by: number): Resized | null {
  if (by === 0) {
    return null;
  }
  const pixels = axis.size(line) + by;
  if (pixels >= 0 || chosen.first < chosen.last) {
    return { ...chosen, pixels: Math.max(pixels, 0) };
  }
  const goal = axis.start(line) + pixels;
  const first = goal > 0 ? axis.at(goal) : 1;
  const left = Math.max(goal - axis.start(first), 0);
  return { first, last: first, pixels: left, hides_next: line - first };
}
