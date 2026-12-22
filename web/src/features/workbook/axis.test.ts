import { describe, expect, it } from "vitest";
import { Axis } from "./axis";

// Columnas 1-2 de 10, 3 de 50, 4-5 ocultas y 6-8 de 10.
const axis = new Axis(8, 10, [
  { first: 3, last: 3, size: 50 },
  { first: 4, last: 5, size: 0 },
]);

describe("Axis", () => {
  it("suma las medidas de cada tramo", () => {
    expect([1, 2, 3, 4, 5, 6, 8].map((i) => axis.start(i))).toEqual([0, 10, 20, 70, 70, 70, 90]);
    expect([2, 3, 5, 6].map((i) => axis.size(i))).toEqual([10, 50, 0, 10]);
    expect(axis.total).toBe(100);
  });

  it("encuentra la columna de un píxel y salta las ocultas", () => {
    expect([0, 9, 10, 69, 70, 99].map((pixel) => axis.at(pixel))).toEqual([1, 1, 2, 3, 6, 8]);
  });

  it("no se sale del eje", () => {
    expect([axis.at(-5), axis.at(5000)]).toEqual([1, 8]);
  });

  it("recorta una banda que llega más allá de la última columna", () => {
    const short = new Axis(5, 10, [{ first: 4, last: 16384, size: 20 }]);
    expect(short.total).toBe(70);
  });
});
