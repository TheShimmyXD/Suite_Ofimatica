// Las partes de la hoja que se ven: una sola, o hasta cuatro cuando hay paneles fijos.
import type { Area, SheetLayout } from "../../api/types";
import type { Axis } from "./axis";

export const HEAD_WIDTH = 48;
export const HEAD_HEIGHT = 22;

/** Lo más que un borde o un relleno se sale de su celda, en píxeles. */
export const SPILL = 3;

export interface View {
  rows: Axis;
  columns: Axis;
  layout: SheetLayout;
  scrollTop: number;
  scrollLeft: number;
  width: number;
  height: number;
}

export interface Spot {
  index: number;
  start: number;
  size: number;
}

/** Un tramo de filas o de columnas: lo que se ve de él y entre qué píxeles. */
export interface Strip {
  spots: Spot[];
  from: number;
  to: number;
  first: number;
  last: number;
  /** Lo que se suma a la posición en la hoja para tener la de la pantalla. */
  shift: number;
}

export interface Pane {
  rows: Strip;
  columns: Strip;
}

/** Los tramos de un eje: el fijo, si hay, y el que se desplaza. */
export function stripsOf(
  axis: Axis,
  frozen: number,
  scroll: number,
  head: number,
  end: number,
): Strip[] {
  const strips: Strip[] = [];
  const edge = edgeOf(axis, frozen);
  if (edge > 0) {
    const last = Math.min(frozen, axis.at(end - head));
    strips.push(strip(axis, 1, last, head, head, Math.min(head + edge, end)));
  }
  if (head + edge < end) {
    const first = Math.max(axis.at(edge + scroll), frozen + 1);
    const last = axis.at(scroll + end - head);
    strips.push(strip(axis, first, last, head - scroll, head + edge, end));
  }
  return strips;
}

export function panesOf(view: View): Pane[] {
  const { rows, columns, layout } = view;
  const across = stripsOf(columns, layout.frozen_columns, view.scrollLeft, HEAD_WIDTH, view.width);
  return stripsOf(rows, layout.frozen_rows, view.scrollTop, HEAD_HEIGHT, view.height).flatMap(
    (down) => across.map((side) => ({ rows: down, columns: side })),
  );
}

/** El rectángulo de un área en la pantalla, con el desplazamiento de ese panel. */
export function boxOf({ rows, columns }: Pick<View, "rows" | "columns">, pane: Pane, area: Area) {
  const left = columns.start(area.left) + pane.columns.shift;
  const top = rows.start(area.top) + pane.rows.shift;
  const right = columns.start(area.right) + columns.size(area.right) + pane.columns.shift;
  const bottom = rows.start(area.bottom) + rows.size(area.bottom) + pane.rows.shift;
  return { left, top, width: right - left, height: bottom - top };
}

/** Dónde se hizo clic. null en un eje es que fue sobre su encabezado. */
export interface Hit {
  row: number | null;
  column: number | null;
}

/** Lo que hay en un punto de la pantalla, contado desde la esquina de la cuadrícula. */
export function hitAt(view: View, x: number, y: number): Hit {
  const { rows, columns, layout, scrollTop, scrollLeft } = view;
  const [right, down] = [x - HEAD_WIDTH, y - HEAD_HEIGHT];
  return {
    row: down < 0 ? null : indexAt(rows, layout.frozen_rows, scrollTop, down),
    column: right < 0 ? null : indexAt(columns, layout.frozen_columns, scrollLeft, right),
  };
}

/** Fuera de la vista sigue contando: al arrastrar más allá del borde, la hoja se desplaza. */
export function indexAt(axis: Axis, frozen: number, scroll: number, pixel: number): number {
  return axis.at(pixelAt(axis, frozen, scroll, pixel));
}

/** Qué píxel del eje está en ese de la vista. */
function pixelAt(axis: Axis, frozen: number, scroll: number, pixel: number): number {
  const isFixed = frozen > 0 && pixel < edgeOf(axis, frozen);
  return isFixed ? pixel : pixel + scroll;
}

/** Ese punto de la pantalla en píxeles de la hoja, desde la esquina de A1. */
export function sheetPoint(view: View, x: number, y: number): { x: number; y: number } {
  const { rows, columns, layout, scrollTop, scrollLeft } = view;
  return {
    x: pixelAt(columns, layout.frozen_columns, scrollLeft, x - HEAD_WIDTH),
    y: pixelAt(rows, layout.frozen_rows, scrollTop, y - HEAD_HEIGHT),
  };
}

/** El desplazamiento más cercano al actual con el que se ve esa fila o columna. */
export function scrollToShow(
  axis: Axis,
  frozen: number,
  index: number,
  scroll: number,
  room: number,
): number {
  if (index <= frozen) {
    return scroll;
  }
  const edge = edgeOf(axis, frozen);
  const start = axis.start(index) - edge;
  const enough = start + axis.size(index) - (room - edge);
  // Si no cabe entera, manda su comienzo.
  return Math.min(start, Math.max(scroll, enough));
}

/**
 * El desplazamiento tras cambiar el zoom: arriba queda la misma fila y, si la activa (index) se
 * veía, se sigue viendo.
 */
export function scrollAfterZoom(
  before: Axis,
  after: Axis,
  frozen: number,
  index: number,
  scroll: number,
  room: number,
): number {
  const pixel = scroll + edgeOf(before, frozen);
  const first = before.at(pixel);
  const part = (pixel - before.start(first)) / (before.size(first) || 1);
  const next = after.start(first) + Math.round(part * after.size(first)) - edgeOf(after, frozen);
  const wasInView = scrollToShow(before, frozen, index, scroll, room) === scroll;
  return wasInView ? scrollToShow(after, frozen, index, next, room) : next;
}

/** Dónde termina lo fijo de un eje, en píxeles. */
function edgeOf(axis: Axis, frozen: number): number {
  return frozen > 0 ? axis.start(frozen) + axis.size(frozen) : 0;
}

export function areaOf({ rows, columns }: Pane): Area {
  return { top: rows.first, left: columns.first, bottom: rows.last, right: columns.last };
}

/** La parte del tramo entre dos píxeles, con las filas o columnas que la tocan. */
export function narrow(whole: Strip, from: number, to: number): Strip {
  const spots = whole.spots.filter(
    ({ start, size }) => start + size + SPILL > from && start - SPILL < to,
  );
  const [first, last] = [spots[0]?.index, spots[spots.length - 1]?.index];
  return {
    ...whole,
    spots,
    from: Math.max(from, whole.from),
    to: Math.min(to, whole.to),
    first: first ?? whole.first,
    last: last ?? whole.last,
  };
}

function strip(
  axis: Axis,
  first: number,
  last: number,
  shift: number,
  from: number,
  to: number,
): Strip {
  const spots: Spot[] = [];
  let start = axis.start(first) + shift;
  for (let index = first; index <= last; index += 1) {
    const size = axis.size(index);
    if (size > 0) {
      spots.push({ index, start, size });
      start += size;
    }
  }
  return { spots, from, to, first, last, shift };
}
