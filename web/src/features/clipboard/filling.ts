// El controlador de relleno: el cuadrito de la esquina de lo elegido. Sin React.
import type { Area } from "../../api/types";
import type { Axis } from "../workbook/axis";
import { boxOf, panesOf, type Pane, type View } from "../workbook/panes";
import { same } from "../workbook/selection";

// Lo que mide de lado, y a cuántos píxeles de su centro todavía se agarra.
export const HANDLE_SIZE = 6;
const REACH = 5;

export interface Point {
  x: number;
  y: number;
}

/** Lo que hará soltar el controlador: llenar area o, hacia adentro, dejar area y borrar cleared. */
export interface Pull {
  area: Area;
  cleared: Area | null;
}

/**
 * Hasta dónde llega el arrastre, como en Excel: en un solo sentido, el que más píxeles se aleja, y
 * cada fila o columna cuenta desde su mitad. point va en píxeles de la hoja. null si no cambia nada.
 */
export function pulledTo(source: Area, point: Point, rows: Axis, columns: Axis): Pull | null {
  const down = point.y - rows.start(source.bottom) - rows.size(source.bottom);
  const right = point.x - columns.start(source.right) - columns.size(source.right);
  const up = rows.start(source.top) - point.y;
  const left = columns.start(source.left) - point.x;
  const [away, aside] = [Math.max(down, up), Math.max(right, left)];
  if (away <= 0 && aside <= 0) {
    return shrunkTo(source, point, rows, columns, down <= right);
  }
  const area = { ...source };
  if (away >= aside) {
    area.bottom = down > 0 ? lastBefore(rows, point.y) : area.bottom;
    area.top = up > 0 ? firstAfter(rows, point.y) : area.top;
  } else {
    area.right = right > 0 ? lastBefore(columns, point.x) : area.right;
    area.left = left > 0 ? firstAfter(columns, point.x) : area.left;
  }
  return same(area, source) ? null : { area, cleared: null };
}

/** Hacia adentro: queda el comienzo de lo elegido. Antes de su primera mitad, se borra todo. */
function shrunkTo(
  source: Area,
  point: Point,
  rows: Axis,
  columns: Axis,
  byRows: boolean,
): Pull | null {
  const last = byRows ? lastBefore(rows, point.y) : lastBefore(columns, point.x);
  if (last < (byRows ? source.top : source.left)) {
    return { area: source, cleared: source };
  }
  const area = byRows ? { ...source, bottom: last } : { ...source, right: last };
  const cleared = byRows ? { ...source, top: last + 1 } : { ...source, left: last + 1 };
  return same(area, source) ? null : { area, cleared };
}

/** La última fila o columna con la mitad antes de ese píxel. */
function lastBefore(axis: Axis, pixel: number): number {
  const index = axis.at(pixel);
  return pixel - axis.start(index) >= axis.size(index) / 2 ? index : index - 1;
}

/** La primera con la mitad después de ese píxel. */
function firstAfter(axis: Axis, pixel: number): number {
  const index = axis.at(pixel);
  return pixel - axis.start(index) <= axis.size(index) / 2 ? index : index + 1;
}

/** Dónde queda el controlador en la pantalla; null si esa esquina no se ve. */
export function handleAt(view: View, range: Area, panes: Pane[] = panesOf(view)): Point | null {
  const { bottom, right } = range;
  const pane = panes.find(
    ({ rows, columns }) =>
      rows.first <= bottom &&
      bottom <= rows.last &&
      columns.first <= right &&
      right <= columns.last,
  );
  if (pane === undefined) {
    return null;
  }
  const { left, top, width, height } = boxOf(view, pane, range);
  const [x, y] = [left + width - 1, top + height - 1];
  // La última celda que se ve puede estar cortada.
  return x <= pane.columns.to && y <= pane.rows.to ? { x, y } : null;
}

export const isOver = (handle: Point | null, { x, y }: Point): boolean =>
  handle !== null && Math.abs(handle.x - x) <= REACH && Math.abs(handle.y - y) <= REACH;
