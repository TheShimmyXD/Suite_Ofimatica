// Dónde van las flechas de los filtros y lo que se despliega de ellas. Sin React.
import type { FilterView } from "../../api/lists";
import type { Area } from "../../api/types";
import { panesOf, type Pane, type View } from "../workbook/panes";

/** Una flecha en la pantalla, contada desde la esquina de la hoja. */
export interface ArrowSpot {
  area: Area;
  column: number;
  isFiltering: boolean;
  left: number;
  top: number;
  size: number;
}

// Medida en Excel: 16 píxeles, a uno del borde de la celda.
const ARROW = 16;
const GAP = 1;
/** En una celda más pequeña ya no se podría pulsar. */
const SMALLEST = 6;

/** Las flechas que se ven enteras: van abajo a la derecha de la primera fila de cada lista. */
export function arrowsIn(view: View, filters: FilterView[]): ArrowSpot[] {
  return panesOf(view).flatMap((pane) => filters.flatMap((filter) => arrowsOf(pane, filter)));
}

function arrowsOf({ rows, columns }: Pane, { area, filtering }: FilterView): ArrowSpot[] {
  const row = rows.spots.find(({ index }) => index === area.top);
  if (row === undefined) {
    return [];
  }
  return columns.spots
    .filter(({ index }) => area.left <= index && index <= area.right)
    .map(({ index: column, start, size: width }) => {
      const size = Math.min(ARROW, width - 2 * GAP, row.size - 2 * GAP);
      const left = start + width - GAP - size;
      const top = row.start + row.size - GAP - size;
      return { area, column, isFiltering: filtering.includes(column), left, top, size };
    })
    .filter(({ left, top, size }) => {
      const isAcross = columns.from <= left && left + size <= columns.to;
      return size >= SMALLEST && isAcross && rows.from <= top && top + size <= rows.to;
    });
}

interface Size {
  width: number;
  height: number;
}

type Edges = Pick<DOMRect, "left" | "right" | "top" | "bottom">;

const within = (start: number, size: number, room: number) =>
  Math.max(Math.min(start, room - size), 0);

/** El menú sale debajo de su flecha y termina donde ella; cerca de un borde se corre. */
export function menuPlace(arrow: Edges, menu: Size, room: Size): { left: number; top: number } {
  return {
    left: within(arrow.right - menu.width, menu.width, room.width),
    top: within(arrow.bottom, menu.height, room.height),
  };
}

/** Lo que se despliega de un renglón del menú: a su derecha o, si no cabe, a su izquierda. */
export function sidePlace(line: Edges, menu: Size, room: Size): { left: number; top: number } {
  const isRight = line.right + menu.width <= room.width;
  return {
    left: isRight ? line.right : Math.max(line.left - menu.width, 0),
    top: within(line.top, menu.height, room.height),
  };
}
