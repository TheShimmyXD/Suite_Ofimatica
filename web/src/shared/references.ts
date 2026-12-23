/** 1 es A, 26 es Z y 27 es AA. */
export function columnLetters(column: number): string {
  let letters = "";
  for (let rest = column; rest > 0; rest = Math.floor((rest - 1) / 26)) {
    letters = String.fromCharCode(65 + ((rest - 1) % 26)) + letters;
  }
  return letters;
}

/** El nombre de una celda: fila 3 y columna 2 es B3. */
export function cellName(row: number, column: number): string {
  return `${columnLetters(column)}${row}`;
}

/** Al revés que columnLetters. Vale en minúsculas. */
export function columnNumber(letters: string): number {
  return [...letters.toUpperCase()].reduce((sum, one) => sum * 26 + one.charCodeAt(0) - 64, 0);
}

// Lo que se confunde con una celda o con una fila y columna, y lo que no es solo letras y números.
const PLAIN_SHEET = /^[\p{L}_][\p{L}\d_.]*$/u;
const LIKE_CELL = /^([A-Z]{1,3}\d+|[RLFC]\d*([RLFC]\d*)?)$/i;

/** Lo que va delante de una celda de esa hoja: 'Mi hoja'! Ante la duda, con comillas. */
export function sheetPrefix(name: string): string {
  const isPlain = PLAIN_SHEET.test(name) && !LIKE_CELL.test(name);
  return isPlain ? `${name}!` : `'${name.replaceAll("'", "''")}'!`;
}
