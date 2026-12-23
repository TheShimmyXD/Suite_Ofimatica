import { describe, expect, it } from "vitest";
import type { Drawing } from "../../api/types";
import { scaledDrawings, scaledSize, sliderAt, steppedZoom, zoomAt } from "./zoom";

describe("el zoom", () => {
  it("sube y baja al múltiplo de 10 que sigue, sin pasar de los topes", () => {
    expect([steppedZoom(100, 1), steppedZoom(100, -1)]).toEqual([110, 90]);
    expect([steppedZoom(75, 1), steppedZoom(75, -1)]).toEqual([80, 70]);
    expect([steppedZoom(400, 1), steppedZoom(10, -1)]).toEqual([400, 10]);
  });

  it("el deslizador tiene el 100 % en la mitad y devuelve el mismo zoom en sus puntas", () => {
    expect([10, 100, 400].map(sliderAt)).toEqual([0, 100, 200]);
    expect([0, 50, 100, 200].map(zoomAt)).toEqual([10, 55, 100, 400]);
  });

  it("lo oculto sigue oculto y lo que se ve no desaparece", () => {
    expect([scaledSize(0, 4), scaledSize(2, 0.1), scaledSize(21, 0.75)]).toEqual([0, 1, 16]);
  });

  // Columnas y filas medidas en Excel: "zoom" de tests/fixtures/excel_status.json.
  it.each([
    [70, [45, 8, 16, 28, 56, 68, 102, 167, 14, 19, 28, 12, 42]],
    [85, [54, 10, 20, 34, 68, 82, 123, 202, 17, 23, 34, 14, 51]],
    [125, [80, 15, 29, 50, 100, 121, 182, 297, 25, 34, 50, 21, 75]],
    [200, [128, 24, 46, 80, 160, 194, 290, 476, 40, 54, 80, 34, 120]],
  ])("al %i %% cada medida queda a un píxel, como mucho, de la de Excel", (zoom, measured) => {
    const normal = [64, 12, 23, 40, 80, 97, 145, 238, 20, 27, 40, 17, 60];
    const off = normal.map((size, i) => Math.abs(scaledSize(size, zoom / 100) - measured[i]));
    expect(Math.max(...off)).toBeLessThanOrEqual(1);
  });

  it("un dibujo crece entero: su sitio, su contorno y su letra", () => {
    const drawing = {
      start: { row: 1, column: 1, down: 4, right: 6 },
      end: null,
      size: [30, 20],
      shapes: [
        {
          outline: { width: 2, color: "#000000" },
          text: { margins: [1, 2, 3, 4], paragraphs: [{ size: 10, runs: [{ size: 12 }] }] },
        },
      ],
    } as unknown as Drawing;
    expect(scaledDrawings([drawing], 1)[0]).toBe(drawing);
    expect(scaledDrawings([drawing], 2)[0]).toMatchObject({
      start: { row: 1, down: 8, right: 12 },
      end: null,
      size: [60, 40],
      shapes: [
        {
          outline: { width: 4 },
          text: { margins: [2, 4, 6, 8], paragraphs: [{ size: 20, runs: [{ size: 24 }] }] },
        },
      ],
    });
  });
});
