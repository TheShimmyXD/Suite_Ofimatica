// Dónde queda cada fila o columna, en píxeles. Sirve igual para los dos ejes.
import type { Band, SheetLayout } from "../../api/types";
import { scaledSize } from "./zoom";

// Filas y columnas vacías que se ofrecen después de lo usado, y las de una hoja en blanco.
const SPARE = 20;
const MIN_ROWS = 100;
const MIN_COLUMNS = 26;
const CHUNK = 100;
// Los de Excel.
export const MOST_ROWS = 1_048_576;
export const MOST_COLUMNS = 16_384;

interface Segment extends Band {
  start: number;
}

/** Filas o columnas contadas desde 1, con medidas por tramos: no guarda una por una. */
export class Axis {
  private readonly segments: Segment[] = [];
  readonly total: number;

  /** Las bandas vienen en orden y sin cruzarse, como las entrega la API. usual es la medida de las demás. */
  constructor(
    readonly count: number,
    private readonly usual: number,
    bands: Band[],
  ) {
    let next = 1;
    let start = 0;
    const add = (last: number, each: number) => {
      if (last >= next) {
        this.segments.push({ first: next, last, size: each, start });
        start += (last - next + 1) * each;
        next = last + 1;
      }
    };
    for (const band of bands) {
      add(Math.min(band.first - 1, count), usual);
      add(Math.min(band.last, count), band.size);
    }
    add(count, usual);
    this.total = start;
  }

  /** El mismo eje con otro zoom. */
  scaled(scale: number): Axis {
    if (scale === 1) {
      return this;
    }
    const bands = this.segments.map((item) => ({ ...item, size: scaledSize(item.size, scale) }));
    return new Axis(this.count, scaledSize(this.usual, scale), bands);
  }

  /** El mismo eje si ya llega a esa fila o columna; si no, uno que la ofrece, hasta most. */
  reaching(index: number, most: number): Axis {
    if (index <= this.count) {
      return this;
    }
    // De a trozos: mover la celda activa no cambia el eje a cada paso.
    const count = Math.ceil((index + SPARE) / CHUNK) * CHUNK;
    return new Axis(Math.min(count, most), this.usual, this.segments);
  }

  start(index: number): number {
    const segment = this.find((item) => item.last >= index);
    return segment.start + (index - segment.first) * segment.size;
  }

  size(index: number): number {
    return this.find((item) => item.last >= index).size;
  }

  /** La fila o columna que está en ese píxel; fuera del eje, la primera o la última. */
  at(pixel: number): number {
    const segment = this.find((item) => item.start + this.length(item) > pixel);
    if (segment.size === 0) {
      return segment.last;
    }
    const index = segment.first + Math.floor((pixel - segment.start) / segment.size);
    return Math.min(Math.max(index, segment.first), segment.last);
  }

  private length(segment: Segment): number {
    return (segment.last - segment.first + 1) * segment.size;
  }

  /** El primer tramo que cumple; si ninguno, el último. Búsqueda binaria. */
  private find(matches: (segment: Segment) => boolean): Segment {
    let low = 0;
    let high = this.segments.length - 1;
    while (low < high) {
      const middle = (low + high) >> 1;
      if (matches(this.segments[middle])) {
        high = middle;
      } else {
        low = middle + 1;
      }
    }
    return this.segments[low];
  }
}

/** Los dos ejes de una hoja. */
export function axesOf(layout: SheetLayout): { rows: Axis; columns: Axis } {
  // Un dibujo puede quedar más allá de la última celda usada.
  const ends = layout.drawings.map(({ start, end, size }) => ({
    row: end?.row ?? start.row + Math.ceil(size![1] / (layout.row_size || 1)),
    column: end?.column ?? start.column + Math.ceil(size![0] / (layout.column_size || 1)),
  }));
  const lastRow = Math.max(layout.rows, ...ends.map(({ row }) => row));
  const lastColumn = Math.max(layout.columns, ...ends.map(({ column }) => column));
  const rows = Math.min(Math.max(lastRow + SPARE, MIN_ROWS), MOST_ROWS);
  const columns = Math.min(Math.max(lastColumn + SPARE, MIN_COLUMNS), MOST_COLUMNS);
  return {
    rows: new Axis(rows, layout.row_size, layout.row_bands),
    columns: new Axis(columns, layout.column_size, layout.column_bands),
  };
}
