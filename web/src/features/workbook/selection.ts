// Lo elegido en la hoja y cómo se mueve con el teclado. Sin React ni píxeles.
import type { SheetProtection } from "../../api/protection";
import type { Area, Lines, Spot } from "../../api/types";
import { MOST_COLUMNS, MOST_ROWS, type Axis } from "./axis";
import type { Hit } from "./panes";

export type Cell = Spot;

export interface Selection {
  /** Donde empezó: la celda activa sale de ella. */
  anchor: Cell;
  /** La esquina opuesta del rango. */
  corner: Cell;
  /** Filas o columnas enteras: no crece con las combinadas que toca. */
  whole?: boolean;
  /** La celda activa, si al buscar se movió dentro de lo elegido. */
  active?: Cell;
  /** Columna donde empezó una fila escrita con Tab: Enter vuelve a ella. */
  tabStart?: number;
}

/** Lo que hace falta de una hoja para moverse por ella. */
export interface Ground {
  rows: Axis;
  columns: Axis;
  merged: Area[];
  /** null si la hoja no está protegida. */
  protection?: SheetProtection | null;
}

export const selectionAt = (cell: Cell): Selection => ({ anchor: cell, corner: cell });

/** Un área como si se hubiera elegido desde su primera celda. */
export const areaSelection = ({ top, left, bottom, right }: Area): Selection => ({
  anchor: { row: top, column: left },
  corner: { row: bottom, column: right },
});

/** Si son filas o columnas enteras. */
export const isWhole = ({ top, left, bottom, right }: Area): boolean =>
  (top === 1 && bottom === MOST_ROWS) || (left === 1 && right === MOST_COLUMNS);

/** El rango elegido, con las filas o columnas enteras hasta el final: la vista no ofrece todas. */
export function fullRange({ rows, columns }: Ground, { whole }: Selection, range: Area): Area {
  const { top, left, bottom, right } = range;
  return {
    ...range,
    bottom: whole && top === 1 && bottom === rows.count ? MOST_ROWS : bottom,
    right: whole && left === 1 && right === columns.count ? MOST_COLUMNS : right,
  };
}

/** La hoja con las filas y columnas que hagan falta para mostrar lo elegido. */
export function reaching(ground: Ground, { anchor, corner, whole }: Selection): Ground {
  // Una columna entera llega hasta el final: no obliga a ofrecer todas las filas.
  const isEnd = (last: number, most: number) => whole === true && last === most;
  const row = isEnd(corner.row, MOST_ROWS) ? anchor.row : Math.max(anchor.row, corner.row);
  const column = isEnd(corner.column, MOST_COLUMNS)
    ? anchor.column
    : Math.max(anchor.column, corner.column);
  const rows = ground.rows.reaching(row, MOST_ROWS);
  const columns = ground.columns.reaching(column, MOST_COLUMNS);
  const isSame = rows === ground.rows && columns === ground.columns;
  return isSame ? ground : { ...ground, rows, columns };
}

/** Lo elegido, sin pasar de lo que ofrece la hoja. */
export function within({ rows, columns }: Ground, selection: Selection): Selection {
  const { corner } = selection;
  if (corner.row <= rows.count && corner.column <= columns.count) {
    return selection;
  }
  const [row, column] = [Math.min(corner.row, rows.count), Math.min(corner.column, columns.count)];
  return { ...selection, corner: { row, column } };
}

/** La combinada que tapa la celda, o ella sola. */
export function areaAt(merged: Area[], { row, column }: Cell): Area {
  const found = merged.find(
    ({ top, left, bottom, right }) =>
      top <= row && row <= bottom && left <= column && column <= right,
  );
  return found ?? { top: row, left: column, bottom: row, right: column };
}

/** Donde se escribe: en una combinada, su primera celda. */
export function activeCell(merged: Area[], selection: Selection): Cell {
  const { top, left } = areaAt(merged, selection.active ?? selection.anchor);
  return { row: top, column: left };
}

/** El rango elegido. Como en Excel, crece hasta no cortar ninguna combinada. */
export function rangeOf(merged: Area[], { anchor, corner, whole }: Selection): Area {
  let range = {
    top: Math.min(anchor.row, corner.row),
    left: Math.min(anchor.column, corner.column),
    bottom: Math.max(anchor.row, corner.row),
    right: Math.max(anchor.column, corner.column),
  };
  for (let grew = !whole; grew;) {
    grew = false;
    for (const area of merged) {
      const next = union(range, area);
      if (overlaps(range, area) && !same(next, range)) {
        range = next;
        grew = true;
      }
    }
  }
  return range;
}

/** La celda a tantos pasos. Salta lo oculto y sale entera de una combinada. */
export function moved(ground: Ground, from: Cell, down: number, right: number): Cell {
  const area = areaAt(ground.merged, from);
  return {
    row: step(ground.rows, from.row, area.top, area.bottom, down),
    column: step(ground.columns, from.column, area.left, area.right, right),
  };
}

/** Lo que mueve una tecla: unos pasos, o al principio de la fila o de la hoja. */
export type Movement =
  /** extend lleva el rango en vez de mover la celda activa. */
  | { do: "move"; down: number; right: number; extend: boolean }
  /** Ctrl con una flecha: hasta el borde de los datos. */
  | { do: "jump"; down: number; right: number; extend: boolean }
  | { do: "home"; extend: boolean; toTop: boolean };

/** Lo elegido tras moverse. El borde de un salto lo dice el Python: ahí se usa reached. */
export function movedBy(
  ground: Ground,
  now: Selection,
  by: Exclude<Movement, { do: "jump" }>,
): Selection {
  const active = activeCell(ground.merged, now);
  if (by.do === "home") {
    return reached(now, { row: by.toTop ? 1 : active.row, column: 1 }, by.extend);
  }
  const from = by.extend ? now.corner : active;
  return reached(now, moved(ground, from, by.down, by.right), by.extend);
}

/** Lo elegido al llegar a una celda; con extend, el rango que ya había, hasta ella. */
export const reached = (now: Selection, cell: Cell, extend: boolean): Selection =>
  extend ? { anchor: now.anchor, corner: cell } : selectionAt(cell);

/** Ctrl+Espacio y Mayús+Espacio: las columnas o las filas enteras de lo elegido. */
export function widened(merged: Area[], now: Selection, byColumns: boolean): Selection {
  const { top, left, bottom, right } = rangeOf(merged, now);
  return byColumns
    ? { anchor: { row: 1, column: left }, corner: { row: MOST_ROWS, column: right }, whole: true }
    : {
        anchor: { row: top, column: 1 },
        corner: { row: bottom, column: MOST_COLUMNS },
        whole: true,
      };
}

function step(axis: Axis, from: number, first: number, last: number, by: number): number {
  if (by === 0) {
    return from;
  }
  const toward = Math.sign(by);
  let index = Math.min(Math.max((by < 0 ? first : last) + by, 1), axis.count);
  while (index >= 1 && index <= axis.count && axis.size(index) === 0) {
    index += toward;
  }
  // Si hasta el borde todo está oculto, se queda donde estaba.
  return index < 1 || index > axis.count ? from : index;
}

/** Lo que se elige con un clic; con extend, hasta dónde llega el rango que ya había. */
export function pointed(ground: Ground, now: Selection, hit: Hit, extend: boolean): Selection {
  const { rows, columns } = ground;
  const first = { row: hit.row ?? 1, column: hit.column ?? 1 };
  if (hit.row === null || hit.column === null) {
    const corner = { row: hit.row ?? rows.count, column: hit.column ?? columns.count };
    return { anchor: extend ? now.anchor : first, corner, whole: true };
  }
  return extend ? { anchor: now.anchor, corner: first } : selectionAt(first);
}

/**
 * Las filas o columnas de las que habla un clic en su encabezado: todas las elegidas si cae en
 * una de ellas, o solo esa. null si no fue en un encabezado.
 */
export function linesAt(ground: Ground, selection: Selection, hit: Hit): Lines | null {
  const by_columns = hit.row === null;
  const line = by_columns ? hit.column : hit.row;
  if (line === null || (!by_columns && hit.column !== null)) {
    return null;
  }
  const { top, left, bottom, right } = rangeOf([], selection);
  const [first, last] = by_columns ? [left, right] : [top, bottom];
  // Lo que tiene que abarcar en el otro sentido para que sean enteras.
  const [start, end, most] = by_columns
    ? [top, bottom, ground.rows.count]
    : [left, right, ground.columns.count];
  const isWhole = selection.whole === true && start === 1 && end >= most;
  // Con toda la hoja elegida no se sabe si son filas o columnas: cuenta solo la del clic.
  const isAll = first === 1 && last >= (by_columns ? ground.columns.count : ground.rows.count);
  return isWhole && !isAll && first <= line && line <= last
    ? { first, count: last - first + 1, by_columns }
    : { first: line, count: 1, by_columns };
}

export const same = (one: Area, other: Area) =>
  one.top === other.top &&
  one.left === other.left &&
  one.bottom === other.bottom &&
  one.right === other.right;

const union = (one: Area, other: Area): Area => ({
  top: Math.min(one.top, other.top),
  left: Math.min(one.left, other.left),
  bottom: Math.max(one.bottom, other.bottom),
  right: Math.max(one.right, other.right),
});

export function overlaps(one: Area, other: Area): boolean {
  return (
    one.top <= other.bottom &&
    one.bottom >= other.top &&
    one.left <= other.right &&
    one.right >= other.left
  );
}
