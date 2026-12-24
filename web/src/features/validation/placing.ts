// Dónde va lo que acompaña a una celda: la flecha, la lista y el mensaje. Sin React.
import type { Area } from "../../api/types";
import { areaOf, boxOf, HEAD_HEIGHT, HEAD_WIDTH, panesOf, type View } from "../workbook/panes";

export interface Place {
  left: number;
  top: number;
  width: number;
  height: number;
}

/** La celda en la pantalla, y hasta dónde llega lo que se ve de la hoja. */
export interface Around {
  cell: Place;
  room: { right: number; bottom: number };
}

/** null si no se ve la esquina de abajo de la celda, que es donde va la flecha. */
export function aroundCell(view: View, area: Area): Around | null {
  const pane = panesOf(view).find((item) => {
    const seen = areaOf(item);
    const { bottom, right } = area;
    return seen.top <= bottom && bottom <= seen.bottom && seen.left <= right && right <= seen.right;
  });
  return pane === undefined
    ? null
    : { cell: boxOf(view, pane, area), room: { right: view.width, bottom: view.height } };
}

/** El ancho de la flecha. */
export const ARROW = 18;

/** Al lado de la celda, abajo; en el borde de la hoja, dentro de ella. */
export function arrowPlace({ cell, room }: Around): Place {
  const end = cell.left + cell.width;
  const size = Math.min(ARROW, Math.max(cell.height, 12));
  const left = Math.min(end, room.right - ARROW);
  return { left, top: cell.top + cell.height - size, width: ARROW, height: size };
}

/**
 * Una caja debajo de la celda, a gap píxeles y corrida shift hacia la derecha. Si no cabe, va
 * encima; y nunca se sale por los lados.
 */
export function boxPlace(
  { cell, room }: Around,
  size: { width: number; height: number },
  { shift, gap }: { shift: number; gap: number },
): { left: number; top: number } {
  const below = cell.top + cell.height + gap;
  const above = cell.top - gap - size.height;
  const isBelow = below + size.height <= room.bottom || above < HEAD_HEIGHT;
  return {
    left: Math.max(Math.min(cell.left + shift, room.right - size.width), HEAD_WIDTH),
    top: isBelow ? below : above,
  };
}
