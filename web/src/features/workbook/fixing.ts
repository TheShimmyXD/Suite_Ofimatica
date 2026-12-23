// F4 mientras se escribe una fórmula: fija la referencia del cursor y va cambiando los $.
// Medido en Excel: "fijar" de tests/fixtures/excel_helps.json.
import { MOST_COLUMNS, MOST_ROWS } from "./axis";
import { columnNumber } from "../../shared/references";

/** Lo escrito y lo que queda elegido en el editor. */
export interface Written {
  text: string;
  start: number;
  end: number;
}

interface Reference {
  start: number;
  end: number;
  text: string;
}

// Lo que no es una referencia se lee entero para no buscar dentro: textos, hojas, columnas de
// una tabla, nombres y números.
const PIECES = new RegExp(
  [
    `"(?:[^"]|"")*"?`,
    `'(?:[^']|'')*'?`,
    String.raw`\[[^\]]*\]?`,
    String.raw`(?<lines>\$?[A-Z]{1,3}:\$?[A-Z]{1,3}(?![\p{L}\d_.(!])|\$?\d{1,7}:\$?\d{1,7}(?!\d))`,
    String.raw`(?<cell>\$?[A-Z]{1,3}\$?\d{1,7}(?![\p{L}\d_.(![]))`,
    String.raw`[\p{L}_\\][\p{L}\d_.\\]*`,
    String.raw`\d[\d.,]*(?:E[+-]?\d+)?`,
  ].join("|"),
  "giu",
);
const CELL = /^(\$?)([A-Z]+)(\$?)(\d+)$/i;

/** Una fórmula empieza por =, + o -. */
export const isFormula = (text: string): boolean => /^[=+-]/.test(text);

/** Las celdas y las filas o columnas enteras que nombra la fórmula. A1:B2 son dos. */
function referencesIn(text: string): Reference[] {
  const found: Reference[] = [];
  for (const { 0: piece, index, groups } of text.matchAll(PIECES)) {
    if (groups?.lines !== undefined || (groups?.cell !== undefined && isCell(piece))) {
      found.push({ start: index, end: index + piece.length, text: piece });
    }
  }
  return found;
}

function isCell(text: string): boolean {
  const [, , letters, , digits] = CELL.exec(text) ?? [];
  const row = Number(digits);
  return columnNumber(letters) <= MOST_COLUMNS && row >= 1 && row <= MOST_ROWS;
}

/** Cuántas veces se oprimió F4 desde la referencia suelta: A1, $A$1, A$1 y $A1. */
function stepOf(text: string): number {
  const cell = CELL.exec(text);
  if (cell === null) {
    return text.includes("$") ? 1 : 0;
  }
  return cell[1] ? (cell[3] ? 1 : 3) : cell[3] ? 2 : 0;
}

function atStep(text: string, step: number): string {
  const cell = CELL.exec(text);
  if (cell === null) {
    const [first, last] = text.toUpperCase().replaceAll("$", "").split(":");
    return step % 2 === 1 ? `$${first}:$${last}` : `${first}:${last}`;
  }
  const [column, row] = [step === 1 || step === 3 ? "$" : "", step === 1 || step === 2 ? "$" : ""];
  return `${column}${cell[2].toUpperCase()}${row}${cell[4]}`;
}

/** La referencia con los $ que le tocan tras oprimir F4 esas veces, en todas sus esquinas. */
export function fixedAt(name: string, step: number): string {
  let [written, last] = ["", 0];
  for (const one of referencesIn(name)) {
    written += name.slice(last, one.start) + atStep(one.text, step);
    last = one.end;
  }
  return written + name.slice(last);
}

/** null si ahí no hay ninguna referencia. */
export function cycleFixed(text: string, start: number, end: number): Written | null {
  if (!isFormula(text)) {
    return null;
  }
  const all = referencesIn(text);
  // Tras cerrar el paréntesis, F4 sigue siendo de la última referencia y el cursor no se mueve.
  const closed = start === end && text[start - 1] === ")" ? 1 : 0;
  const spot = start - closed;
  const chosen =
    start === end
      ? all.filter((one) => (closed ? one.end === spot : one.start <= spot && spot <= one.end))
      : all.filter((one) => one.start <= end && one.end >= start);
  if (chosen.length === 0) {
    return null;
  }
  // Con varias elegidas, todas quedan como la primera.
  const step = (stepOf(chosen[0].text) + 1) % 4;
  let [written, last] = ["", 0];
  let from = 0;
  for (const one of chosen) {
    written += text.slice(last, one.start);
    from = one === chosen[0] ? written.length : from;
    written += atStep(one.text, step);
    last = one.end;
  }
  const to = written.length;
  const whole = written + text.slice(last);
  // Al final de lo escrito tampoco queda nada elegido: se puede seguir escribiendo.
  if (closed > 0 || (start === end && end === text.length)) {
    const caret = to + (start - last);
    return { text: whole, start: caret, end: caret };
  }
  // Lo que ya estaba elegido por fuera de las referencias sigue elegido.
  const grown = whole.length - text.length;
  return start === end
    ? { text: whole, start: from, end: to }
    : { text: whole, start: Math.min(from, start), end: Math.max(to, end + grown) };
}
