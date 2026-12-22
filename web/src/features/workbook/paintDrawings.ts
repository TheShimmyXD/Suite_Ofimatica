// Lo que va encima de las celdas: imágenes, formas y cuadros de texto. Solo se ve.
import type { Corner, Drawing, Run, Shape, TextBox } from "../../api/types";
import type { Axis } from "./axis";
import { paintOnce } from "./drawingSprites";
import { gradientOf } from "./gradient";
import type { Box } from "./paintText";
import type { Pane, View } from "./panes";
import type { Picture, PictureStore } from "./pictureStore";
import { textLines, type TextLine } from "./shapeText";

const MISSING_LINE = "#8a9296";

/** Pinta los dibujos que tocan el panel. El lápiz ya viene recortado a él. */
export function paintDrawings(
  pen: CanvasRenderingContext2D,
  { rows, columns, layout }: Pick<View, "rows" | "columns" | "layout">,
  pane: Pane,
  pictures: PictureStore,
): void {
  for (const drawing of layout.drawings) {
    const place = placeOf(drawing, rows, columns);
    const onScreen = {
      ...place,
      left: place.left + pane.columns.shift,
      top: place.top + pane.rows.shift,
    };
    for (const shape of drawing.shapes) {
      const box = insideOf(onScreen, shape);
      const spill = spillOf(pen, shape, box);
      if (isInPane(box, spill, pane)) {
        paintOnce(pen, shape, box, spill, (own, place) => paintShape(own, shape, place, pictures));
        // Directo y no en la copia: sobre un canvas transparente, WebKit engorda las letras.
        paintShapeText(pen, shape, box);
      }
    }
  }
}

/** El rectángulo de un dibujo en la hoja, sin desplazar. */
export function placeOf({ start, end, size }: Drawing, rows: Axis, columns: Axis): Box {
  const [left, top] = pointOf(start, rows, columns);
  if (end === null) {
    return { left, top, width: Math.round(size![0]), height: Math.round(size![1]) };
  }
  const [right, bottom] = pointOf(end, rows, columns);
  return { left, top, width: Math.max(right - left, 0), height: Math.max(bottom - top, 0) };
}

/** Lo que se aleja de la esquina no pasa del tamaño de la celda: en una oculta es 0. */
function pointOf({ row, column, down, right }: Corner, rows: Axis, columns: Axis) {
  return [
    Math.round(columns.start(column) + Math.min(right, columns.size(column))),
    Math.round(rows.start(row) + Math.min(down, rows.size(row))),
  ];
}

function insideOf(place: Box, { frame }: Shape): Box {
  const left = Math.round(place.left + frame.left * place.width);
  const top = Math.round(place.top + frame.top * place.height);
  return {
    left,
    top,
    width: Math.round(place.left + (frame.left + frame.width) * place.width) - left,
    height: Math.round(place.top + (frame.top + frame.height) * place.height) - top,
  };
}

/** Lo más que la forma se sale de su rectángulo: por el giro, el contorno o su texto. */
function spillOf(pen: CanvasRenderingContext2D, shape: Shape, box: Box): number {
  const { degrees, outline, text } = shape;
  let spill = (outline?.width ?? 0) + 1;
  if (text !== null && !(text.clips[0] && text.clips[1])) {
    const lines = linesOf(pen, text, box);
    const width = Math.max(...lines.map((line) => line.width)) + text.margins[0] + text.margins[2];
    const height = heightOf(lines) + text.margins[1] + text.margins[3];
    spill += Math.max(width - box.width, height - box.height, 0);
  }
  return degrees === 0 ? spill : spill + (box.width + box.height) / 2;
}

function isInPane(box: Box, spill: number, { rows, columns }: Pane): boolean {
  return (
    box.left - spill < columns.to &&
    box.left + box.width + spill > columns.from &&
    box.top - spill < rows.to &&
    box.top + box.height + spill > rows.from
  );
}

/** Devuelve false si su imagen no ha llegado. */
function paintShape(
  pen: CanvasRenderingContext2D,
  shape: Shape,
  box: Box,
  pictures: PictureStore,
): boolean {
  pen.save();
  const place = turn(pen, shape, box);
  if (shape.flip_across || shape.flip_down) {
    const [x, y] = [place.left + place.width / 2, place.top + place.height / 2];
    pen.translate(x, y);
    pen.scale(shape.flip_across ? -1 : 1, shape.flip_down ? -1 : 1);
    pen.translate(-x, -y);
  }
  const isComplete = paintBody(pen, shape, place, pictures);
  pen.restore();
  return isComplete;
}

/** El texto gira con la forma, pero no se voltea. */
function paintShapeText(pen: CanvasRenderingContext2D, shape: Shape, box: Box): void {
  if (shape.text !== null) {
    pen.save();
    paintBoxText(pen, shape.text, turn(pen, shape, box));
    pen.restore();
  }
}

/** Gira el lápiz con la forma y devuelve su rectángulo sin girar. */
function turn(pen: CanvasRenderingContext2D, { degrees }: Shape, box: Box): Box {
  if (degrees === 0) {
    return box;
  }
  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
  pen.translate(x, y);
  pen.rotate((degrees * Math.PI) / 180);
  pen.translate(-x, -y);
  return liesDown(degrees) ? standing(box) : box;
}

/** Girada cerca de 90 o 270 grados, el ancla guarda lo que ocupa ya girada. */
function liesDown(degrees: number): boolean {
  const turn = ((degrees % 180) + 180) % 180;
  return turn >= 45 && turn < 135;
}

/** El mismo centro con los lados cambiados. */
function standing({ left, top, width, height }: Box): Box {
  const change = (width - height) / 2;
  return { left: left + change, top: top - change, width: height, height: width };
}

function paintBody(
  pen: CanvasRenderingContext2D,
  shape: Shape,
  box: Box,
  pictures: PictureStore,
): boolean {
  if (shape.kind !== "line" && (shape.fill !== null || shape.gradient !== null)) {
    pen.fillStyle = shape.gradient === null ? shape.fill! : gradientOf(pen, shape.gradient, box);
    trace(pen, shape, box);
    pen.fill();
  }
  const picture = shape.picture && pictures.get(shape.picture.part);
  if (shape.picture !== null) {
    if (picture === null) {
      paintMissing(pen, box);
    } else if (picture !== undefined) {
      paintPicture(pen, picture, shape.picture.crop, box);
    }
  }
  if (shape.outline !== null) {
    const width = Math.max(Math.round(shape.outline.width), 1);
    // Un trazo impar centrado entre dos píxeles saldría borroso. Excel lo corre medio píxel hacia
    // abajo y a la derecha, también si la forma va volteada.
    const half = (width % 2) / 2;
    const [across, down] = [shape.flip_across ? -half : half, shape.flip_down ? -half : half];
    pen.lineWidth = width;
    pen.strokeStyle = shape.outline.color;
    trace(pen, shape, { ...box, left: box.left + across, top: box.top + down });
    pen.stroke();
  }
  return picture !== undefined;
}

function trace(pen: CanvasRenderingContext2D, { kind, radius }: Shape, box: Box): void {
  const { left, top, width, height } = box;
  pen.beginPath();
  if (kind === "line") {
    pen.moveTo(left, top);
    pen.lineTo(left + width, top + height);
  } else if (kind === "ellipse") {
    pen.ellipse(left + width / 2, top + height / 2, width / 2, height / 2, 0, 0, 2 * Math.PI);
  } else if (kind === "roundRect") {
    pen.roundRect(left, top, width, height, Math.min(radius, 0.5) * Math.min(width, height));
  } else {
    pen.rect(left, top, width, height);
  }
}

function paintPicture(
  pen: CanvasRenderingContext2D,
  picture: Picture,
  [left, top, right, bottom]: [number, number, number, number],
  box: Box,
): void {
  const [x, y] = [left * picture.width, top * picture.height];
  const width = (1 - left - right) * picture.width;
  const height = (1 - top - bottom) * picture.height;
  if (width > 0 && height > 0) {
    pen.imageSmoothingQuality = "high";
    pen.drawImage(picture, x, y, width, height, box.left, box.top, box.width, box.height);
  }
}

/** El sitio de una imagen que la ventana no sabe mostrar. */
function paintMissing(pen: CanvasRenderingContext2D, box: Box): void {
  const [left, top] = [box.left + 0.5, box.top + 0.5];
  const [right, bottom] = [left + box.width - 1, top + box.height - 1];
  pen.lineWidth = 1;
  pen.strokeStyle = MISSING_LINE;
  pen.beginPath();
  pen.rect(left, top, right - left, bottom - top);
  pen.moveTo(left, top);
  pen.lineTo(right, bottom);
  pen.moveTo(left, bottom);
  pen.lineTo(right, top);
  pen.stroke();
}

function fontOf({ italic, bold, size, family }: Run): string {
  const own = family === "Calibri" ? "" : `"${family.replaceAll('"', "")}", `;
  const look = `${italic ? "italic " : ""}${bold ? "bold " : ""}`;
  return `${look}${size}px ${own}Carlito, "Liberation Sans", sans-serif`;
}

function linesOf(pen: CanvasRenderingContext2D, text: TextBox, box: Box): TextLine[] {
  const width = box.width - text.margins[0] - text.margins[2];
  return textLines(text, width, (run, words) => {
    pen.font = fontOf(run);
    return pen.measureText(words).width;
  });
}

const heightOf = (lines: TextLine[]) => lines.reduce((sum, line) => sum + line.height, 0);

function paintBoxText(pen: CanvasRenderingContext2D, text: TextBox, box: Box): void {
  const [left, top, right, bottom] = text.margins;
  const lines = linesOf(pen, text, box);
  clipText(pen, text, box);
  pen.textBaseline = "alphabetic";
  const inner = { ...box, left: box.left + left, width: box.width - left - right };
  const spare = box.height - top - bottom - heightOf(lines);
  let y = box.top + top + ({ ctr: spare / 2, b: spare }[text.anchor] ?? 0);
  for (const line of lines) {
    paintTextLine(pen, line, inner, y + line.ascent);
    y += line.height;
  }
}

function clipText(pen: CanvasRenderingContext2D, { clips }: TextBox, box: Box): void {
  if (!clips[0] && !clips[1]) {
    return;
  }
  // Lo que no se corta en un sentido llega hasta donde alcance el canvas.
  const far = pen.canvas.width + pen.canvas.height;
  const [across, down] = clips.map((cuts) => (cuts ? 0 : far));
  pen.beginPath();
  pen.rect(box.left - across, box.top - down, box.width + 2 * across, box.height + 2 * down);
  pen.clip();
}

function paintTextLine(
  pen: CanvasRenderingContext2D,
  { pieces, align, width }: TextLine,
  inner: Box,
  base: number,
): void {
  const spare = inner.width - width;
  let x = inner.left + ({ ctr: spare / 2, r: spare }[align] ?? 0);
  for (const { run, text, width: each } of pieces) {
    pen.font = fontOf(run);
    pen.fillStyle = run.color;
    pen.fillText(text, x, base);
    if (run.underline) {
      pen.fillRect(x, Math.round(base + run.size * 0.1), each, 1);
    }
    if (run.strike) {
      pen.fillRect(x, Math.round(base - run.size * 0.25), each, 1);
    }
    x += each;
  }
}
