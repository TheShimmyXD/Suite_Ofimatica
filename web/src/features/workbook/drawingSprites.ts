// Cada forma ya pintada en su propio canvas. Escalar o girar por franjas no da los mismos
// píxeles que hacerlo entero, y al desplazar se vería la costura; copiada tal cual, sí.
import type { Shape } from "../../api/types";
import type { Box } from "./paintText";

interface Sprite {
  canvas: HTMLCanvasElement;
  width: number;
  height: number;
  scale: number;
}

// Más grande que esto (4 megapíxeles son 16 MB) se pinta directo.
const MOST_PIXELS = 4_000_000;
// La API entrega formas nuevas cada vez que cambian las medidas: las viejas se sueltan solas.
const sprites = new WeakMap<Shape, Sprite>();

/**
 * Copia la forma pintada, o la pinta si no la tiene. spill es cuánto se sale de su rectángulo.
 * paint devuelve false si todavía le falta algo por llegar: entonces no se guarda.
 */
export function paintOnce(
  pen: CanvasRenderingContext2D,
  shape: Shape,
  box: Box,
  spill: number,
  paint: (pen: CanvasRenderingContext2D, box: Box) => boolean,
): void {
  const scale = window.devicePixelRatio;
  const margin = Math.ceil(spill);
  const [width, height] = [box.width + 2 * margin, box.height + 2 * margin];
  const place = [box.left - margin, box.top - margin, width, height] as const;
  const known = sprites.get(shape);
  if (known?.width === width && known.height === height && known.scale === scale) {
    pen.drawImage(known.canvas, ...place);
    return;
  }
  // Con una escala como 1,25 la copia no cae en píxeles enteros y se vería borrosa.
  const fits = Number.isInteger(scale) && width * height * scale * scale <= MOST_PIXELS;
  const canvas = document.createElement("canvas");
  const own = fits ? canvas.getContext("2d") : null;
  if (own === null) {
    paint(pen, box);
    return;
  }
  [canvas.width, canvas.height] = [width * scale, height * scale];
  own.scale(scale, scale);
  const isComplete = paint(own, { ...box, left: margin, top: margin });
  // Con la letra a medio cargar saldría la de reserva.
  if (isComplete && document.fonts?.status !== "loading") {
    sprites.set(shape, { canvas, width, height, scale });
  }
  pen.drawImage(canvas, ...place);
}
