import { describe, expect, it } from "vitest";
import { Axis } from "./axis";
import { indexAt, scrollAfterZoom, scrollToShow, stripsOf } from "./panes";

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

describe("indexAt", () => {
  it("lo fijo no cuenta el desplazamiento y lo demás sí", () => {
    expect([indexAt(axis, 2, 100, 30), indexAt(axis, 2, 100, 45)]).toEqual([2, 8]);
  });

  it("al arrastrar por encima del borde sigue hacia lo que no se ve", () => {
    expect(indexAt(axis, 0, 100, -10)).toBe(5);
  });
});

describe("scrollToShow", () => {
  // Caben 200 píxeles; con dos filas fijas quedan 160 para las demás.
  it("no se mueve si ya se ve, y si no, lo justo", () => {
    expect(scrollToShow(axis, 0, 5, 40, 200)).toBe(40);
    expect(scrollToShow(axis, 0, 12, 0, 200)).toBe(40);
    expect(scrollToShow(axis, 0, 2, 100, 200)).toBe(20);
  });

  it("con filas fijas deja la elegida debajo de ellas", () => {
    expect(scrollToShow(axis, 2, 3, 100, 200)).toBe(0);
    expect(scrollToShow(axis, 2, 1, 100, 200)).toBe(100);
  });
});

describe("scrollAfterZoom", () => {
  const double = axis.scaled(2);
  it("deja arriba la misma fila, y a mitad de ella si así estaba", () => {
    expect(scrollAfterZoom(axis, double, 0, 1, 100, 200)).toBe(200);
    expect(scrollAfterZoom(axis, double, 0, 1, 110, 200)).toBe(220);
    expect(scrollAfterZoom(double, axis, 0, 1, 220, 200)).toBe(110);
  });

  it("con filas fijas, la misma sigue debajo de ellas", () => {
    expect(scrollAfterZoom(axis, double, 2, 1, 100, 400)).toBe(200);
  });

  it("no pierde de vista la celda activa si se veía", () => {
    // La 9 llega al píxel 180 de 200: al doble queda fuera, y la hoja baja lo justo.
    expect(scrollAfterZoom(axis, double, 0, 9, 0, 200)).toBe(160);
    expect(scrollAfterZoom(axis, double, 0, 50, 0, 200)).toBe(0);
  });
});
