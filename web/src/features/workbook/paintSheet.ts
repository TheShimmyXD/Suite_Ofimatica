// Dibuja en el canvas la parte de la hoja que se ve.
import type { Area, SheetLayout, Spot as Cell } from "../../api/types";
import { columnLetters } from "../../shared/references";
import type { CellStore } from "./cellStore";
import { gradientOf } from "./gradient";
import { paintBar } from "./paintBar";
import { Borders } from "./paintBorders";
import { paintDrawings } from "./paintDrawings";
import { paintRuns } from "./paintRuns";
import { paintText, type Box, type FreeSpace } from "./paintText";
import {
  areaOf,
  boxOf,
  HEAD_HEIGHT,
  HEAD_WIDTH,
  narrow,
  panesOf,
  SPILL,
  type Pane,
  type Spot,
  type Strip,
  type View,
} from "./panes";
import type { PictureStore } from "./pictureStore";
import { overlaps } from "./selection";
import { scaledLook, type SheetStyle } from "./zoom";

const HEAD_LETTER = 12;
const HEAD_FAMILY = '"Ubuntu Sans", system-ui, sans-serif';
// La hoja es blanca también en el tema oscuro: los colores del libro se ven como en Excel.
const PAPER = "#ffffff";
const GRID_LINE = "#e1e3e5";
const FROZEN_LINE = "#8a9296";
// La marca de una celda con nota, medida en Excel.
const NOTE_MARK = "#ff0000";
const NOTE_MARK_SIZE = 6;
// Hasta cuántas columnas fuera de la vista se busca un texto que entre en ella.
const REACH = 30;

export interface Scene extends View {
  store: CellStore;
  styles: SheetStyle[];
  pictures: PictureStore;
  /** Las celdas con nota. */
  noted: Cell[];
  /** El zoom: 1 es el 100 %. Lo demás ya viene multiplicado. */
  scale: number;
}

/**
 * Pinta lo que se ve. Con la escena de antes, si solo cambió el desplazamiento, corre lo que ya
 * está pintado y pinta la franja nueva.
 */
export function paintSheet(
  canvas: HTMLCanvasElement,
  scene: Scene,
  before: Scene | null = null,
): Pane[] {
  const panes = panesOf(scene);
  const pen = canvas.getContext("2d");
  if (pen === null) {
    return panes;
  }
  const { width, height } = scene;
  const erased = fitCanvas(canvas, pen, width, height);
  pen.textBaseline = "middle";
  const old = before !== null && !erased && onlyScrolled(before, scene) ? panesOf(before) : null;
  const pieces = panes.flatMap((pane, i) => (old === null ? [pane] : slide(pen, pane, old[i])));
  for (const { columns, rows } of pieces) {
    clipped(pen, columns, rows, () => {
      pen.fillStyle = PAPER;
      pen.fillRect(columns.from, rows.from, columns.to - columns.from, rows.to - rows.from);
      new PanePainter(pen, scene, { columns, rows }).paint();
      paintDrawings(pen, scene, { columns, rows }, scene.pictures);
    });
  }
  paintFrozenLines(pen, scene, panes);
  paintHeaders(pen, panes, scene.scale);
  return panes;
}

/** Si lo que llegó puede cambiar lo que se ve: un texto entra desde columnas vecinas. */
export function isInSight(block: Area, layout: SheetLayout, panes: Pane[]): boolean {
  return panes.map(areaOf).some((area) => {
    const near = { ...area, left: area.left - REACH, right: area.right + REACH };
    // El contenido de una combinada está en su primera celda, que puede quedar lejos.
    const origins = layout.merged.filter((item) => overlaps(item, area));
    return (
      overlaps(block, near) ||
      origins.some(({ top, left }) => overlaps(block, { top, left, bottom: top, right: left }))
    );
  });
}

function onlyScrolled(before: Scene, scene: Scene): boolean {
  const same = [
    "rows",
    "columns",
    "layout",
    "styles",
    "store",
    "noted",
    "width",
    "height",
  ] as const;
  // Con una escala como 1,25 lo corrido no cae en píxeles enteros y se vería borroso.
  return Number.isInteger(window.devicePixelRatio) && same.every((k) => before[k] === scene[k]);
}

/** Corre lo pintado de un panel hasta su sitio nuevo y devuelve las franjas que faltan. */
function slide(pen: CanvasRenderingContext2D, pane: Pane, old: Pane): Pane[] {
  const { columns, rows } = pane;
  const [across, down] = [columns.shift - old.columns.shift, rows.shift - old.rows.shift];
  const width = columns.to - columns.from - Math.abs(across);
  const height = rows.to - rows.from - Math.abs(down);
  if (across === 0 && down === 0) {
    return [];
  }
  if (width <= 0 || height <= 0) {
    return [pane];
  }
  const [left, top] = [columns.from + Math.max(-across, 0), rows.from + Math.max(-down, 0)];
  const [x, y, w, h] = [left, top, width, height].map((side) => side * window.devicePixelRatio);
  pen.drawImage(pen.canvas, x, y, w, h, left + across, top + down, width, height);
  const strips: Pane[] = [];
  if (down !== 0) {
    strips.push({ columns, rows: uncovered(rows, down) });
  }
  if (across !== 0) {
    strips.push({ columns: uncovered(columns, across), rows });
  }
  return strips;
}

/** Lo que queda sin pintar tras correr el tramo, y un poco más: lo que se sale de su celda. */
function uncovered(strip: Strip, moved: number): Strip {
  return moved < 0
    ? narrow(strip, strip.to + moved - SPILL, strip.to)
    : narrow(strip, strip.from, strip.from + moved + SPILL);
}

/** Pone el canvas a la medida. Devuelve si hubo que cambiarla, que lo borra. */
export function fitCanvas(
  canvas: HTMLCanvasElement,
  pen: CanvasRenderingContext2D,
  width: number,
  height: number,
): boolean {
  const scale = window.devicePixelRatio;
  const [realWidth, realHeight] = [Math.round(width * scale), Math.round(height * scale)];
  // Cambiar el tamaño borra el canvas y cuesta: solo si de verdad cambió.
  const erased = canvas.width !== realWidth || canvas.height !== realHeight;
  if (erased) {
    canvas.width = realWidth;
    canvas.height = realHeight;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
  }
  pen.setTransform(scale, 0, 0, scale, 0, 0);
  return erased;
}

type Range = Pick<Strip, "from" | "to">;

export function clipped(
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

/** Pinta un panel por capas: cuadrícula, rellenos y barras, bordes y textos. */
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
    this.paintNoteMarks();
  }

  /** El triángulo de la esquina, por dentro de la celda o de su combinada. */
  private paintNoteMarks(): void {
    const { pen, scene, area } = this;
    const side = Math.max(Math.round(NOTE_MARK_SIZE * scene.scale), 2);
    for (const { row, column } of scene.noted) {
      const cell = { top: row, left: column, bottom: row, right: column };
      const whole = this.merged.find((item) => overlaps(item, cell)) ?? cell;
      if (!overlaps(whole, area)) {
        continue;
      }
      const { left, top, width, height } = this.boxOf(whole);
      if (width === 0 || height === 0) {
        continue;
      }
      const right = left + width - 1;
      pen.fillStyle = NOTE_MARK;
      pen.beginPath();
      pen.moveTo(right - side, top);
      pen.lineTo(right, top);
      pen.lineTo(right, top + side);
      pen.fill();
    }
  }

  private styleAt(row: number, column: number): SheetStyle | undefined {
    const cell = this.scene.store.get(row, column);
    if (cell?.look) {
      return scaledLook(cell.look, this.scene.scale);
    }
    const index = cell?.style ?? this.rowStyles.get(row) ?? this.columnStyles.get(column) ?? 0;
    return this.scene.styles[index];
  }

  private boxOf(area: Area): Box {
    return boxOf(this.scene, this.pane, area);
  }

  private paintGrid(): void {
    const { pen, pane } = this;
    const { columns, rows } = pane;
    pen.fillStyle = GRID_LINE;
    // Rectángulos y no trazos: un trazo largo sale con una costura a mitad de camino.
    for (const { start, size } of columns.spots) {
      pen.fillRect(start + size - 1, rows.from, 1, rows.to - rows.from);
    }
    for (const { start, size } of rows.spots) {
      pen.fillRect(columns.from, start + size - 1, columns.to - columns.from, 1);
    }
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
        this.paintBar(row.index, column.index, box);
      }
    });
    for (const area of this.merged) {
      const box = this.boxOf(area);
      // Una combinada no deja ver la cuadrícula de dentro.
      this.pen.fillStyle = PAPER;
      this.pen.fillRect(box.left, box.top, box.width - 1, box.height - 1);
      this.paintFill(this.styleAt(area.top, area.left), box);
      this.paintBar(area.top, area.left, box);
    }
  }

  private paintFill(style: SheetStyle | undefined, box: Box): void {
    if (style === undefined || (style.fill === null && style.gradient === null)) {
      return;
    }
    this.pen.fillStyle =
      style.gradient === null ? style.fill! : gradientOf(this.pen, style.gradient, box);
    // El relleno tapa las cuatro líneas de la cuadrícula que rodean la celda.
    this.pen.fillRect(box.left - 1, box.top - 1, box.width + 1, box.height + 1);
  }

  private paintBar(row: number, column: number, box: Box): void {
    const bar = this.scene.store.get(row, column)?.bar;
    if (bar) {
      paintBar(this.pen, bar, box);
    }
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
    const style = cell && this.styleAt(row, column);
    if (cell === undefined || style === undefined || cell.kind === "empty") {
      return;
    }
    const box = this.boxOf(merged ?? { top: row, left: column, bottom: row, right: column });
    // Una combinada no se sale de su sitio.
    const free = merged ? () => 0 : this.freeSpace(row, column);
    if (cell.runs.length > 0) {
      paintRuns(this.pen, cell, style, box, free, this.scene.styles[0].line);
    } else {
      paintText(this.pen, cell, style, box, free);
    }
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

function paintHeaders(pen: CanvasRenderingContext2D, panes: Pane[], scale: number): void {
  const theme = getComputedStyle(document.documentElement);
  const colors = {
    fill: theme.getPropertyValue("--color-background"),
    line: theme.getPropertyValue("--color-border"),
    text: theme.getPropertyValue("--color-text-muted"),
  };
  // Los encabezados no crecen con el zoom; al alejar, su letra se encoge para caber en la fila.
  pen.font = `${HEAD_LETTER * Math.min(scale, 1)}px ${HEAD_FAMILY}`;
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
