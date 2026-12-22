// Dónde queda cada fila o columna, en píxeles. Sirve igual para los dos ejes.
import type { Band } from "../../api/types";

interface Segment extends Band {
  start: number;
}

/** Filas o columnas contadas desde 1, con medidas por tramos: no guarda una por una. */
export class Axis {
  private readonly segments: Segment[] = [];
  readonly total: number;

  /** Las bandas vienen en orden y sin cruzarse, como las entrega la API. */
  constructor(
    readonly count: number,
    size: number,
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
      add(Math.min(band.first - 1, count), size);
      add(Math.min(band.last, count), band.size);
    }
    add(count, size);
    this.total = start;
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
