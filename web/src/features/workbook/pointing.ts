// Meter en una fórmula la celda o el rango que se señala con el ratón.
import { cellName, columnLetters } from "../../shared/references";
import { activeCell, rangeOf, type Ground, type Selection } from "./selection";

/** Si en ese punto de la fórmula va una referencia: después de un operador, un ( o un ;. */
export function takesReference(text: string, caret: number): boolean {
  const before = text.slice(0, caret);
  const isInText = before.split('"').length % 2 === 0;
  return /^[=+-]/.test(text) && !isInText && /[=(;:+\-*/^&<>\\{]\s*$/.test(before);
}

/** El nombre de lo elegido. Una combinada sola se nombra por su primera celda. */
export function referenceTo({ merged }: Ground, selection: Selection): string {
  const { anchor, corner, whole } = selection;
  const { top, left, bottom, right } = rangeOf(merged, selection);
  if (whole && anchor.row === 1 && corner.row !== 1) {
    return `${columnLetters(left)}:${columnLetters(right)}`;
  }
  if (whole) {
    return `${top}:${bottom}`;
  }
  if (anchor.row === corner.row && anchor.column === corner.column) {
    const { row, column } = activeCell(merged, selection);
    return cellName(row, column);
  }
  return `${cellName(top, left)}:${cellName(bottom, right)}`;
}

/** Cambia lo que hay entre dos puntos del texto. end es dónde termina lo que se metió. */
export function placeReference(text: string, start: number, end: number, name: string) {
  return { text: text.slice(0, start) + name + text.slice(end), end: start + name.length };
}
