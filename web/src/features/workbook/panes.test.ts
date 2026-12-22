import { describe, expect, it } from "vitest";
import { Axis } from "./axis";
import { stripsOf } from "./panes";

// 100 filas de 20 píxeles, con un encabezado de 22 y una vista de 222.
const axis = new Axis(100, 20, []);
const strips = (frozen: number, scroll: number) =>
  stripsOf(axis, frozen, scroll, 22, 222).map(({ first, last, from, to }) => ({
    first,
    last,
    from,
    to,
  }));

describe("stripsOf", () => {
  it("sin paneles fijos hay un solo tramo", () => {
    expect(strips(0, 40)).toEqual([{ first: 3, last: 13, from: 22, to: 222 }]);
  });

  it("las filas fijas no se mueven y las demás empiezan debajo", () => {
    expect(strips(2, 100)).toEqual([
      { first: 1, last: 2, from: 22, to: 62 },
      { first: 8, last: 16, from: 62, to: 222 },
    ]);
  });

  it("la primera fila que se desplaza queda justo debajo de las fijas", () => {
    const [, body] = stripsOf(axis, 2, 0, 22, 222);
    expect(body.spots[0]).toEqual({ index: 3, start: 62, size: 20 });
  });

  it("si lo fijo no cabe, solo se ve lo fijo", () => {
    expect(strips(50, 0)).toEqual([{ first: 1, last: 11, from: 22, to: 222 }]);
  });
});
