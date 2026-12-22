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
  const edge = frozen > 0 ? axis.start(frozen) + axis.size(frozen) : 0;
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
