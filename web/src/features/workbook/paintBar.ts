// La barra de datos de una celda, con las medidas de Excel (tests/fixtures/excel_rules.json).
import type { BarView } from "../../api/types";
import type { Box } from "./paintText";

// Lo que la barra deja libre: un píxel a cada lado y uno más abajo, además de la cuadrícula.
const GAP = 1;
const GRID = 1;
const AXIS_DASH = [3, 1];
/** Hasta dónde se aclara un degradado: 1 es blanco. */
const LIGHTEST = 0.85;

/** Píxeles desde el borde de la celda. to es el primero que ya no es de la barra. */
export interface BarPixels {
  from: number;
  to: number;
  axis: number | null;
}

export function barPixels(bar: BarView, width: number): BarPixels {
  const room = Math.max(width - 2 * GAP - GRID, 0);
  // La línea del 0 ocupa su propio píxel.
  const line = bar.axis === null ? 0 : 1;
  const zero = Math.round((room - line) * bar.origin);
  const length = Math.round((bar.backwards ? zero : room - line - zero) * bar.share);
  const start = bar.backwards ? zero - length : zero + line;
  const [from, to] = bar.right_to_left
    ? [room - start - length, room - start]
    : [start, start + length];
  const axis = line === 0 ? null : bar.right_to_left ? room - zero - 1 : zero;
  return { from: from + GAP, to: to + GAP, axis: axis === null ? null : axis + GAP };
}

export function paintBar(pen: CanvasRenderingContext2D, bar: BarView, box: Box): void {
  const { from, to, axis } = barPixels(bar, box.width);
  const [left, top, width] = [box.left + from, box.top + GAP, to - from];
  const height = box.height - 3 * GAP - GRID;
  if (width > 0 && height > 0) {
    pen.fillStyle = bar.gradient ? fading(pen, bar, left, width) : bar.color;
    pen.fillRect(left, top, width, height);
    if (bar.border !== null) {
      pen.strokeStyle = bar.border;
      pen.lineWidth = 1;
      pen.strokeRect(left + 0.5, top + 0.5, width - 1, height - 1);
    }
  }
  if (bar.axis !== null && axis !== null) {
    pen.strokeStyle = bar.axis;
    pen.lineWidth = 1;
    pen.setLineDash(AXIS_DASH);
    pen.beginPath();
    pen.moveTo(box.left + axis + 0.5, box.top);
    pen.lineTo(box.left + axis + 0.5, box.top + box.height - GRID);
    pen.stroke();
    pen.setLineDash([]);
  }
}

/** Del color, junto al 0, a casi blanco en la punta. */
function fading(
  pen: CanvasRenderingContext2D,
  bar: BarView,
  left: number,
  width: number,
): CanvasGradient {
  const [start, end] =
    bar.backwards === bar.right_to_left ? [left, left + width] : [left + width, left];
  const gradient = pen.createLinearGradient(start, 0, end, 0);
  gradient.addColorStop(0, bar.color);
  gradient.addColorStop(1, lighter(bar.color, LIGHTEST));
  return gradient;
}

/** El color #rrggbb con esa parte de blanco. */
export function lighter(color: string, share: number): string {
  const parts = [1, 3, 5].map((at) => parseInt(color.slice(at, at + 2), 16));
  const mixed = parts.map((part) => Math.round(part + (255 - part) * share));
  return `#${mixed.map((part) => part.toString(16).padStart(2, "0")).join("")}`;
}
