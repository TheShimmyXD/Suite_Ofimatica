import { describe, expect, it, vi } from "vitest";
import type { Corner, Drawing, Shape, SheetLayout } from "../../api/types";
import { axesOf } from "./axis";
import { paintDrawings, placeOf } from "./paintDrawings";
import { HEAD_HEIGHT, HEAD_WIDTH, panesOf } from "./panes";
import { PictureStore, type Picture } from "./pictureStore";

const LAYOUT: SheetLayout = {
  rows: 10,
  columns: 10,
  row_size: 20,
  column_size: 50,
  row_bands: [],
  // La columna C está oculta.
  column_bands: [{ first: 3, last: 3, size: 0 }],
  merged: [],
  row_styles: [],
  column_styles: [],
  frozen_rows: 0,
  frozen_columns: 0,
  zoom: 100,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
const SHAPE: Shape = {
  kind: "rect",
  frame: { left: 0, top: 0, width: 1, height: 1 },
  radius: 0,
  degrees: 0,
  flip_across: false,
  flip_down: false,
  fill: null,
  gradient: null,
  outline: null,
  picture: null,
  text: null,
};
const corner = (row: number, column: number, down = 0, right = 0): Corner => ({
  row,
  column,
  down,
  right,
});
const drawing = (more: Partial<Drawing> = {}): Drawing => ({
  start: corner(2, 2),
  end: null,
  size: [80, 40],
  shapes: [SHAPE],
  ...more,
});
const PICTURE = { width: 200, height: 100 } as Picture;
const picture = (crop: [number, number, number, number]) => ({
  ...SHAPE,
  picture: { part: "a.png", crop },
});

/** Pinta y devuelve lo que recibió cada orden del lápiz. */
function paint(drawings: Drawing[], picked: Picture | null = PICTURE, scrollTop = 0) {
  const layout = { ...LAYOUT, drawings };
  const view = { ...axesOf(layout), layout, scrollTop, scrollLeft: 0, width: 600, height: 300 };
  const pen = {
    ...Object.fromEntries(
      ["save", "restore", "beginPath", "rect", "fill", "stroke", "drawImage", "moveTo", "lineTo"]
        .concat("translate", "rotate", "scale", "clip", "fillText", "fillRect")
        .map((name) => [name, vi.fn()]),
    ),
    measureText: (text: string) => ({ width: text.length * 10 }),
    canvas: { width: 600, height: 300 },
  };
  const pictures = { get: () => picked } as unknown as PictureStore;
  for (const pane of panesOf(view)) {
    paintDrawings(pen as unknown as CanvasRenderingContext2D, view, pane, pictures);
  }
  return pen as unknown as Record<string, ReturnType<typeof vi.fn>>;
}

describe("placeOf", () => {
  const { rows, columns } = axesOf(LAYOUT);

  it("con una celda mide lo que dice; con dos, llega hasta la otra", () => {
    expect(placeOf(drawing(), rows, columns)).toEqual({ left: 50, top: 20, width: 80, height: 40 });
    const across = drawing({ start: corner(2, 2, 5, 10), end: corner(4, 4, 0, 20), size: null });
    expect(placeOf(across, rows, columns)).toEqual({ left: 60, top: 25, width: 60, height: 35 });
  });

  it("lo que se aleja no pasa del ancho de la columna, y en una oculta no cuenta", () => {
    const hidden = drawing({ start: corner(2, 1, 0, 90), end: corner(4, 3, 0, 30), size: null });
    expect(placeOf(hidden, rows, columns)).toEqual({ left: 50, top: 20, width: 50, height: 40 });
  });
});

describe("axesOf", () => {
  it("la hoja llega hasta el último dibujo", () => {
    const far = drawing({ start: corner(500, 60), end: corner(510, 70), size: null });
    const { rows, columns } = axesOf({ ...LAYOUT, drawings: [far] });
    expect([rows.count, columns.count]).toEqual([530, 90]);
  });
});

describe("paintDrawings", () => {
  it("pone la imagen en su sitio y recortada", () => {
    const pen = paint([drawing({ shapes: [picture([0.25, 0.1, 0.25, 0.1])] })]);
    const place = [HEAD_WIDTH + 50, HEAD_HEIGHT + 20, 80, 40];
    expect(pen.drawImage.mock.calls).toEqual([[PICTURE, 50, 10, 100, 80, ...place]]);
  });

  it("no pinta lo que quedó fuera de la vista", () => {
    const shapes = [picture([0, 0, 0, 0])];
    expect(paint([drawing({ shapes })], PICTURE, 400).drawImage).not.toHaveBeenCalled();
  });

  it("girada 90 grados, los lados del ancla van cambiados", () => {
    const pen = paint([drawing({ shapes: [{ ...picture([0, 0, 0, 0]), degrees: 90 }] })]);
    expect(pen.rotate).toHaveBeenCalledWith(Math.PI / 2);
    const place = [HEAD_WIDTH + 70, HEAD_HEIGHT, 40, 80];
    expect(pen.drawImage.mock.calls[0].slice(5)).toEqual(place);
  });

  it("de una imagen que no se puede mostrar deja el recuadro", () => {
    const pen = paint([drawing({ shapes: [picture([0, 0, 0, 0])] })], null);
    expect(pen.drawImage).not.toHaveBeenCalled();
    expect(pen.rect).toHaveBeenCalledWith(HEAD_WIDTH + 50.5, HEAD_HEIGHT + 20.5, 79, 39);
  });

  it("alinea el texto dentro de sus márgenes", () => {
    const run = { family: "Calibri", size: 10, bold: false, italic: false, color: "#ff0000" };
    const text = {
      paragraphs: [
        { runs: [{ ...run, text: "abc", underline: false, strike: false }], align: "r", size: 10 },
      ],
      anchor: "b",
      margins: [5, 2, 5, 2] as [number, number, number, number],
      wrap: true,
      clips: [true, true] as [boolean, boolean],
    };
    // La forma va en una copia, y el texto directo en la hoja: en la copia saldría más grueso.
    const copy = { scale: vi.fn(), save: vi.fn(), restore: vi.fn(), fillText: vi.fn() };
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValueOnce(copy as never);
    const pen = paint([drawing({ shapes: [{ ...SHAPE, text }] })]);
    expect(pen.drawImage).toHaveBeenCalledOnce();
    expect(copy.fillText).not.toHaveBeenCalled();
    const [[words, x, y]] = pen.fillText.mock.calls;
    expect([words, x]).toEqual(["abc", HEAD_WIDTH + 50 + 80 - 5 - 30]);
    expect(y).toBeCloseTo(HEAD_HEIGHT + 20 + 40 - 2 - 10 * 0.269);
  });
});
