// Lo que la ventana pide para buscar y reemplazar en una hoja (app/finding_desk.py).
import { rangeName, request } from "./client";
import type { ApiSession, Area, Edited, Spot } from "./types";

export interface Search {
  what: string;
  /** Si es todo lo que hay en la celda. */
  whole: boolean;
  match_case: boolean;
}

/** La celda a la que se va, y cuál es de las count que hay, desde 1. spot es null sin ninguna. */
export interface Found {
  count: number;
  position: number;
  spot: Spot | null;
}

/** Una de la lista: lo que se ve en ella y, si la tiene, su fórmula. */
export interface FoundCell extends Spot {
  name: string | null;
  value: string;
  formula: string | null;
}

/** Todas las que hay y, por filas, las primeras. */
export interface Listed {
  count: number;
  cells: FoundCell[];
}

export interface Replaced {
  edited: Edited;
  /** En cuántas celdas se reemplazó. */
  count: number;
  /** La fórmula que habría quedado mal escrita, donde se detuvo. */
  stopped_at: Spot | null;
  /** Cuántas no se tocaron por ser de una matriz. */
  arrays: number;
}

export interface Way {
  backwards: boolean;
  /** Busca en lo que se ve y no en lo que muestra la barra. */
  in_values: boolean;
}

const named = (area: Area | null) => (area === null ? null : rangeName(area));

/** Con area se mira solo dentro de ella. */
export const findingApi = {
  /** La siguiente después de esa celda. */
  find: (
    session: ApiSession,
    sheet: number,
    search: Search,
    { row, column }: Spot,
    way: Way,
    area: Area | null,
  ) =>
    request<Found>(session, `/sheets/${sheet}/find`, {
      ...search,
      ...way,
      row,
      column,
      area: named(area),
    }),
  /** Todas, con in_values en lo que se ve. */
  findAll: (
    session: ApiSession,
    sheet: number,
    search: Search,
    in_values: boolean,
    area: Area | null,
  ) =>
    request<Listed>(session, `/sheets/${sheet}/find/all`, {
      ...search,
      in_values,
      area: named(area),
    }),
  replace: (session: ApiSession, sheet: number, search: Search, text: string, area: Area | null) =>
    request<Replaced>(session, `/sheets/${sheet}/replace`, {
      ...search,
      new: text,
      area: named(area),
    }),
};
