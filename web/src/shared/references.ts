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
