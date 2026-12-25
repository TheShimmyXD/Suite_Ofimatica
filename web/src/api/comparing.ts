// Comparar el libro abierto con otra versión (app/comparison_views.py).
import { readerOf, request } from "./client";
import type { ApiSession, Area, BookView } from "./types";

export type ChangeKind = "lines" | "value" | "formula" | "result" | "format";
export type StylePart =
  "number" | "font" | "fill" | "border" | "alignment" | "protection" | "merged";

/** Un cambio, con su sitio en cada versión. Falta uno de los dos en lo insertado y lo borrado. */
export interface Difference {
  kind: ChangeKind;
  old: Area | null;
  new: Area | null;
  parts: StylePart[];
  before: string;
  after: string;
}

/** count líneas seguidas que están en las dos versiones, y dónde empiezan en cada una. */
export interface Run {
  old: number;
  new: number;
  count: number;
}

/** Una hoja que está en las dos versiones, con su posición en cada una. */
export interface SheetPair {
  old: number;
  new: number;
  name: string;
  rows: Run[];
  columns: Run[];
  differences: Difference[];
}

export interface SheetChange {
  kind: "added" | "removed" | "renamed" | "moved" | "visibility";
  old: number | null;
  new: number | null;
  old_name: string;
  new_name: string;
  is_visible: boolean;
}

/** book es la otra versión, la de antes. shown es cuántos cambios vienen; counts, cuántos hay. */
export interface ComparisonView {
  book: BookView;
  sheet_changes: SheetChange[];
  pairs: SheetPair[];
  counts: Partial<Record<ChangeKind | "sheets", number>>;
  shown: number;
}

const COMPARISON = "/comparison";

export const comparisonApi = {
  ...readerOf(COMPARISON),
  withBackup: (session: ApiSession) => request<ComparisonView>(session, "/backup", {}, COMPARISON),
  withFile: (session: ApiSession, path: string) =>
    request<ComparisonView>(session, "/file", { path }, COMPARISON),
  close: (session: ApiSession) => request<object>(session, "/close", {}, COMPARISON),
};
