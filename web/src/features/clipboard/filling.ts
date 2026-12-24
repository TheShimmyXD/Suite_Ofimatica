// El controlador de relleno: el cuadrito de la esquina de lo elegido. Sin React.
import type { Area } from "../../api/types";
import { boxOf, panesOf, type Pane, type View } from "../workbook/panes";
import type { Cell } from "../workbook/selection";

// Lo que mide de lado, y a cuántos píxeles de su centro todavía se agarra.
export const HANDLE_SIZE = 6;
const REACH = 5;

export interface Point {
  x: number;
  y: number;
}

/** Hasta dónde llega el relleno: en un solo sentido, el que más se aleja. null si no sale. */
export function stretchedTo(source: Area, { row, column }: Cell): Area | null {
  const { top, left, bottom, right } = source;
  const down = Math.max(row - bottom, top - row, 0);
  const across = Math.max(column - right, left - column, 0);
  if (down === 0 && across === 0) {
    return null;
  }
  return down >= across
    ? { ...source, top: Math.min(top, row), bottom: Math.max(bottom, row) }
    : { ...source, left: Math.min(left, column), right: Math.max(right, column) };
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
