// Lo que devuelve la API. Las claves van igual que en Python (app/desk.py).

export interface ApiSession {
  port: number | null;
  token: string;
  error: string | null;
}

export interface SheetTab {
  /** Posición en el libro, contando las ocultas. */
  index: number;
  name: string;
  has_cells: boolean;
}

export interface BookView {
  name: string;
  path: string;
  tabs: SheetTab[];
}

export interface CurrentBook {
  book: BookView | null;
  /** El libro con que se lanzó la ventana y que todavía no se ha abierto. */
  requested: string | null;
}

/** Rectángulo de celdas, con los cuatro bordes incluidos y contando desde 1. */
export interface Area {
  top: number;
  left: number;
  bottom: number;
  right: number;
}

/** Filas o columnas seguidas con la misma medida en píxeles; 0 es que están ocultas. */
export interface Band {
  first: number;
  last: number;
  size: number;
}

export interface SheetLayout {
  rows: number;
  columns: number;
  row_size: number;
  column_size: number;
  row_bands: Band[];
  column_bands: Band[];
  merged: Area[];
}

export interface CellView {
  row: number;
  column: number;
  text: string;
  kind: "number" | "text" | "logical" | "error";
}
