// Las listas de valores medidas en Excel: tests/fixtures/excel_filter_lists.json y
// excel_filter_search.json.
import lists from "../../../tests/fixtures/excel_filter_lists.json";
import searches from "../../../tests/fixtures/excel_filter_search.json";
import type { FilterValues } from "../api/lists";

/** Un renglón: a qué profundidad va, lo que se lee y su marca (1 marcada, 2 a medias, 3 no). */
export type Row = [depth: number, text: string, mark: number];

interface Searched {
  all: Row[];
  /** Lo que deja a la vista cada búsqueda; null si nada. */
  searches: Record<string, Row[] | null>;
}

export const LISTS = Object.entries(lists as unknown as Record<string, Row[]>);
export const SEARCHES = Object.entries(searches as unknown as Record<string, Searched>).flatMap(
  ([name, { all, searches: asked }]) =>
    Object.entries(asked).map(([text, found]) => ({ name, text, all, found: found ?? [] })),
);

const MONTHS = [
  ...["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio"],
  ...["agosto", "septiembre", "octubre", "noviembre", "diciembre"],
];

/** Lo que la API manda para una de esas listas. */
export function valuesOf(rows: Row[]): FilterValues {
  const values: FilterValues = { dates: [], texts: [], blanks: null, is_cut: false, kind: "text" };
  const parts: number[] = [];
  rows.slice(1).forEach(([depth, text, mark], i, rest) => {
    const inner = rest[i + 1]?.[0] ?? 0;
    if (depth > 0 || inner > 0) {
      parts[depth] = depth === 1 ? MONTHS.indexOf(text) + 1 : Number(text.replace(":", ""));
      if (inner <= depth) {
        values.dates.push({ parts: parts.slice(0, depth + 1), is_marked: mark === 1 });
      }
    } else if (text === "(Vacías)") {
      values.blanks = mark === 1;
    } else {
      values.texts.push({ text, is_marked: mark === 1 });
    }
  });
  return values;
}
