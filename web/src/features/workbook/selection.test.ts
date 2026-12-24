import { describe, expect, it } from "vitest";
import { Axis } from "./axis";
import {
  activeCell,
  fullRange,
  isWhole,
  linesAt,
  moved,
  pointed,
  rangeOf,
  selectionAt,
  type Ground,
} from "./selection";

// La fila 4 está oculta, y también las dos últimas columnas. B2:C3 es una combinada.
const GROUND: Ground = {
  rows: new Axis(10, 20, [{ first: 4, last: 4, size: 0 }]),
  columns: new Axis(8, 64, [{ first: 7, last: 8, size: 0 }]),
  merged: [{ top: 2, left: 2, bottom: 3, right: 3 }],
};
const cell = (row: number, column: number) => ({ row, column });

it.each([
  // GROUND ofrece 10 filas y 8 columnas.
  ["columna", { top: 1, left: 2, bottom: 10, right: 3 }, true, { bottom: 1_048_576, right: 3 }],
  ["fila", { top: 4, left: 1, bottom: 5, right: 8 }, true, { bottom: 5, right: 16_384 }],
  ["celdas", { top: 1, left: 2, bottom: 10, right: 3 }, false, { bottom: 10, right: 3 }],
  ["no desde el comienzo", { top: 2, left: 2, bottom: 10, right: 8 }, true, {}],
])("hasta el final: %s", (_name, range, whole, grown) => {
  const selection = { ...selectionAt(cell(1, 1)), whole };
  expect(fullRange(GROUND, selection, range)).toEqual({ ...range, ...grown });
});

it.each([
  [{ top: 1, left: 2, bottom: 1_048_576, right: 3 }, true],
  [{ top: 4, left: 1, bottom: 5, right: 16_384 }, true],
  [{ top: 2, left: 2, bottom: 1_048_576, right: 2 }, false],
  [{ top: 1, left: 2, bottom: 5, right: 16_384 }, false],
])("filas y columnas enteras: %o", (area, whole) => {
  expect(isWhole(area)).toBe(whole);
});

describe("moved", () => {
  it("salta lo oculto y se queda en el borde", () => {
    expect(moved(GROUND, cell(3, 1), 1, 0)).toEqual(cell(5, 1));
    expect(moved(GROUND, cell(1, 1), -1, 0)).toEqual(cell(1, 1));
    expect(moved(GROUND, cell(1, 6), 0, 1)).toEqual(cell(1, 6));
    expect(moved(GROUND, cell(1, 1), 50, 0)).toEqual(cell(10, 1));
  });

  it("sale de una combinada por su otro lado", () => {
    expect(moved(GROUND, cell(2, 2), 0, 1)).toEqual(cell(2, 4));
    expect(moved(GROUND, cell(2, 2), 1, 0)).toEqual(cell(5, 2));
  });
});

describe("rangeOf", () => {
  it("crece hasta no cortar una combinada", () => {
    const selection = { anchor: cell(1, 1), corner: cell(2, 2) };
    expect(rangeOf(GROUND.merged, selection)).toEqual({ top: 1, left: 1, bottom: 3, right: 3 });
  });

  it("la celda activa de una combinada es la primera", () => {
    const selection = selectionAt(cell(3, 3));
    expect(activeCell(GROUND.merged, selection)).toEqual(cell(2, 2));
    expect(rangeOf(GROUND.merged, selection)).toEqual(GROUND.merged[0]);
  });
});

describe("pointed", () => {
  const start = selectionAt(cell(5, 5));

  it("con Mayús lleva el rango hasta el clic", () => {
    const picked = pointed(GROUND, start, cell(7, 4), true);
    expect(rangeOf(GROUND.merged, picked)).toEqual({ top: 5, left: 4, bottom: 7, right: 5 });
  });

  it("en un encabezado toma la columna entera, sin crecer con la combinada", () => {
    const picked = pointed(GROUND, start, { row: null, column: 3 }, false);
    expect(rangeOf(GROUND.merged, picked)).toEqual({ top: 1, left: 3, bottom: 10, right: 3 });
  });
});

describe("linesAt", () => {
  const all = pointed(GROUND, selectionAt(cell(1, 1)), { row: null, column: null }, false);
  const rows = pointed(GROUND, { ...selectionAt(cell(5, 1)) }, { row: 3, column: null }, true);

  it("cuenta las elegidas, hacia arriba también, solo si son del mismo sentido", () => {
    const three = { first: 3, count: 3, by_columns: false };
    expect(linesAt(GROUND, rows, { row: 4, column: null })).toEqual(three);
    const one = { first: 1, count: 1, by_columns: true };
    expect(linesAt(GROUND, rows, { row: null, column: 1 })).toEqual(one);
  });

  it("con toda la hoja elegida cuenta solo la del clic", () => {
    const one = { first: 4, count: 1, by_columns: false };
    expect(linesAt(GROUND, all, { row: 4, column: null })).toEqual(one);
  });

  it("en una celda o en la esquina no habla de ninguna", () => {
    expect(linesAt(GROUND, rows, cell(4, 1))).toBeNull();
    expect(linesAt(GROUND, rows, { row: null, column: null })).toBeNull();
  });
});
