// Meter en una fórmula la celda o el rango que se señala con el ratón o con las flechas.
import { cellName, columnLetters } from "../../shared/references";
import { MOST_COLUMNS, MOST_ROWS } from "./axis";
import { activeCell, rangeOf, type Ground, type Selection } from "./selection";

/** Si en ese punto de la fórmula va una referencia: después de un operador, un ( o un ;. */
export function takesReference(text: string, caret: number): boolean {
  const before = text.slice(0, caret);
  const isInText = before.split('"').length % 2 === 0;
  return /^[=+-]/.test(text) && !isInText && /[=(;:+\-*/^&<>\\{]\s*$/.test(before);
}

/**
 * El nombre de lo elegido. Una combinada sola se nombra por su primera celda. Con asRange, una
 * celda también lleva sus dos esquinas: C9:C9.
 */
export function referenceTo({ merged }: Ground, selection: Selection, asRange = false): string {
  const { anchor, corner, whole } = selection;
  const { top, left, bottom, right } = rangeOf(merged, selection);
  const isTall = top === 1 && bottom === MOST_ROWS;
  if (isTall || (whole && anchor.row === 1 && corner.row !== 1)) {
    return `${columnLetters(left)}:${columnLetters(right)}`;
  }
  if (whole || (left === 1 && right === MOST_COLUMNS)) {
    return `${top}:${bottom}`;
  }
  if (!asRange && anchor.row === corner.row && anchor.column === corner.column) {
    const { row, column } = activeCell(merged, selection);
    return cellName(row, column);
  }
  return `${cellName(top, left)}:${cellName(bottom, right)}`;
}

/** Cambia lo que hay entre dos puntos del texto. end es dónde termina lo que se metió. */
export function placeReference(text: string, start: number, end: number, name: string) {
  return { text: text.slice(0, start) + name + text.slice(end), end: start + name.length };
}
