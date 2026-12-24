// Un libro de muestra para las pruebas de la ventana: sus hojas, su aspecto y un cambio.
import type { Area, BookView, Edited, SheetLayout, StyleView } from "../api/types";

const STATE = { unsaved: true, can_undo: true, can_redo: false };
export const bookOf = (...names: string[]): BookView => ({
  name: "obra.xlsx",
  path: "/tmp/obra.xlsx",
  is_new: false,
  tabs: names.map((name, index) => ({ index, name, has_cells: true, color: null })),
  hidden: [],
  state: STATE,
});
export const LAYOUT: SheetLayout = {
  rows: 10,
  columns: 6,
  row_size: 20,
  column_size: 64,
  row_bands: [],
  column_bands: [],
  merged: [],
  row_styles: [],
  column_styles: [],
  frozen_rows: 0,
  frozen_columns: 0,
  zoom: 100,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
export const STYLE: StyleView = {
  family: "Calibri",
  size: 14.67,
  line: 20,
  bold: false,
  italic: false,
  strike: false,
  underline: null,
  color: null,
  fill: null,
  gradient: null,
  left: null,
  right: null,
  top: null,
  bottom: null,
  horizontal: null,
  vertical: null,
  wrap: false,
  shrink: false,
  indent: 0,
  points: 11,
  number_format: "General",
};
export const cell = (row: number, column: number): Area => ({
  top: row,
  left: column,
  bottom: row,
  right: column,
});
export const edited = (area: Area, book: BookView | null = null, sheet = 0): Edited => ({
  sheets: [sheet],
  sheet,
  area,
  styles: 1,
  resized: false,
  state: STATE,
  book,
});
