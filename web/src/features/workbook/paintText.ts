// El texto de una celda: letra, alineación, líneas y lo que se sale hacia las vecinas vacías.
import type { CellView, StyleView } from "../../api/types";
import { wrapText, type Line } from "./textLayout";
import type { SheetStyle } from "./zoom";

/** Al 100 %. */
export const TEXT_MARGIN = 3;
export const INK = "#000000";

/** El rectángulo de una celda, en píxeles de la pantalla. */
export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

export type Side = "left" | "center" | "right" | "justify";

/** Cuántos píxeles libres hay a cada lado de la celda, hasta los que se piden. */
export type FreeSpace = (side: "left" | "right", wanted: number) => number;

type Letter = Pick<StyleView, "family" | "size" | "bold" | "italic" | "underline" | "strike">;

export function fontOf(style: Letter, scale = 1): string {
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
  style: SheetStyle,
  box: Box,
  free: FreeSpace,
): void {
  if (cell.text === "") {
    return;
  }
  pen.save();
  pen.font = fontOf(style);
  pen.fillStyle = cell.color ?? style.color ?? INK;
  const room = roomOf(style, box);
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
      clip(pen, grown(box, style, side, width - room, free));
    } else {
      clip(pen, box);
    }
    // Un número ya viene a la medida de Excel, que redondea cada cifra: si aquí sale un poco
    // más ancho, se estrecha. Lo mismo un texto reducido: la letra no se encoge en proporción exacta.
    const most = cell.kind === "text" && !style.shrink ? undefined : Math.max(room, 1);
    paintLine(
      pen,
      { text, start: 0, ends: true },
      side,
      style,
      box,
      middleOf(style, box, 1, 0),
      room,
      most,
    );
  }
  pen.restore();
}

const marginOf = (style: SheetStyle) => Math.round(TEXT_MARGIN * style.scale);

/** El ancho libre para el texto. */
export function roomOf(style: SheetStyle, box: Box): number {
  return box.width - 2 * marginOf(style) + 1 - style.indent;
}

export function clip(pen: CanvasRenderingContext2D, box: Box): void {
  pen.beginPath();
  pen.rect(box.left, box.top, box.width - 1, box.height - 1);
  pen.clip();
}

/** La celda más lo que el texto ocupa de las vecinas vacías. */
export function grown(
  box: Box,
  style: SheetStyle,
  side: Side,
  extra: number,
  free: FreeSpace,
): Box {
  const margin = marginOf(style);
  // Al centro se sale la mitad por cada lado.
  const wanted = side === "center" ? extra / 2 + margin : extra + margin;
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
  style: SheetStyle,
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
  const top = offsetOf(style, box.height - count * style.line);
  return box.top + top + (index + 0.5) * style.line;
}

/** Cuánto baja el texto en su celda, de lo que sobra de alto. */
export function offsetOf({ vertical }: StyleView, spare: number): number {
  const middle = spare / 2;
  return { top: 0, justify: 0, center: middle, distributed: middle }[vertical ?? "bottom"] ?? spare;
}

/** Dónde empieza una línea de ese ancho. */
export function leftOf(style: SheetStyle, box: Box, side: Side, width: number): number {
  if (side === "right") {
    return box.left + box.width - marginOf(style) - style.indent - width;
  }
  if (side === "center") {
    return box.left + (box.width - 1 - width) / 2;
  }
  return box.left + marginOf(style) + style.indent;
}

function paintLine(
  pen: CanvasRenderingContext2D,
  { text, ends }: Line,
  side: Side,
  style: SheetStyle,
  box: Box,
  middle: number,
  room: number,
  most?: number,
): void {
  const width = Math.min(pen.measureText(text).width, most ?? Infinity);
  const words = text.split(/\s+/);
  if (side === "justify" && !ends && words.length > 1) {
    paintSpread(pen, words, leftOf(style, box, side, width), middle, room);
    return;
  }
  const left = leftOf(style, box, side, width);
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
  style: SheetStyle,
  box: Box,
  [index, filler]: [number, string],
): void {
  const before = cell.text.slice(0, index);
  const after = cell.text.slice(index);
  const middle = middleOf(style, box, 1, 0);
  const left = box.left + marginOf(style);
  const right = box.left + box.width - marginOf(style) - pen.measureText(after).width;
  pen.fillText(before, left, middle);
  pen.fillText(after, right, middle);
  const each = pen.measureText(filler).width;
  const start = left + pen.measureText(before).width;
  const times = Math.floor((right - start) / each);
  if (filler.trim() !== "" && times > 0) {
    pen.fillText(filler.repeat(times), start, middle);
  }
}

export function paintDecoration(
  pen: CanvasRenderingContext2D,
  style: Letter,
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
