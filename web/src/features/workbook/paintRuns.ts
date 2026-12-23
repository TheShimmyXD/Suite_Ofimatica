// El texto de una celda con varios formatos: cada tramo con su letra y todos sobre la misma base.
import type { CellRun, CellView } from "../../api/types";
import {
  clip,
  fontOf,
  grown,
  INK,
  leftOf,
  offsetOf,
  paintDecoration,
  roomOf,
  sideOf,
  type Box,
  type FreeSpace,
} from "./paintText";
import { wrapText } from "./textLayout";
import { scaledRun, type SheetStyle } from "./zoom";

export interface Piece {
  run: CellRun;
  text: string;
  width: number;
}

export interface RunLine {
  pieces: Piece[];
  width: number;
  /** De arriba de la línea a la base de las letras, y su alto. */
  ascent: number;
  height: number;
  ends: boolean;
}

type Measure = (run: CellRun, text: string) => number;

// Las medidas de Calibri, y de Carlito: lo que va sobre la base y lo que va debajo.
const ASCENT = 0.952;
const DESCENT = 0.269;
// Del centro de la letra, donde la apoya el canvas, a su base.
const TO_BASE = (ASCENT - DESCENT) / 2;
// Un superíndice o subíndice: su letra, y cuánto sube o baja la base, contra la del tramo.
const SCRIPT_SIZE = 0.65;
const SCRIPT_RISE: Record<string, number> = { superscript: 0.33, subscript: -0.14 };

// Cuántas veces se encoge, como mucho, un texto reducido hasta que quepa.
const SHRINKS = 3;

/** width infinito es sin ajuste: una sola línea, sin los saltos. least es el alto mínimo. */
export function runLines(
  runs: CellRun[],
  width: number,
  least: number,
  measure: Measure,
): RunLine[] {
  const text = runs.map((run) => run.text).join("");
  const pieces = (part: string, start: number) => piecesOf(runs, start, start + part.length);
  const measured = (part: string, start: number) =>
    pieces(part, start).reduce((sum, piece) => sum + measure(piece.run, piece.text), 0);
  const wraps = width !== Infinity;
  const lines = wraps ? wrapText(text, width, measured) : [{ text, start: 0, ends: true }];
  return lines.map(({ text: part, start, ends }) => {
    const own = pieces(part, start)
      .map((piece) => ({ ...piece, text: piece.text.replace(/[\r\n]+/g, "") }))
      .map((piece) => ({ ...piece, width: measure(piece.run, piece.text) }));
    const sizes = own.map(({ run }) => run.size);
    const height = Math.max(least, ...own.map(({ run }) => run.line));
    const largest = Math.max(0, ...sizes);
    return {
      pieces: own,
      width: own.reduce((sum, piece) => sum + piece.width, 0),
      ascent: height / 2 + largest * TO_BASE,
      height,
      ends,
    };
  });
}

/** Los tramos que tocan esa parte del texto, recortados a ella. */
function piecesOf(runs: CellRun[], start: number, end: number): Pick<Piece, "run" | "text">[] {
  let at = 0;
  return runs.flatMap((run) => {
    const text = run.text.slice(Math.max(start - at, 0), Math.max(end - at, 0));
    at += run.text.length;
    return text === "" ? [] : [{ run, text }];
  });
}

// Medir cada tramo cuesta: se guarda mientras la celda, su ancho y la escala no cambien.
const known = new WeakMap<CellView, { width: number; scale: number; lines: RunLine[] }>();

function linesOf(
  pen: CanvasRenderingContext2D,
  cell: CellView,
  scale: number,
  width: number,
  least: number,
): RunLine[] {
  const before = known.get(cell);
  if (before?.width === width && before.scale === scale) {
    return before.lines;
  }
  const runs = cell.runs.map((run) => scaledRun(run, scale));
  const lines = runLines(runs, width, least, (run, text) => {
    pen.font = fontOf(letterOf(run));
    return pen.measureText(text).width;
  });
  known.set(cell, { width, scale, lines });
  return lines;
}

const letterOf = (run: CellRun): CellRun =>
  run.script === null ? run : { ...run, size: run.size * SCRIPT_SIZE };

/** least es el alto de una línea con la letra normal del libro. */
export function paintRuns(
  pen: CanvasRenderingContext2D,
  cell: CellView,
  style: SheetStyle,
  box: Box,
  free: FreeSpace,
  least: number,
): void {
  pen.save();
  const side = sideOf(cell, style);
  const room = roomOf(style, box);
  const wraps = style.wrap || style.horizontal === "justify";
  let lines = linesOf(pen, cell, style.scale, wraps ? room : Infinity, least);
  const extra = wraps ? 0 : lines[0].width - room;
  let scale = style.scale;
  // Las letras no se encogen en proporción exacta: si falta un poco, se repite.
  for (let turn = 0; style.shrink && !wraps && lines[0].width > room && turn < SHRINKS; turn++) {
    scale *= Math.max(room, 1) / lines[0].width;
    lines = linesOf(pen, cell, scale, Infinity, least);
  }
  clip(pen, extra > 0 && !style.shrink ? grown(box, style, side, extra, free) : box);
  const height = lines.reduce((sum, line) => sum + line.height, 0);
  let top = box.top + offsetOf(style, box.height - height);
  for (const line of lines) {
    if (top + line.height > box.top && top < box.top + box.height) {
      const left = leftOf(style, box, side, line.width);
      const isSpread = side === "justify" && !line.ends;
      paintPieces(
        pen,
        cell,
        isSpread ? spread(pen, line, room) : line.pieces,
        left,
        top + line.ascent,
      );
    }
    top += line.height;
  }
  pen.restore();
}

function paintPieces(
  pen: CanvasRenderingContext2D,
  cell: CellView,
  pieces: Piece[],
  start: number,
  base: number,
): void {
  let left = start;
  for (const { run, text, width } of pieces) {
    const letter = letterOf(run);
    const rise = (SCRIPT_RISE[run.script ?? ""] ?? 0) * run.size;
    const middle = base - rise - letter.size * TO_BASE;
    pen.font = fontOf(letter);
    pen.fillStyle = cell.color ?? run.color ?? INK;
    pen.fillText(text, left, middle);
    paintDecoration(pen, letter, left, middle, width);
    left += width;
  }
}

/** Los espacios se estiran hasta que la línea llena el ancho. */
function spread(pen: CanvasRenderingContext2D, { pieces, width }: RunLine, room: number): Piece[] {
  const words = pieces.flatMap(({ run, text }) => {
    pen.font = fontOf(letterOf(run));
    return (text.match(/\s+|\S+/g) ?? []).map((word) => ({
      run,
      text: word,
      width: pen.measureText(word).width,
    }));
  });
  const isBlank = ({ text }: Piece) => text.trim() === "";
  const gap = (room - width) / Math.max(words.filter(isBlank).length, 1);
  return words.map((word) => (isBlank(word) ? { ...word, width: word.width + gap } : word));
}
