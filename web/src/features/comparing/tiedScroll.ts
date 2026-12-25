// Las dos hojas se desplazan juntas: arriba a la izquierda queda la misma celda en las dos.
import type { Run } from "../../api/comparing";
import type { Axis } from "../workbook/axis";
import { scrollToShow } from "../workbook/panes";
import { lineAcross, type Side } from "./changes";

/** Un eje de una de las dos hojas; frozen son sus líneas fijas. */
export interface Rail {
  axis: Axis;
  frozen: number;
}

const edgeOf = ({ axis, frozen }: Rail) =>
  frozen > 0 ? axis.start(frozen) + axis.size(frozen) : 0;

/** El desplazamiento de la otra hoja cuando la de from está en scroll. */
export function scrollAcross(
  rails: Record<Side, Rail>,
  runs: Run[],
  from: Side,
  to: Side,
  scroll: number,
): number {
  if (scroll <= 0) {
    return 0;
  }
  const { axis } = rails[from];
  const pixel = scroll + edgeOf(rails[from]);
  const first = axis.at(pixel);
  const part = (pixel - axis.start(first)) / (axis.size(first) || 1);
  const { line, isExact } = lineAcross(runs, first, from);
  const start = rails[to].axis.start(line);
  const more = isExact ? Math.round(part * rails[to].axis.size(line)) : 0;
  return Math.max(start + more - edgeOf(rails[to]), 0);
}

/** Con el que se ve esa línea. Si ya se ve no cambia; si no, la deja a media pantalla. */
export function scrollToCenter({ axis, frozen }: Rail, line: number, scroll: number, room: number) {
  const nearest = scrollToShow(axis, frozen, line, scroll, room);
  if (nearest === scroll) {
    return scroll;
  }
  const edge = edgeOf({ axis, frozen });
  return Math.max(axis.start(line) - edge - Math.round((room - edge - axis.size(line)) / 2), 0);
}
