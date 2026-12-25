// Los colores de lo que cambió, en un canvas encima de la hoja.
import type { ChangeKind } from "../../api/comparing";
import type { Area } from "../../api/types";
import { clipped, fitCanvas } from "../workbook/paintSheet";
import { areaOf, boxOf, panesOf, type View } from "../workbook/panes";
import { KINDS } from "./changes";

export interface Tint {
  kind: ChangeKind;
  area: Area;
}

// Deja leer lo que hay debajo.
const FILL_ALPHA = 0.24;
const EDGE_ALPHA = 0.9;

export function paintChanges(canvas: HTMLCanvasElement, view: View, tints: Tint[]): void {
  const pen = canvas.getContext("2d");
  if (pen === null) {
    return;
  }
  fitCanvas(canvas, pen, view.width, view.height);
  pen.clearRect(0, 0, view.width, view.height);
  for (const pane of panesOf(view)) {
    const seen = areaOf(pane);
    clipped(pen, pane.columns, pane.rows, () => {
      for (const { kind, area } of tints) {
        const part = {
          top: Math.max(area.top, seen.top),
          left: Math.max(area.left, seen.left),
          bottom: Math.min(area.bottom, seen.bottom),
          right: Math.min(area.right, seen.right),
        };
        if (part.top > part.bottom || part.left > part.right) {
          continue;
        }
        const { left, top, width, height } = boxOf(view, pane, part);
        pen.fillStyle = pen.strokeStyle = KINDS[kind].color;
        pen.globalAlpha = FILL_ALPHA;
        pen.fillRect(left, top, width - 1, height - 1);
        pen.globalAlpha = EDGE_ALPHA;
        pen.strokeRect(left + 0.5, top + 0.5, width - 2, height - 2);
      }
      pen.globalAlpha = 1;
    });
  }
}
