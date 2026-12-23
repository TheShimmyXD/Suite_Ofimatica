// Dónde está el cursor dentro de una fórmula: en qué función, en qué argumento o en qué tabla.

export interface Call {
  /** Vacío en un paréntesis suelto o en una matriz {}. */
  name: string;
  /** Cuántos ; hay antes del cursor. */
  argument: number;
}

/** Dentro de los corchetes de una tabla: Ventas[...]. */
export interface TableSpot {
  /** Vacío si no se escribió: es la tabla de la propia celda. */
  name: string;
  /** Dónde empieza lo que se escribe; null si ahí no va una columna. */
  start: number | null;
  /** Después de una @. */
  ofRow: boolean;
  /** Con corchetes propios: Ventas[[Costo total]. */
  wrapped: boolean;
}

export interface Context {
  /** Dentro de un texto o del nombre de una hoja. */
  inText: boolean;
  /** Las que siguen abiertas; la de más adentro, al final. */
  calls: Call[];
  table: TableSpot | null;
}

const WORD_BEFORE = /[\p{L}_\\][\p{L}\d._\\]*$/u;

export const wordBefore = (text: string): string => WORD_BEFORE.exec(text)?.[0] ?? "";

export function contextAt(text: string, caret: number): Context {
  const calls: Call[] = [];
  let quote = "";
  let depth = 0;
  let table = null as TableSpot | null;
  for (let i = 0; i < caret; i++) {
    const char = text[i];
    if (quote) {
      // Una comilla doble dentro cierra y vuelve a abrir: da lo mismo.
      quote = char === quote ? "" : quote;
    } else if (table !== null) {
      if (char === "'") {
        // Lo que sigue va tal cual: '# o ''.
        i++;
      } else if (char === "[") {
        depth++;
        table = { ...table, start: i + 1, wrapped: true };
      } else if (char === "]") {
        depth--;
        table = depth === 0 ? null : { ...table, start: null, wrapped: false };
      } else if (char === "@") {
        table = { ...table, start: i + 1, ofRow: true };
      }
    } else if (char === '"' || char === "'") {
      quote = char;
    } else if (char === "[") {
      depth = 1;
      table = { name: wordBefore(text.slice(0, i)), start: i + 1, ofRow: false, wrapped: false };
    } else if (char === "(" || char === "{") {
      calls.push({ name: char === "(" ? wordBefore(text.slice(0, i)) : "", argument: 0 });
    } else if (char === ")" || char === "}") {
      calls.pop();
    } else if (char === ";" && calls.length > 0) {
      calls[calls.length - 1].argument++;
    }
  }
  return { inText: quote !== "", calls, table };
}
