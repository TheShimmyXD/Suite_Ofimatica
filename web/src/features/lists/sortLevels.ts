// Los niveles del cuadro de ordenar. El primero manda; los demás deciden los empates.
import type { ColumnKind, ListView, SortKey } from "../../api/lists";
import { columnLetters } from "../../shared/references";

/** column es null mientras no se elige. id distingue a dos niveles iguales. */
export interface Level {
  id: number;
  column: number | null;
  descends: boolean;
}

const nextId = (levels: Level[]) => Math.max(0, ...levels.map(({ id }) => id)) + 1;

export const newLevel = (levels: Level[]): Level => ({
  id: nextId(levels),
  column: null,
  descends: false,
});

/** El nivel nuevo, o la copia de uno, va justo debajo del elegido. */
export const withLevel = (levels: Level[], at: number, level: Level): Level[] => [
  ...levels.slice(0, at + 1),
  { ...level, id: nextId(levels) },
  ...levels.slice(at + 1),
];

export const withoutLevel = (levels: Level[], at: number): Level[] =>
  levels.filter((_, place) => place !== at);

/** Cambia el nivel de lugar con el de al lado. */
export function movedLevel(levels: Level[], at: number, by: 1 | -1): Level[] {
  const next = [...levels];
  [next[at], next[at + by]] = [levels[at + by], levels[at]];
  return next;
}

/** Los niveles como los pide la API; null si a alguno le falta la columna o si no hay. */
export function keysOf(levels: Level[]): SortKey[] | null {
  const keys = levels.flatMap(({ column, descends }) =>
    column === null ? [] : [{ column, descends }],
  );
  return keys.length > 0 && keys.length === levels.length ? keys : null;
}

/** Cómo se llama ordenar cada clase de columna, hacia arriba y hacia abajo. */
const ORDERS: Record<ColumnKind, [up: string, down: string]> = {
  text: ["A a Z", "Z a A"],
  number: ["De menor a mayor", "De mayor a menor"],
  date: ["De más antiguos a más recientes", "De más recientes a más antiguos"],
};

/** Los dos órdenes de esa columna; sin elegirla todavía, los de un texto. */
export const orderNames = ({ area, kinds }: ListView, column: number | null) =>
  ORDERS[(column === null ? undefined : kinds[column - area.left]) ?? "text"];

/** Cómo se llama cada columna de la lista: por su encabezado, si lo tiene, o por su letra. */
export function columnNames({ area, headings }: ListView, hasHeading: boolean) {
  return headings.map((heading, place) => {
    const column = area.left + place;
    const letters = `Columna ${columnLetters(column)}`;
    return { column, name: hasHeading ? heading || `(${letters})` : letters };
  });
}
