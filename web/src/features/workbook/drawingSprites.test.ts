import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Shape } from "../../api/types";
import { paintOnce } from "./drawingSprites";

const BOX = { left: 10, top: 20, width: 30, height: 40 };
const own = { scale: vi.fn() } as unknown as CanvasRenderingContext2D;
const newShape = () => ({ kind: "rect" }) as Shape;

describe("paintOnce", () => {
  let pen: { drawImage: ReturnType<typeof vi.fn> };
  const run = (shape: Shape, paint: () => boolean, box = BOX) =>
    paintOnce(pen as unknown as CanvasRenderingContext2D, shape, box, 1.5, paint);

  beforeEach(() => {
    pen = { drawImage: vi.fn() };
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(own as never);
  });
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("la pinta una vez y después la copia en su sitio, con lo que se sale", () => {
    const [shape, paint] = [newShape(), vi.fn(() => true)];
    run(shape, paint);
    run(shape, paint, { ...BOX, left: 50 });
    expect(paint).toHaveBeenCalledOnce();
    expect(paint).toHaveBeenCalledWith(own, { ...BOX, left: 2, top: 2 });
    expect(pen.drawImage.mock.calls.map((call) => call.slice(1))).toEqual([
      [8, 18, 34, 44],
      [48, 18, 34, 44],
    ]);
  });

  it("la repite si cambió de tamaño o si le faltaba su imagen", () => {
    const [shape, paint] = [newShape(), vi.fn(() => false)];
    run(shape, paint);
    paint.mockReturnValue(true);
    run(shape, paint);
    run(shape, paint, { ...BOX, width: 31 });
    expect(paint).toHaveBeenCalledTimes(3);
  });

  it("con una escala partida pinta directo", () => {
    vi.stubGlobal("devicePixelRatio", 1.25);
    const paint = vi.fn(() => true);
    run(newShape(), paint);
    expect(paint).toHaveBeenCalledWith(pen, BOX);
    expect(pen.drawImage).not.toHaveBeenCalled();
  });
});
