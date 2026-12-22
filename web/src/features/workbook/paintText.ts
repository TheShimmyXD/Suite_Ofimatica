// El texto de una celda: letra, alineación, líneas y lo que se sale hacia las vecinas vacías.
import type { CellView, StyleView } from "../../api/types";
import { wrapText, type Line } from "./textLayout";

const TEXT_MARGIN = 3;
const INK = "#000000";

/** El rectángulo de una celda, en píxeles de la pantalla. */
export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

type Side = "left" | "center" | "right" | "justify";

/** Cuántos píxeles libres hay a cada lado de la celda, hasta los que se piden. */
export type FreeSpace = (side: "left" | "right", wanted: number) => number;

export function fontOf(style: StyleView, scale = 1): string {
  const look = `${style.italic ? "italic " : ""}${style.bold ? "bold " : ""}`;
  // Carlito tiene las medidas de Calibri y va con la suite.
  const family = style.family === "Calibri" ? "" : `"${style.family.replaceAll('"', "")}", `;
  return `${look}${style.size * scale}px ${family}Carlito, "Liberation Sans", sans-serif`;
}

/** Sin alineación propia: números a la derecha; lógicos y errores al centro. */
export function sideOf(cell: CellView, style: StyleView): Side {
  switch (style.horizontal) {
    case "left":
    case "right":
    case "center":
    case "justify":
      return style.horizontal;
    case "centerContinuous":
    case "distributed":
      return "center";
    case "fill":
      return "left";
  }
  if (cell.kind === "number") {
    return "right";
  }
  return cell.kind === "text" ? "left" : "center";
}

// Partir en líneas mide cada palabra: se guarda mientras la celda y su ancho no cambien.
const wrapped = new WeakMap<CellView, { width: number; lines: Line[] }>();

export function paintText(
  pen: CanvasRenderingContext2D,
  cell: CellView,
  style: StyleView,
  box: Box,
  free: FreeSpace,
): void {
  if (cell.text === "") {
    return;
  }
  pen.save();
  pen.font = fontOf(style);
  pen.fillStyle = cell.color ?? style.color ?? INK;
  const room = box.width - 2 * TEXT_MARGIN + 1 - style.indent;
  if (cell.fill !== null) {
    clip(pen, box);
    paintFilled(pen, cell, style, box, cell.fill);
  } else if (cell.kind === "text" && (style.wrap || style.horizontal === "justify")) {
    clip(pen, box);
    paintLines(pen, linesOf(pen, cell, room), sideOf(cell, style), style, box, room);
  } else {
    // Sin ajuste, Excel no muestra los saltos de línea.
    const text = cell.text.replace(/[\r\n]+/g, "");
    const width = pen.measureText(text).width;
    const side = sideOf(cell, style);
    if (width > room && style.shrink) {
      pen.font = fontOf(style, Math.max(room, 1) / width);
      clip(pen, box);
    } else if (width > room && cell.kind === "text") {
      clip(pen, grown(box, side, width - room, free));
    } else {
      clip(pen, box);
    }
    // Un número ya viene a la medida de Excel, que redondea cada cifra: si aquí sale un poco
    // más ancho, se estrecha.
    const most = cell.kind === "text" ? undefined : Math.max(room, 1);
    paintLine(pen, { text, ends: true }, side, style, box, middleOf(style, box, 1, 0), room, most);
  }
  pen.restore();
}

function clip(pen: CanvasRenderingContext2D, box: Box): void {
  pen.beginPath();
  pen.rect(box.left, box.top, box.width - 1, box.height - 1);
  pen.clip();
}

/** La celda más lo que el texto ocupa de las vecinas vacías. */
function grown(box: Box, side: Side, extra: number, free: FreeSpace): Box {
  // Al centro se sale la mitad por cada lado.
  const wanted = side === "center" ? extra / 2 + TEXT_MARGIN : extra + TEXT_MARGIN;
  const left = side === "left" || side === "justify" ? 0 : free("left", wanted);
  const right = side === "right" ? 0 : free("right", wanted);
  return { ...box, left: box.left - left, width: box.width + left + right };
}

function linesOf(pen: CanvasRenderingContext2D, cell: CellView, width: number): Line[] {
  const known = wrapped.get(cell);
  if (known?.width === width) {
    return known.lines;
  }
  const lines = wrapText(cell.text, width, (text) => pen.measureText(text).width);
  wrapped.set(cell, { width, lines });
  return lines;
}

function paintLines(
  pen: CanvasRenderingContext2D,
  lines: Line[],
  side: Side,
  style: StyleView,
  box: Box,
  room: number,
): void {
  lines.forEach((line, index) => {
    const middle = middleOf(style, box, lines.length, index);
    if (middle + style.line > box.top && middle - style.line < box.top + box.height) {
      paintLine(pen, line, side, style, box, middle, room);
    }
  });
}

/** El centro de una de las líneas. Sin alineación propia, el texto va abajo. */
function middleOf(style: StyleView, box: Box, count: number, index: number): number {
  const spare = box.height - count * style.line;
  const top = { top: 0, justify: 0, center: spare / 2, distributed: spare / 2 }[
    style.vertical ?? "bottom"
  ];
  return box.top + (top ?? spare) + (index + 0.5) * style.line;
}

function paintLine(
  pen: CanvasRenderingContext2D,
  { text, ends }: Line,
  side: Side,
  style: StyleView,
  box: Box,
  middle: number,
  room: number,
  most?: number,
): void {
  const width = Math.min(pen.measureText(text).width, most ?? Infinity);
  const words = text.split(/\s+/);
  if (side === "justify" && !ends && words.length > 1) {
    paintSpread(pen, words, box.left + TEXT_MARGIN + style.indent, middle, room);
    return;
  }
  let left = box.left + TEXT_MARGIN + style.indent;
  if (side === "right") {
    left = box.left + box.width - TEXT_MARGIN - style.indent - width;
  } else if (side === "center") {
    left = box.left + (box.width - 1 - width) / 2;
  }
  pen.fillText(text, left, middle, most);
  paintDecoration(pen, style, left, middle, width);
}

function paintSpread(
  pen: CanvasRenderingContext2D,
  words: string[],
  left: number,
  middle: number,
  room: number,
): void {
  const widths = words.map((word) => pen.measureText(word).width);
  const gap = (room - widths.reduce((sum, width) => sum + width, 0)) / (words.length - 1);
  let x = left;
  words.forEach((word, index) => {
    pen.fillText(word, x, middle);
    x += widths[index] + gap;
  });
}

/** El formato contable: el signo a la izquierda, el número a la derecha y el relleno en medio. */
function paintFilled(
  pen: CanvasRenderingContext2D,
  cell: CellView,
  style: StyleView,
  box: Box,
  [index, filler]: [number, string],
): void {
  const before = cell.text.slice(0, index);
  const after = cell.text.slice(index);
  const middle = middleOf(style, box, 1, 0);
  const left = box.left + TEXT_MARGIN;
  const right = box.left + box.width - TEXT_MARGIN - pen.measureText(after).width;
  pen.fillText(before, left, middle);
  pen.fillText(after, right, middle);
  const each = pen.measureText(filler).width;
  const start = left + pen.measureText(before).width;
  const times = Math.floor((right - start) / each);
  if (filler.trim() !== "" && times > 0) {
    pen.fillText(filler.repeat(times), start, middle);
  }
}

function paintDecoration(
  pen: CanvasRenderingContext2D,
  style: StyleView,
  left: number,
  middle: number,
  width: number,
): void {
  const line = (y: number) => pen.fillRect(left, Math.round(y), width, 1);
  if (style.underline !== null) {
    line(middle + style.size * 0.4);
    if (style.underline.startsWith("double")) {
      line(middle + style.size * 0.4 + 2);
    }
  }
  if (style.strike) {
    line(middle);
  }
}
