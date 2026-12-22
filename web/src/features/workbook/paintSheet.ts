// Dibuja en el canvas la parte de la hoja que se ve.
import type { Area } from "../../api/types";
import { columnLetters } from "../../shared/references";
import type { Axis } from "./axis";
import type { CellStore } from "./cellStore";

export const HEAD_WIDTH = 48;
export const HEAD_HEIGHT = 22;
const CELL_FONT = '14.667px Carlito, Calibri, "Liberation Sans", sans-serif';
const HEAD_FONT = '12px "Ubuntu Sans", system-ui, sans-serif';
const TEXT_MARGIN = 3;
// La hoja es blanca también en el tema oscuro: los colores del libro se ven como en Excel.
const PAPER = "#ffffff";
const INK = "#000000";
const GRID_LINE = "#e1e3e5";

export interface Scene {
  rows: Axis;
  columns: Axis;
  store: CellStore;
  scrollTop: number;
  scrollLeft: number;
  width: number;
  height: number;
}

/** Filas y columnas que caben en la vista. */
export function visibleArea(scene: Scene): Area {
  const { rows, columns, scrollTop, scrollLeft } = scene;
  return {
    top: rows.at(scrollTop),
    left: columns.at(scrollLeft),
    bottom: rows.at(scrollTop + scene.height - HEAD_HEIGHT),
    right: columns.at(scrollLeft + scene.width - HEAD_WIDTH),
  };
}

export function paintSheet(canvas: HTMLCanvasElement, scene: Scene, area: Area): void {
  const pen = canvas.getContext("2d");
  if (pen === null) {
    return;
  }
  const { width, height } = scene;
  const scale = window.devicePixelRatio;
  const [realWidth, realHeight] = [Math.round(width * scale), Math.round(height * scale)];
  // Cambiar el tamaño borra el canvas y cuesta: solo si de verdad cambió.
  if (canvas.width !== realWidth || canvas.height !== realHeight) {
    canvas.width = realWidth;
    canvas.height = realHeight;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
  }
  pen.setTransform(scale, 0, 0, scale, 0, 0);
  pen.textBaseline = "middle";
  pen.lineWidth = 1;
  pen.fillStyle = PAPER;
  pen.fillRect(0, 0, width, height);
  const spots = { rows: rowSpots(scene, area), columns: columnSpots(scene, area) };
  paintLines(pen, scene, spots);
  paintCells(pen, scene, spots);
  paintHeaders(pen, spots);
}

interface Spot {
  index: number;
  start: number;
  size: number;
}

interface Spots {
  rows: Spot[];
  columns: Spot[];
}

const rowSpots = ({ rows, scrollTop }: Scene, area: Area) =>
  spotsOf(rows, area.top, area.bottom, HEAD_HEIGHT - scrollTop);
const columnSpots = ({ columns, scrollLeft }: Scene, area: Area) =>
  spotsOf(columns, area.left, area.right, HEAD_WIDTH - scrollLeft);

function spotsOf(axis: Axis, first: number, last: number, shift: number): Spot[] {
  const spots: Spot[] = [];
  let start = axis.start(first) + shift;
  for (let index = first; index <= last; index += 1) {
    const size = axis.size(index);
    if (size > 0) {
      spots.push({ index, start, size });
      start += size;
    }
  }
  return spots;
}

function paintLines(pen: CanvasRenderingContext2D, scene: Scene, spots: Spots): void {
  pen.strokeStyle = GRID_LINE;
  pen.beginPath();
  // El medio píxel deja la línea nítida.
  for (const { start, size } of spots.columns) {
    pen.moveTo(start + size - 0.5, 0);
    pen.lineTo(start + size - 0.5, scene.height);
  }
  for (const { start, size } of spots.rows) {
    pen.moveTo(0, start + size - 0.5);
    pen.lineTo(scene.width, start + size - 0.5);
  }
  pen.stroke();
}

function paintCells(pen: CanvasRenderingContext2D, scene: Scene, spots: Spots): void {
  pen.font = CELL_FONT;
  pen.fillStyle = INK;
  for (const row of spots.rows) {
    for (const column of spots.columns) {
      const cell = scene.store.get(row.index, column.index);
      if (cell === undefined) {
        continue;
      }
      pen.save();
      pen.beginPath();
      pen.rect(column.start, row.start, column.size - 1, row.size - 1);
      pen.clip();
      const middle = row.start + row.size / 2;
      // Como Excel sin alineación propia: números a la derecha; lógicos y errores al centro.
      if (cell.kind === "number") {
        pen.textAlign = "right";
        pen.fillText(cell.text, column.start + column.size - TEXT_MARGIN, middle);
      } else if (cell.kind === "text") {
        pen.textAlign = "left";
        pen.fillText(cell.text, column.start + TEXT_MARGIN, middle);
      } else {
        pen.textAlign = "center";
        pen.fillText(cell.text, column.start + column.size / 2, middle);
      }
      pen.restore();
    }
  }
}

function paintHeaders(pen: CanvasRenderingContext2D, spots: Spots): void {
  const theme = getComputedStyle(document.documentElement);
  const colors = {
    fill: theme.getPropertyValue("--color-background"),
    line: theme.getPropertyValue("--color-border"),
    text: theme.getPropertyValue("--color-text-muted"),
  };
  pen.font = HEAD_FONT;
  pen.textAlign = "center";
  const box = (left: number, top: number, width: number, height: number, text: string) => {
    pen.fillStyle = colors.fill;
    pen.fillRect(left, top, width, height);
    pen.strokeStyle = colors.line;
    pen.strokeRect(left - 0.5, top - 0.5, width, height);
    pen.fillStyle = colors.text;
    pen.fillText(text, left + width / 2, top + height / 2 + 0.5);
  };
  for (const { index, start, size } of spots.rows) {
    box(0, start, HEAD_WIDTH, size, String(index));
  }
  for (const { index, start, size } of spots.columns) {
    box(start, 0, size, HEAD_HEIGHT, columnLetters(index));
  }
  box(0, 0, HEAD_WIDTH, HEAD_HEIGHT, "");
}
