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
