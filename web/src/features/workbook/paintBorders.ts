// Los bordes de las celdas. Se juntan los iguales y cada grupo se traza de una vez.
import type { LineView } from "../../api/types";

interface Stroke {
  width: number;
  dash: number[];
}

// Grosor y trazo de cada estilo de línea (ECMA-376, parte 1, 18.18.3), en píxeles.
const STROKES: Record<string, Stroke> = {
  hair: { width: 1, dash: [1, 1] },
  dotted: { width: 1, dash: [2, 2] },
  dashed: { width: 1, dash: [3, 1] },
  dashDot: { width: 1, dash: [9, 3, 3, 3] },
  dashDotDot: { width: 1, dash: [9, 3, 3, 3, 3, 3] },
  thin: { width: 1, dash: [] },
  medium: { width: 2, dash: [] },
  mediumDashed: { width: 2, dash: [9, 3] },
  mediumDashDot: { width: 2, dash: [9, 3, 3, 3] },
  mediumDashDotDot: { width: 2, dash: [9, 3, 3, 3, 3, 3] },
  slantDashDot: { width: 2, dash: [11, 1, 5, 1] },
  thick: { width: 3, dash: [] },
};

type Segment = [x1: number, y1: number, x2: number, y2: number];

export class Borders {
  private readonly groups = new Map<string, { line: LineView; segments: Segment[] }>();

  /** x es el borde entre dos columnas: donde empieza la de la derecha. */
  vertical(line: LineView | null, x: number, top: number, bottom: number): void {
    // La línea ocupa el último píxel de la celda de antes, como la de la cuadrícula.
    this.add(line, (shift) => [x - shift, top - 1, x - shift, bottom]);
  }

  horizontal(line: LineView | null, y: number, left: number, right: number): void {
    this.add(line, (shift) => [left - 1, y - shift, right, y - shift]);
  }

  paint(pen: CanvasRenderingContext2D): void {
    for (const { line, segments } of this.groups.values()) {
      const { width, dash } = STROKES[line.style] ?? STROKES.thin;
      pen.strokeStyle = line.color;
      pen.lineWidth = width;
      pen.setLineDash(dash);
      pen.beginPath();
      for (const [x1, y1, x2, y2] of segments) {
        pen.moveTo(x1, y1);
        pen.lineTo(x2, y2);
      }
      pen.stroke();
    }
    pen.setLineDash([]);
    pen.lineWidth = 1;
  }

  private add(line: LineView | null, segment: (shift: number) => Segment): void {
    if (line === null) {
      return;
    }
    const key = `${line.style} ${line.color}`;
    const group = this.groups.get(key) ?? { line, segments: [] };
    this.groups.set(key, group);
    if (line.style === "double") {
      // Dos líneas de un píxel con otro libre en medio.
      group.segments.push(segment(-0.5), segment(1.5));
    } else {
      // El medio píxel deja nítida una línea de grosor impar.
      const width = (STROKES[line.style] ?? STROKES.thin).width;
      group.segments.push(segment(width % 2 === 0 ? 1 : 0.5));
    }
  }
}
