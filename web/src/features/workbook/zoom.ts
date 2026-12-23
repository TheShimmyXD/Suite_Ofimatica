// El zoom de la hoja: medidas, letras y dibujos ya multiplicados y redondeados. Así las líneas
// siguen cayendo en píxeles enteros y el pintor no sabe de zoom.
import type { CellRun, Drawing, Shape, Sides, StyleView } from "../../api/types";

/** Un estilo a la escala en que se ve la hoja: 1 es el 100 %. */
export interface SheetStyle extends StyleView {
  scale: number;
}

// Los topes de Excel, en porcentaje.
export const LEAST_ZOOM = 10;
export const MOST_ZOOM = 400;
const NORMAL_ZOOM = 100;
/** El largo del deslizador; el 100 % queda en la mitad. */
export const SLIDER_LENGTH = 200;
const HALF = SLIDER_LENGTH / 2;

const inLimits = (zoom: number) => Math.min(Math.max(zoom, LEAST_ZOOM), MOST_ZOOM);

/** El múltiplo de 10 que sigue hacia arriba o hacia abajo. */
export function steppedZoom(zoom: number, by: 1 | -1): number {
  return inLimits(by > 0 ? Math.floor(zoom / 10) * 10 + 10 : Math.ceil(zoom / 10) * 10 - 10);
}

export function sliderAt(zoom: number): number {
  const [least, most] = zoom < NORMAL_ZOOM ? [LEAST_ZOOM, NORMAL_ZOOM] : [NORMAL_ZOOM, MOST_ZOOM];
  const start = zoom < NORMAL_ZOOM ? 0 : HALF;
  return Math.round(start + ((zoom - least) / (most - least)) * HALF);
}

export function zoomAt(slider: number): number {
  const [least, most] = slider < HALF ? [LEAST_ZOOM, NORMAL_ZOOM] : [NORMAL_ZOOM, MOST_ZOOM];
  const start = slider < HALF ? 0 : HALF;
  return Math.round(least + ((slider - start) / HALF) * (most - least));
}

/** Una medida de la hoja. Lo que se ve no desaparece por pequeño: 0 es que está oculto. */
export function scaledSize(size: number, scale: number): number {
  return size === 0 ? 0 : Math.max(Math.round(size * scale), 1);
}

export function scaledStyles(styles: StyleView[], scale: number): SheetStyle[] {
  return styles.map((style) => scaledStyle(style, scale));
}

function scaledStyle(style: StyleView, scale: number): SheetStyle {
  return {
    ...style,
    size: style.size * scale,
    line: scaledSize(style.line, scale),
    indent: Math.round(style.indent * scale),
    scale,
  };
}

const looks = new WeakMap<StyleView, SheetStyle>();

/** El aspecto que da el formato condicional, a esa escala. Se recuerda: se pide en cada cuadro. */
export function scaledLook(look: StyleView, scale: number): SheetStyle {
  const known = looks.get(look);
  if (known?.scale === scale) {
    return known;
  }
  const found = scaledStyle(look, scale);
  looks.set(look, found);
  return found;
}

export function scaledRun(run: CellRun, scale: number): CellRun {
  return { ...run, size: run.size * scale, line: scaledSize(run.line, scale) };
}

export function scaledDrawings(drawings: Drawing[], scale: number): Drawing[] {
  if (scale === 1) {
    return drawings;
  }
  return drawings.map((drawing) => {
    const { start, end, size, shapes } = drawing;
    const corner = <T extends Drawing["start"]>(spot: T): T => ({
      ...spot,
      down: spot.down * scale,
      right: spot.right * scale,
    });
    return {
      ...drawing,
      start: corner(start),
      end: end && corner(end),
      size: size && [size[0] * scale, size[1] * scale],
      shapes: shapes.map((shape) => scaledShape(shape, scale)),
    };
  });
}

function scaledShape(shape: Shape, scale: number): Shape {
  const { outline, text } = shape;
  return {
    ...shape,
    outline: outline && { ...outline, width: outline.width * scale },
    text: text && {
      ...text,
      margins: text.margins.map((margin) => margin * scale) as Sides,
      paragraphs: text.paragraphs.map((paragraph) => ({
        ...paragraph,
        size: paragraph.size * scale,
        runs: paragraph.runs.map((run) => ({ ...run, size: run.size * scale })),
      })),
    },
  };
}
