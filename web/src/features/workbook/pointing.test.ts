import { describe, expect, it } from "vitest";
import { Axis } from "./axis";
import { placeReference, referenceTo, takesReference } from "./pointing";
import type { Ground } from "./selection";

const GROUND: Ground = {
  rows: new Axis(100, 20, []),
  columns: new Axis(26, 64, []),
  merged: [{ top: 2, left: 2, bottom: 3, right: 3 }],
};
const cell = (row: number, column: number) => ({ row, column });

describe("takesReference", () => {
  it("después de un operador, un paréntesis o un punto y coma", () => {
    for (const text of ["=", "=SUMA(", "=A1+ ", "=SUMA(A1;", "=A1:", '="x"&', "-"]) {
      expect(takesReference(text, text.length), text).toBe(true);
    }
  });

  it("ni en un texto, ni tras una celda, ni si no es una fórmula", () => {
    for (const text of ["=A1", "=SUMA(A1)", '="a+', "hola(", "12+", ""]) {
      expect(takesReference(text, text.length), text).toBe(false);
    }
    expect(takesReference("=A1+B1", 3)).toBe(false);
  });
});

describe("referenceTo", () => {
  it("nombra la celda, el rango y las columnas o filas enteras", () => {
    const names = [
      { anchor: cell(5, 1), corner: cell(5, 1) },
      { anchor: cell(3, 3), corner: cell(3, 3) },
      { anchor: cell(6, 4), corner: cell(3, 3) },
      { anchor: cell(1, 2), corner: cell(100, 4), whole: true },
      { anchor: cell(7, 1), corner: cell(9, 26), whole: true },
      { anchor: cell(1, 1), corner: cell(1, 26), whole: true },
    ].map((selection) => referenceTo(GROUND, selection));
    expect(names).toEqual(["A5", "B2", "B2:D6", "B:D", "7:9", "1:1"]);
  });
});

it("referenceTo escribe como columnas o filas lo que llega al final de la hoja", () => {
  const name = (top: number, left: number, bottom: number, right: number) =>
    referenceTo(GROUND, { anchor: cell(top, left), corner: cell(bottom, right) });
  expect(name(1, 5, 1_048_576, 5)).toBe("E:E");
  expect(name(5, 5, 1_048_576, 5)).toBe("E5:E1048576");
  expect(name(8, 1, 9, 16_384)).toBe("8:9");
  expect(referenceTo(GROUND, { anchor: cell(9, 3), corner: cell(9, 3) }, true)).toBe("C9:C9");
});

it("placeReference cambia solo lo señalado y dice dónde termina", () => {
  expect(placeReference("=A1*2", 1, 3, "B2:C9")).toEqual({ text: "=B2:C9*2", end: 6 });
});
