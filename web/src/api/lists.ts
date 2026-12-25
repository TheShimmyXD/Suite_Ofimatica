// Lo que la ventana pide para ordenar y filtrar (app/list_desk.py). Cada lista se nombra por una
// celda o un rango suyo.
import { rangeName, request } from "./client";
import type { ApiSession, Area, Edited, Spot } from "./types";

/** Un filtro: sus flechas van en la primera fila del área. */
export interface FilterView {
  area: Area;
  /** Las columnas que ya filtran. */
  filtering: number[];
  /** Si es de una tabla y no de la hoja. */
  in_table: boolean;
}

/** La lista que se va a ordenar, con su encabezado si has_heading. */
export interface ListView {
  area: Area;
  has_heading: boolean;
  /** Lo que se ve en cada celda de su primera fila, sea o no el encabezado. */
  headings: string[];
  /** De qué es cada columna: decide cómo se llama su orden. */
  kinds: ColumnKind[];
}

export interface SortKey {
  column: number;
  descends: boolean;
}

export type Comparison =
  "equal" | "notEqual" | "greaterThan" | "greaterThanOrEqual" | "lessThan" | "lessThanOrEqual";

export interface Condition {
  comparison: Comparison;
  text: string;
}

export interface TopItems {
  count: number;
  is_top: boolean;
  is_percent: boolean;
}

/** De qué son más celdas de una columna: decide los textos de su menú. */
export type ColumnKind = "text" | "number" | "date";

/** Los valores de una columna, en el orden en que se muestran. */
export interface FilterValues {
  /** Año, mes y día y, si alguna de la columna tiene hora, hasta el segundo. */
  dates: { parts: number[]; is_marked: boolean }[];
  texts: { text: string; is_marked: boolean }[];
  /** Si están marcadas las vacías; null si no hay. */
  blanks: boolean | null;
  /** Si no caben todos. */
  is_cut: boolean;
  kind: ColumnKind;
}

/** Lo que ya filtra una columna, si no es una lista de valores. */
export interface RuleView {
  conditions: Condition[];
  needs_all: boolean;
  top: TopItems | null;
  above_average: boolean | null;
  /** Un filtro que la suite conserva y no sabe cambiar. */
  other: boolean;
}

export interface ColumnView {
  values: FilterValues;
  is_filtering: boolean;
  /** null si filtra por valores o no filtra. */
  rule: RuleView | null;
}

/** Lo que se marca. Una fecha puede ser solo su año, o su año y su mes: van todas las de adentro. */
export interface ChosenValues {
  texts: string[];
  has_blanks: boolean;
  dates: number[][];
}

/** Lo que filtra una columna: uno solo de estos. Sin ninguno, deja de filtrar. */
export type FilterRule =
  | { values: ChosenValues }
  | { conditions: Condition[]; needs_all: boolean }
  | { top: TopItems }
  | { above_average: boolean }
  | Record<string, never>;

/** Lo que hizo un botón de ordenar; wider es la lista entera, para preguntar si se ordena. */
export interface Sorted {
  edited: Edited | null;
  wider: Area | null;
}

const at = (sheet: number, path: string) => `/sheets/${sheet}${path}`;

export const listsApi = {
  list: (session: ApiSession, sheet: number, area: Area) =>
    request<ListView>(session, at(sheet, `/list?area=${rangeName(area)}`)),
  sort: (
    session: ApiSession,
    sheet: number,
    { area, has_heading }: Pick<ListView, "area" | "has_heading">,
    keys: SortKey[],
    exact: boolean,
  ) =>
    request<Edited>(session, at(sheet, "/sort"), {
      area: rangeName(area),
      keys,
      has_heading,
      exact,
    }),
  /** Los botones de ordenar. widens: si se ordena la lista entera; null, aún no se preguntó. */
  sortByCell: (
    session: ApiSession,
    sheet: number,
    area: Area,
    { row, column }: Spot,
    descends: boolean,
    widens: boolean | null,
  ) =>
    request<Sorted>(session, at(sheet, "/sort/cell"), {
      area: rangeName(area),
      row,
      column,
      descends,
      widens,
    }),
  /** Lo que muestra la flecha de esa columna. */
  column: (session: ApiSession, sheet: number, area: Area, column: number) =>
    request<ColumnView>(session, at(sheet, `/filter?area=${rangeName(area)}&column=${column}`)),
  filter: (session: ApiSession, sheet: number, area: Area, column: number, rule: FilterRule) =>
    request<Edited>(session, at(sheet, "/filter"), { area: rangeName(area), column, ...rule }),
  /** Pone las flechas o las quita. */
  toggle: (session: ApiSession, sheet: number, area: Area) =>
    request<Edited>(session, at(sheet, "/filter/toggle"), { area: rangeName(area) }),
  clear: (session: ApiSession, sheet: number, area: Area) =>
    request<Edited>(session, at(sheet, "/filter/clear"), { area: rangeName(area) }),
  reapply: (session: ApiSession, sheet: number, area: Area) =>
    request<Edited>(session, at(sheet, "/filter/reapply"), { area: rangeName(area) }),
};
