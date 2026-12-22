// Dibuja en el canvas la parte de la hoja que se ve.
import type { Area, StyleView } from "../../api/types";
import { columnLetters } from "../../shared/references";
import type { CellStore } from "./cellStore";
import { Borders } from "./paintBorders";
import { paintText, type Box, type FreeSpace } from "./paintText";
import {
  areaOf,
  HEAD_HEIGHT,
  HEAD_WIDTH,
  panesOf,
  type Pane,
  type Spot,
  type Strip,
  type View,
} from "./panes";

const HEAD_FONT = '12px "Ubuntu Sans", system-ui, sans-serif';
// La hoja es blanca también en el tema oscuro: los colores del libro se ven como en Excel.
const PAPER = "#ffffff";
const GRID_LINE = "#e1e3e5";
const FROZEN_LINE = "#8a9296";
// Hasta cuántas columnas fuera de la vista se busca un texto que entre en ella.
const REACH = 30;

export interface Scene extends View {
  store: CellStore;
  styles: StyleView[];
}

export function paintSheet(canvas: HTMLCanvasElement, scene: Scene): Pane[] {
  const panes = panesOf(scene);
  const pen = canvas.getContext("2d");
  if (pen === null) {
    return panes;
  }
  const { width, height } = scene;
  fitCanvas(canvas, pen, width, height);
  pen.textBaseline = "middle";
  pen.fillStyle = PAPER;
  pen.fillRect(0, 0, width, height);
  for (const pane of panes) {
    clipped(pen, pane.columns, pane.rows, () => new PanePainter(pen, scene, pane).paint());
  }
  paintFrozenLines(pen, scene, panes);
  paintHeaders(pen, panes);
  return panes;
}

function fitCanvas(
  canvas: HTMLCanvasElement,
  pen: CanvasRenderingContext2D,
  width: number,
  height: number,
): void {
  const scale = window.devicePixelRatio;
  const [realWidth, realHeight] = [Math.round(width * scale), Math.round(height * scale)];
  // Cambiar el tamaño borra el canvas y cuesta: solo si de verdad cambió.
  if (canvas.width !== realWidth || canvas.height !== realHeight) {
    canvas.width = realWidth;
    canvas.height = realHeight;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
  }
  pen.setTransform(scale, 0, 0, scale, 0, 0);
}

type Range = Pick<Strip, "from" | "to">;

function clipped(
  pen: CanvasRenderingContext2D,
  across: Range,
  down: Range,
  paint: () => void,
): void {
  pen.save();
  pen.beginPath();
  pen.rect(across.from, down.from, across.to - across.from, down.to - down.from);
  pen.clip();
  paint();
  pen.restore();
}

/** Pinta un panel por capas: cuadrícula, rellenos, bordes y textos. */
class PanePainter {
  private readonly area: Area;
  private readonly merged: Area[];
  // Las celdas a la vista que tapa una combinada.
  private readonly covered = new Map<string, Area>();
  private readonly rowStyles = new Map<number, number>();
  private readonly columnStyles = new Map<number, number>();

  constructor(
    private readonly pen: CanvasRenderingContext2D,
    private readonly scene: Scene,
    private readonly pane: Pane,
  ) {
    const { layout } = scene;
    const area = areaOf(pane);
    this.area = area;
    this.merged = layout.merged.filter((item) => overlaps(item, area));
    for (const item of this.merged) {
      for (
        let row = Math.max(item.top, area.top);
        row <= Math.min(item.bottom, area.bottom);
        row++
      ) {
        const last = Math.min(item.right, area.right);
        for (let column = Math.max(item.left, area.left); column <= last; column++) {
          this.covered.set(`${row},${column}`, item);
        }
      }
    }
    for (const [bands, found, first, last] of [
      [layout.row_styles, this.rowStyles, area.top, area.bottom],
      [layout.column_styles, this.columnStyles, area.left, area.right],
    ] as const) {
      for (const band of bands) {
        for (let i = Math.max(band.first, first); i <= Math.min(band.last, last); i++) {
          found.set(i, band.style);
        }
      }
    }
  }

  paint(): void {
    if (this.scene.layout.shows_grid) {
      this.paintGrid();
    }
    this.paintFills();
    this.paintBorders();
    this.paintTexts();
  }

  private styleAt(row: number, column: number): StyleView | undefined {
    const index =
      this.scene.store.get(row, column)?.style ??
      this.rowStyles.get(row) ??
      this.columnStyles.get(column) ??
      0;
    return this.scene.styles[index];
  }

  private boxOf(area: Area): Box {
    const { rows, columns } = this.scene;
    const left = columns.start(area.left) + this.pane.columns.shift;
    const top = rows.start(area.top) + this.pane.rows.shift;
    const right = columns.start(area.right) + columns.size(area.right) + this.pane.columns.shift;
    const bottom = rows.start(area.bottom) + rows.size(area.bottom) + this.pane.rows.shift;
    return { left, top, width: right - left, height: bottom - top };
  }

  private paintGrid(): void {
    const { pen, pane } = this;
    pen.strokeStyle = GRID_LINE;
    pen.lineWidth = 1;
    pen.beginPath();
    // El medio píxel deja la línea nítida.
    for (const { start, size } of pane.columns.spots) {
      pen.moveTo(start + size - 0.5, pane.rows.from);
      pen.lineTo(start + size - 0.5, pane.rows.to);
    }
    for (const { start, size } of pane.rows.spots) {
      pen.moveTo(pane.columns.from, start + size - 0.5);
      pen.lineTo(pane.columns.to, start + size - 0.5);
    }
    pen.stroke();
  }

  /** Las celdas a la vista que no tapa una combinada. */
  private eachCell(visit: (row: Spot, column: Spot, area: Area | undefined) => void): void {
    for (const row of this.pane.rows.spots) {
      for (const column of this.pane.columns.spots) {
        visit(row, column, this.covered.get(`${row.index},${column.index}`));
      }
    }
  }

  private paintFills(): void {
    this.eachCell((row, column, area) => {
      if (area === undefined) {
        const box = { left: column.start, top: row.start, width: column.size, height: row.size };
        this.paintFill(this.styleAt(row.index, column.index), box);
      }
    });
    for (const area of this.merged) {
      const box = this.boxOf(area);
      // Una combinada no deja ver la cuadrícula de dentro.
      this.pen.fillStyle = PAPER;
      this.pen.fillRect(box.left, box.top, box.width - 1, box.height - 1);
      this.paintFill(this.styleAt(area.top, area.left), box);
    }
  }

  private paintFill(style: StyleView | undefined, box: Box): void {
    if (style === undefined || (style.fill === null && style.gradient === null)) {
      return;
    }
    this.pen.fillStyle = style.gradient === null ? style.fill! : gradientOf(this.pen, style, box);
    // El relleno tapa las cuatro líneas de la cuadrícula que rodean la celda.
    this.pen.fillRect(box.left - 1, box.top - 1, box.width + 1, box.height + 1);
  }

  private paintBorders(): void {
    const borders = new Borders();
    this.eachCell((row, column, area) => {
      const style = this.styleAt(row.index, column.index);
      if (style === undefined) {
        return;
      }
      const [right, bottom] = [column.start + column.size, row.start + row.size];
      // De una combinada solo se ven los bordes de fuera.
      if (area === undefined || area.left === column.index) {
        borders.vertical(style.left, column.start, row.start, bottom);
      }
      if (area === undefined || area.right === column.index) {
        borders.vertical(style.right, right, row.start, bottom);
      }
      if (area === undefined || area.top === row.index) {
        borders.horizontal(style.top, row.start, column.start, right);
      }
      if (area === undefined || area.bottom === row.index) {
        borders.horizontal(style.bottom, bottom, column.start, right);
      }
    });
    borders.paint(this.pen);
  }

  private paintTexts(): void {
    this.eachCell((row, column, area) => {
      if (area === undefined) {
        this.paintCell(row.index, column.index);
      }
    });
    for (const area of this.merged) {
      this.paintCell(area.top, area.left, area);
    }
    for (const { index } of this.pane.rows.spots) {
      this.paintIncoming(index, this.area.left, -1);
      this.paintIncoming(index, this.area.right, 1);
    }
  }

  private paintCell(row: number, column: number, merged?: Area): void {
    const cell = this.scene.store.get(row, column);
    const style = cell && this.scene.styles[cell.style];
    if (cell === undefined || style === undefined || cell.kind === "empty") {
      return;
    }
    const box = this.boxOf(merged ?? { top: row, left: column, bottom: row, right: column });
    // Una combinada no se sale de su sitio.
    const free = merged ? () => 0 : this.freeSpace(row, column);
    paintText(this.pen, cell, style, box, free);
  }

  /** El texto de la celda ocupada más cercana fuera de la vista, que puede entrar en ella. */
  private paintIncoming(row: number, edge: number, step: 1 | -1): void {
    const { store, columns } = this.scene;
    if (!this.isFree(row, edge)) {
      return;
    }
    const end = Math.min(Math.max(edge + step * REACH, 1), columns.count);
    for (let column = edge + step; step < 0 ? column >= end : column <= end; column += step) {
      if (!this.isFree(row, column)) {
        if (store.get(row, column)?.kind === "text") {
          this.paintCell(row, column);
        }
        return;
      }
    }
  }

  private isFree(row: number, column: number): boolean {
    return this.scene.store.isEmpty(row, column) && !this.covered.has(`${row},${column}`);
  }

  private freeSpace(row: number, column: number): FreeSpace {
    const { columns } = this.scene;
    return (side, wanted) => {
      const step = side === "left" ? -1 : 1;
      let found = 0;
      let next = column + step;
      while (found < wanted && next >= 1 && next <= columns.count && this.isFree(row, next)) {
        found += columns.size(next);
        next += step;
      }
      return found;
    };
  }
}

function overlaps(one: Area, other: Area): boolean {
  return (
    one.top <= other.bottom &&
    one.bottom >= other.top &&
    one.left <= other.right &&
    one.right >= other.left
  );
}

function gradientOf(pen: CanvasRenderingContext2D, style: StyleView, box: Box): CanvasGradient {
  const { degrees, stops } = style.gradient!;
  const angle = (degrees * Math.PI) / 180;
  const [across, down] = [Math.cos(angle), Math.sin(angle)];
  // La mitad de lo que mide la celda en esa dirección.
  const reach = (Math.abs(across) * box.width + Math.abs(down) * box.height) / 2;
  const [x, y] = [box.left + box.width / 2, box.top + box.height / 2];
  const gradient = pen.createLinearGradient(
    x - across * reach,
    y - down * reach,
    x + across * reach,
    y + down * reach,
  );
  for (const [at, color] of stops) {
    gradient.addColorStop(at, color);
  }
  return gradient;
}

function paintFrozenLines(pen: CanvasRenderingContext2D, scene: Scene, panes: Pane[]): void {
  const { frozen_rows: rows, frozen_columns: columns } = scene.layout;
  const { rows: down, columns: across } = panes[0];
  pen.fillStyle = FROZEN_LINE;
  if (rows > 0) {
    pen.fillRect(0, down.to - 1, scene.width, 1);
  }
  if (columns > 0) {
    pen.fillRect(across.to - 1, 0, 1, scene.height);
  }
}

function paintHeaders(pen: CanvasRenderingContext2D, panes: Pane[]): void {
  const theme = getComputedStyle(document.documentElement);
  const colors = {
    fill: theme.getPropertyValue("--color-background"),
    line: theme.getPropertyValue("--color-border"),
    text: theme.getPropertyValue("--color-text-muted"),
  };
  pen.font = HEAD_FONT;
  pen.textAlign = "center";
  const box = (left: number, top: number, width: number, height: number, text: string) => {
    pen.fillStyle = colors.fill;
    pen.fillRect(left, top, width, height);
    pen.strokeStyle = colors.line;
    pen.strokeRect(left - 0.5, top - 0.5, width, height);
    pen.fillStyle = colors.text;
    pen.fillText(text, left + width / 2, top + height / 2 + 0.5);
  };
  for (const rows of new Set(panes.map((pane) => pane.rows))) {
    clipped(pen, { from: 0, to: HEAD_WIDTH }, rows, () => {
      rows.spots.forEach(({ index, start, size }) => box(0, start, HEAD_WIDTH, size, `${index}`));
    });
  }
  for (const columns of new Set(panes.map((pane) => pane.columns))) {
    clipped(pen, columns, { from: 0, to: HEAD_HEIGHT }, () => {
      columns.spots.forEach(({ index, start, size }) =>
        box(start, 0, size, HEAD_HEIGHT, columnLetters(index)),
      );
    });
  }
  pen.textAlign = "left";
  box(0, 0, HEAD_WIDTH, HEAD_HEIGHT, "");
}
