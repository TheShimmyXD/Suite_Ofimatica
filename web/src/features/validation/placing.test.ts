import { describe, expect, it } from "vitest";
import { Axis } from "../workbook/axis";
import { LAYOUT } from "../../test/sampleBook";
import { aroundCell, arrowPlace, boxPlace, type Around } from "./placing";

const around = (left: number, top: number): Around => ({
  cell: { left, top, width: 64, height: 20 },
  room: { right: 600, bottom: 400 },
});

describe("la flecha", () => {
  it("va al lado de la celda, abajo", () => {
    expect(arrowPlace(around(100, 50))).toEqual({ left: 164, top: 52, width: 18, height: 18 });
  });
  it("entra en la celda si no hay sitio al lado", () => {
    expect(arrowPlace(around(530, 50)).left).toBe(582);
  });
});

describe("la lista y el mensaje", () => {
  const size = { width: 200, height: 90 };
  it("van debajo, corridos lo que se pida", () => {
    expect(boxPlace(around(100, 50), size, { shift: 32, gap: 5 })).toEqual({ left: 132, top: 75 });
  });
  it("van encima si abajo no caben, y no se salen por la derecha", () => {
    const place = boxPlace(around(500, 350), size, { shift: 0, gap: 5 });
    expect(place).toEqual({ left: 400, top: 255 });
  });
  it("siguen debajo si tampoco caben encima", () => {
    const tall = { width: 200, height: 390 };
    expect(boxPlace(around(100, 50), tall, { shift: 0, gap: 0 }).top).toBe(70);
  });
});

describe("la celda en la pantalla", () => {
  const view = {
    rows: new Axis(100, 20, []),
    columns: new Axis(20, 64, []),
    layout: { ...LAYOUT, frozen_rows: 1 },
    scrollTop: 40,
    scrollLeft: 0,
    width: 600,
    height: 400,
  };
  const at = (row: number) => aroundCell(view, { top: row, left: 2, bottom: row, right: 2 });
  it("cuenta lo desplazado y lo fijo", () => {
    expect(at(1)?.cell).toMatchObject({ left: 112, top: 22 });
    expect(at(5)?.cell).toMatchObject({ left: 112, top: 62 });
  });
  it("no está si la tapa lo fijo o quedó lejos", () => {
    expect(at(2)).toBeNull();
    expect(at(60)).toBeNull();
  });
});
