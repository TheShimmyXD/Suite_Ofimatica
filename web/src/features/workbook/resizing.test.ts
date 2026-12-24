import { describe, expect, it } from "vitest";
import type { Band, SheetLayout } from "../../api/types";
import { headCases, SIZES_BEFORE } from "../../test/excelSizes";
import { Axis, MOST_COLUMNS, MOST_ROWS } from "./axis";
import { HEAD_HEIGHT, HEAD_WIDTH, type View } from "./panes";
import { edgeAt, lineSizeFrom, linesOf, resizedBy, type Edge, type Span } from "./resizing";
import type { Ground, Selection } from "./selection";

const bandsOf = (sizes: number[]): Band[] =>
  sizes.map((size, index) => ({ first: index + 1, last: index + 1, size }));
const ground: Ground = {
  rows: new Axis(100, SIZES_BEFORE.far[1], bandsOf(SIZES_BEFORE.rows)),
  columns: new Axis(26, SIZES_BEFORE.far[0], bandsOf(SIZES_BEFORE.columns)),
  merged: [],
};
const view: View = {
  rows: ground.rows,
  columns: ground.columns,
  layout: { frozen_rows: 0, frozen_columns: 0 } as SheetLayout,
  scrollTop: 0,
  scrollLeft: 0,
  width: 2000,
  height: 2000,
};

const lineOf = (name: string): number =>
  /^\d+$/.test(name)
    ? Number(name)
    : [...name].reduce((sum, letter) => sum * 26 + letter.charCodeAt(0) - 64, 0);

/** B:C, 2:4, A:XFD, A1 o B2:C3, como quedan al elegirlas en la ventana. */
function selected(name: string): Selection {
  const [first, last = first] = name.split(":");
  if (name === "A:XFD") {
    const corner = { row: ground.rows.count, column: ground.columns.count };
    return { anchor: { row: 1, column: 1 }, corner, whole: true };
  }
  if (/^\d+$/.test(first)) {
    const corner = { row: lineOf(last), column: ground.columns.count };
    return { anchor: { row: lineOf(first), column: 1 }, corner, whole: true };
  }
  if (/^[A-Z]+$/.test(first)) {
    const corner = { row: ground.rows.count, column: lineOf(last) };
    return { anchor: { row: 1, column: lineOf(first) }, corner, whole: true };
  }
  const cell = (text: string) => ({ row: Number(text.slice(1)), column: lineOf(text[0]) });
  return { anchor: cell(first), corner: cell(last) };
}

/** El borde que toma el juez: un píxel antes, o tres después si va tras una oculta. */
function taken(line: string, isAfter: boolean): Edge | null {
  const of_rows = /^\d+$/.test(line);
  const axis = of_rows ? ground.rows : ground.columns;
  const place = axis.start(lineOf(line)) + axis.size(lineOf(line)) + (isAfter ? 3 : -1);
  return of_rows ? edgeAt(view, 10, HEAD_HEIGHT + place) : edgeAt(view, HEAD_WIDTH + place, 10);
}

describe("el borde de un encabezado, como en Excel", () => {
  const drags = headCases().filter(({ step }) => step.by !== null);
  it.each(drags)("$name", ({ step, after }) => {
    const edge = taken(step.line, step.isAfter)!;
    expect(edge.line).toBe(lineOf(step.line));
    const axis = edge.of_rows ? ground.rows : ground.columns;
    const chosen = linesOf(ground, selected(step.chosen), edge);
    const change = resizedBy(axis, edge.line, chosen, step.by!);

    const [before, wanted] = edge.of_rows
      ? [SIZES_BEFORE.rows, after.rows]
      : [SIZES_BEFORE.columns, after.columns];
    const sizes = before.map((size, index) => {
      const line = index + 1;
      if (change === null || line < change.first || line > change.last + (change.hides_next ?? 0)) {
        return size;
      }
      return line > change.last ? 0 : change.pixels!;
    });
    expect(sizes).toEqual(wanted);
  });

  const fits: Record<string, Span> = {
    "doble clic": { first: 2, last: 2 },
    "doble clic en vacia": { first: 8, last: 8 },
    "doble clic en elegidas": { first: 2, last: 3 },
    "doble clic en elegidas con oculta": { first: 2, last: 5 },
    "doble clic despues de la oculta": { first: 4, last: 4 },
    "doble clic en fila": { first: 3, last: 3 },
    "doble clic en filas elegidas": { first: 2, last: 4 },
    "doble clic en filas con oculta": { first: 4, last: 6 },
    "doble clic despues de la fila oculta": { first: 5, last: 5 },
  };
  // Lo que dejan esas órdenes en Python: tests/app/test_dragged_lines.py.
  it.each(headCases().filter(({ step }) => step.by === null))("$name", ({ name, step }) => {
    const edge = taken(step.line, step.isAfter)!;
    expect(linesOf(ground, selected(step.chosen), edge)).toEqual(fits[name]);
  });

  it("toda la hoja llega hasta el final", () => {
    const all = selected("A:XFD");
    expect(linesOf(ground, all, { line: 2, of_rows: false }).last).toBe(MOST_COLUMNS);
    expect(linesOf(ground, all, { line: 2, of_rows: true }).last).toBe(MOST_ROWS);
  });
});

describe("dónde hay un borde", () => {
  it("solo en los encabezados, y no en la esquina", () => {
    const end = HEAD_WIDTH + 80;
    expect(edgeAt(view, end, 10)).toEqual({ line: 1, of_rows: false });
    expect(edgeAt(view, end, 60)).toBeNull();
    expect(edgeAt(view, 10, 10)).toBeNull();
    expect(edgeAt(view, HEAD_WIDTH + 40, 10)).toBeNull();
  });

  // Medido en Excel: hasta cuántos píxeles antes y después lo toma, con líneas de esa medida.
  it.each([
    ["columnas", 12, 3],
    ["columnas", 20, 5],
    ["columnas", 32, 8],
    ["columnas", 103, 8],
    ["filas", 8, 2],
    ["filas", 12, 3],
    ["filas", 20, 5],
    ["filas", 24, 5],
  ])("%s de %i: a %i píxeles", (kind, size, near) => {
    const even = { ...view, rows: new Axis(50, size, []), columns: new Axis(50, size, []) };
    const lineNear = (by: number) => {
      const place = 3 * size + by;
      const edge =
        kind === "filas"
          ? edgeAt(even, 10, HEAD_HEIGHT + place)
          : edgeAt(even, HEAD_WIDTH + place, 10);
      return edge?.line ?? null;
    };
    expect([-near - 1, -near, near, near + 1].map(lineNear)).toEqual([null, 3, 3, null]);
  });

  it("sigue a la hoja desplazada y respeta lo fijo", () => {
    const frozen = { ...view.layout, frozen_columns: 1 };
    const moved = { ...view, layout: frozen, scrollLeft: 50 };
    expect(edgeAt(moved, HEAD_WIDTH + 80 - 1, 10)?.line).toBe(1);
    expect(edgeAt(moved, HEAD_WIDTH + 183 - 50, 10)?.line).toBe(2);
  });
});

describe("la medida escrita", () => {
  it.each([
    ["8,43", 8.43],
    [" 20.5 ", 20.5],
    ["0", 0],
    ["", null],
    ["ancho", null],
  ])("%s", (text, size) => expect(lineSizeFrom(text)).toBe(size));
});
