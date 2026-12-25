// Qué celdas de una hoja protegida se pueden editar y a cuál lleva cada tecla. Sin React.
// Medido en Excel: "teclas" y "mover" de tests/fixtures/excel_protection.json.
import type { Area } from "../../api/types";
import {
  activeCell,
  areaAt,
  moved,
  movedBy,
  overlaps,
  selectionAt,
  type Cell,
  type Ground,
  type Movement,
  type Selection,
} from "../workbook/selection";

/** Fila por fila o columna por columna, y hacia dónde. */
interface Way {
  byColumns: boolean;
  backwards: boolean;
}

/** Un rectángulo visto como se recorre: por líneas y, en cada una, de start a end. */
interface Span {
  first: number;
  last: number;
  start: number;
  end: number;
}

const only = ({ row, column }: Cell): Area => ({
  top: row,
  left: column,
  bottom: row,
  right: column,
});

/** Si todas esas celdas son libres. free no repite ninguna. */
export function covers(free: Area[], area: Area): boolean {
  const at = free.findIndex((one) => overlaps(one, area));
  if (at < 0) {
    return false;
  }
  const [one, rest] = [free[at], free.slice(at + 1)];
  const top = Math.max(one.top, area.top);
  const bottom = Math.min(one.bottom, area.bottom);
  // Lo que queda del área arriba, abajo y a los lados de ese rectángulo.
  return [
    { ...area, bottom: one.top - 1 },
    { ...area, top: one.bottom + 1 },
    { top, bottom, left: area.left, right: one.left - 1 },
    { top, bottom, left: one.right + 1, right: area.right },
  ].every((left) => left.top > left.bottom || left.left > left.right || covers(rest, left));
}

/** Por qué no se puede editar ahí; null si se puede. */
export function whyLocked({ protection }: Ground, area: Area | Cell): string | null {
  const asked = "row" in area ? only(area) : area;
  return protection && !covers(protection.free, asked) ? protection.why : null;
}

/** Si la hoja deja elegir eso. */
export function canSelect({ protection }: Ground, { anchor, corner }: Selection): boolean {
  if (!protection || protection.selects_locked) {
    return true;
  }
  const area = {
    top: Math.min(anchor.row, corner.row),
    left: Math.min(anchor.column, corner.column),
    bottom: Math.max(anchor.row, corner.row),
    right: Math.max(anchor.column, corner.column),
  };
  return protection.selects_free && covers(protection.free, area);
}

/** La celda libre que sigue; al terminar la hoja, desde el comienzo. null si no hay ninguna. */
export function nextFree(ground: Ground, free: Area[], from: Cell, way: Way): Cell | null {
  const { byColumns, backwards } = way;
  const spans = free.map(({ top, left, bottom, right }): Span => {
    const [first, last, start, end] = byColumns
      ? [left, right, top, bottom]
      : [top, bottom, left, right];
    return backwards
      ? { first: -last, last: -first, start: -end, end: -start }
      : { first, last, start, end };
  });
  const cellAt = (line: number, place: number): Cell => {
    const [on, at] = [Math.abs(line), Math.abs(place)];
    return byColumns ? { row: at, column: on } : { row: on, column: at };
  };
  const sign = backwards ? -1 : 1;
  const [ownLine, ownPlace] = byColumns ? [from.column, from.row] : [from.row, from.column];
  const own: [number, number] = [ownLine * sign, ownPlace * sign];
  const [lines, places] = byColumns ? [ground.columns, ground.rows] : [ground.rows, ground.columns];
  let now = own;
  let isWrapped = false;
  for (;;) {
    const found = following(spans, ...now);
    if (found === null) {
      if (isWrapped) {
        return null;
      }
      isWrapped = true;
      now = [-Infinity, -Infinity];
      continue;
    }
    const [line, place] = found;
    if (isWrapped && (line > own[0] || (line === own[0] && place > own[1]))) {
      return null;
    }
    if (lines.size(Math.abs(line)) === 0) {
      // Toda la línea está oculta.
      now = [line, Infinity];
      continue;
    }
    const cell = cellAt(line, place);
    const { top, left } = areaAt(ground.merged, cell);
    // De una combinada solo cuenta la primera.
    if (top === cell.row && left === cell.column && places.size(Math.abs(place)) > 0) {
      return cell;
    }
    now = found;
  }
}

/** Lo primero que hay después de esa posición. */
function following(spans: Span[], line: number, place: number): [number, number] | null {
  const here = startOf(spans, line, place);
  if (here !== Infinity) {
    return [line, here];
  }
  const next = lowest(spans, ({ first, last }) => (last > line ? Math.max(first, line + 1) : null));
  return next === Infinity ? null : [next, startOf(spans, next, -Infinity)];
}

const startOf = (spans: Span[], line: number, place: number): number =>
  lowest(spans, ({ first, last, start, end }) =>
    first <= line && line <= last && end > place ? Math.max(start, place + 1) : null,
  );

/** La menor de esas posiciones; Infinity si ninguna cuenta. */
function lowest(spans: Span[], read: (span: Span) => number | null): number {
  let least = Infinity;
  for (const span of spans) {
    least = Math.min(least, read(span) ?? Infinity);
  }
  return least;
}

/** La celda a tantos pasos. Donde no se eligen las bloqueadas, busca una libre en ese sentido. */
export function steppedCell(ground: Ground, from: Cell, down: number, right: number): Cell {
  const next = moved(ground, from, down, right);
  const { protection } = ground;
  if (!protection || protection.selects_locked) {
    return next;
  }
  const isPage = Math.abs(down + right) > 1;
  if (isPage && whyLocked(ground, next) === null) {
    return next;
  }
  const way = { byColumns: down !== 0, backwards: down + right < 0 };
  return nextFree(ground, protection.free, isPage ? next : from, way) ?? from;
}

/** A dónde lleva Tab: en una hoja protegida, siempre a una celda libre. */
export function tabbedCell(ground: Ground, from: Cell, right: number): Cell {
  const { protection } = ground;
  if (!protection) {
    return moved(ground, from, 0, right);
  }
  const way = { byColumns: false, backwards: right < 0 };
  return nextFree(ground, protection.free, from, way) ?? from;
}

/** Lo elegido tras una flecha, Inicio o una página, si la hoja lo deja; si no, lo que había. */
export function steppedBy(
  ground: Ground,
  now: Selection,
  by: Exclude<Movement, { do: "jump" }>,
): Selection {
  const next = movedBy(ground, now, by);
  const { protection } = ground;
  if (!protection || protection.selects_locked) {
    return next;
  }
  if (!protection.selects_free) {
    return now;
  }
  if (by.extend || by.do === "home") {
    if (canSelect(ground, next)) {
      return next;
    }
    // Inicio sigue hacia atrás desde la primera columna; Ctrl+Inicio se queda.
    const isHome = by.do === "home" && !by.extend && !by.toTop;
    const way = { byColumns: false, backwards: true };
    const found = isHome ? nextFree(ground, protection.free, next.anchor, way) : null;
    return found ? selectionAt(found) : now;
  }
  return selectionAt(steppedCell(ground, activeCell(ground.merged, now), by.down, by.right));
}
