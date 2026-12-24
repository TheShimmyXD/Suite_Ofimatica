// Lo elegido, en un canvas aparte: moverlo no obliga a pintar la hoja otra vez.
import type { Area } from "../../api/types";
import { HANDLE_SIZE, type Point } from "../clipboard/filling";
import { clipped, fitCanvas } from "./paintSheet";
import { boxOf, HEAD_HEIGHT, HEAD_WIDTH, type Pane, type View } from "./panes";
import { same } from "./selection";

// Sobre la hoja, que es blanca en los dos temas.
const EDGE = "#1e6b45";
const TINT = "rgba(30, 107, 69, 0.12)";
const CLEARED = "rgba(0, 0, 0, 0.25)";
const PAPER = "#ffffff";
const EDGE_WIDTH = 2;
const DASHES = [5, 3];

interface Marks {
  range: Area;
  active: Area;
  /** Las áreas con el borde punteado: la que señala una fórmula, la copiada y la que se rellena. */
  dashed: (Area | null)[];
  /** Lo que se va a borrar: se ve gris, como en Excel. */
  cleared: Area | null;
  /** El centro del controlador de relleno. */
  handle: Point | null;
}

export function paintSelection(
  canvas: HTMLCanvasElement,
  view: View,
  panes: Pane[],
  { range, active, dashed, cleared, handle }: Marks,
): void {
  const pen = canvas.getContext("2d");
  if (pen === null) {
    return;
  }
  fitCanvas(canvas, pen, view.width, view.height);
  pen.clearRect(0, 0, view.width, view.height);
  for (const pane of panes) {
    clipped(pen, pane.columns, pane.rows, () => {
      const box = boxOf(view, pane, range);
      const hole = boxOf(view, pane, active);
      const across = { from: box.left, to: box.left + box.width - 1 };
      const down = { from: box.top, to: box.top + box.height - 1 };
      // Todo el rango menos la celda activa, que si es combinada puede salirse de una columna.
      clipped(pen, across, down, () => {
        pen.fillStyle = TINT;
        pen.beginPath();
        pen.rect(box.left, box.top, box.width, box.height);
        pen.rect(hole.left, hole.top, hole.width - 1, hole.height - 1);
        pen.fill("evenodd");
      });
      if (cleared !== null) {
        const { left, top, width, height } = boxOf(view, pane, cleared);
        pen.fillStyle = CLEARED;
        pen.fillRect(left, top, width - 1, height - 1);
      }
      pen.strokeStyle = EDGE;
      pen.lineWidth = EDGE_WIDTH;
      pen.strokeRect(box.left, box.top, box.width - 1, box.height - 1);
      pen.setLineDash(DASHES);
      for (const area of dashed) {
        if (area !== null) {
          const { left, top, width, height } = boxOf(view, pane, area);
          if (same(area, range)) {
            // Sobre el borde de lo elegido, los trazos no se verían.
            pen.strokeStyle = PAPER;
          }
          pen.strokeRect(left, top, width - 1, height - 1);
          pen.strokeStyle = EDGE;
        }
      }
    });
  }
  if (handle !== null) {
    // Con un filo blanco, como en Excel: así se distingue del borde.
    const half = HANDLE_SIZE / 2;
    pen.fillStyle = PAPER;
    pen.fillRect(handle.x - half - 1, handle.y - half - 1, HANDLE_SIZE + 2, HANDLE_SIZE + 2);
    pen.fillStyle = EDGE;
    pen.fillRect(handle.x - half, handle.y - half, HANDLE_SIZE, HANDLE_SIZE);
  }
  paintHeads(pen, view, panes, range);
}

/** Marca en los encabezados las filas y columnas elegidas. */
function paintHeads(pen: CanvasRenderingContext2D, view: View, panes: Pane[], range: Area): void {
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--color-accent");
  pen.fillStyle = accent;
  const mark = (left: number, top: number, width: number, height: number) => {
    pen.globalAlpha = 0.18;
    pen.fillRect(left, top, width, height);
    pen.globalAlpha = 1;
  };
  for (const pane of panes) {
    const { left, top, width, height } = boxOf(view, pane, range);
    if (pane.columns === panes[0].columns) {
      clipped(pen, { from: 0, to: HEAD_WIDTH }, pane.rows, () => {
        mark(0, top, HEAD_WIDTH - 1, height);
        pen.fillRect(HEAD_WIDTH - EDGE_WIDTH, top, EDGE_WIDTH, height);
      });
    }
    if (pane.rows === panes[0].rows) {
      clipped(pen, pane.columns, { from: 0, to: HEAD_HEIGHT }, () => {
        mark(left, 0, width, HEAD_HEIGHT - 1);
        pen.fillRect(left, HEAD_HEIGHT - EDGE_WIDTH, width, EDGE_WIDTH);
      });
    }
  }
}
