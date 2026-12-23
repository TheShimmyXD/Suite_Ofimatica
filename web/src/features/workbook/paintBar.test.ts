import { describe, expect, it } from "vitest";
import type { BarView } from "../../api/types";
import { barPixels, lighter } from "./paintBar";

const BAR: BarView = {
  origin: 0,
  share: 1,
  backwards: false,
  color: "#638ec6",
  gradient: false,
  border: null,
  axis: null,
  right_to_left: false,
};
const AXIS = "#000000";
// Lo que mide en Excel una columna de 96 píxeles; las cifras salen de excel_rules.json.
const pixels = (bar: Partial<BarView>) => barPixels({ ...BAR, ...bar }, 96);

describe("la barra de una celda", () => {
  it("con solo positivos va de lado a lado y sin línea", () => {
    expect(pixels({})).toEqual({ from: 1, to: 94, axis: null });
    expect(pixels({ share: 4 / 12 })).toEqual({ from: 1, to: 32, axis: null });
  });

  it("con negativos sale de la línea hacia su lado", () => {
    const shape = { origin: 0.5, axis: AXIS };
    expect(pixels({ ...shape, share: 0.5, backwards: true })).toEqual({
      from: 24,
      to: 47,
      axis: 47,
    });
    expect(pixels({ ...shape, share: 0.3 })).toEqual({ from: 48, to: 62, axis: 47 });
  });

  it("de derecha a izquierda es el reflejo", () => {
    const shape = { origin: 2 / 12, axis: AXIS, right_to_left: true };
    expect(pixels({ ...shape, share: 1, backwards: true })).toEqual({ from: 79, to: 94, axis: 78 });
    expect(pixels({ ...shape, share: 1 })).toEqual({ from: 1, to: 78, axis: 78 });
  });

  it("en una columna casi cerrada no se sale", () => {
    expect(barPixels(BAR, 2)).toEqual({ from: 1, to: 1, axis: null });
  });

  it("el degradado termina en el tono de Excel", () => {
    expect(lighter("#ff0000", 0.85)).toBe("#ffd9d9");
  });
});
