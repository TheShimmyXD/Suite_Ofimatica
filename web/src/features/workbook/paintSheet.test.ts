import { describe, expect, it } from "vitest";
import type { Area, CellRun, CellView, SheetLayout, Spot } from "../../api/types";
import { Axis } from "./axis";
import { CellStore } from "./cellStore";
import { isInSight, paintSheet, type Scene } from "./paintSheet";
import { HEAD_HEIGHT, HEAD_WIDTH, panesOf } from "./panes";
import { PictureStore } from "./pictureStore";
import type { SheetStyle } from "./zoom";

const PLAIN: SheetStyle = {
  family: "Calibri",
  size: 15,
  line: 20,
  bold: false,
  italic: false,
  strike: false,
  underline: null,
  color: null,
  fill: null,
  gradient: null,
  left: null,
  right: null,
  top: null,
  bottom: null,
  horizontal: null,
  vertical: null,
  wrap: false,
  shrink: false,
  indent: 0,
  points: 11,
  number_format: "General",
  scale: 1,
};
const LAYOUT: SheetLayout = {
  rows: 10,
  columns: 10,
  row_size: 20,
  column_size: 50,
  row_bands: [],
  column_bands: [],
  merged: [],
  row_styles: [],
  column_styles: [],
  frozen_rows: 0,
  frozen_columns: 0,
  zoom: 100,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
const PICTURES = new PictureStore(() => Promise.reject(new Error()));
const LETTER = 10;

interface Text {
  text: string;
  left: number;
  /** El recorte vigente: de qué píxel a qué píxel. */
  clip: [number, number];
}

/** Un lápiz que anota textos y rellenos. Cada letra mide 10. */
function fakePen() {
  const texts: Text[] = [];
  const fills: string[] = [];
  /** Donde empieza cada trazo, con su color. */
  const starts: [string, number, number][] = [];
  let rect: [number, number] = [0, 0];
  const pen = {
    fillStyle: "",
    measureText: (text: string) => ({ width: text.length * LETTER }),
    rect: (left: number, _top: number, width: number) => (rect = [left, left + width]),
    fillText: (text: string, left: number) => texts.push({ text, left, clip: rect }),
    fillRect: () => fills.push(pen.fillStyle),
    moveTo: (left: number, top: number) => starts.push([pen.fillStyle, left, top]),
  };
  const silent = new Proxy(pen, {
    get: (target, name) => (name in target ? target[name as keyof typeof pen] : () => {}),
  });
  return { pen: silent as unknown as CanvasRenderingContext2D, texts, fills, starts };
}

const cell = (row: number, column: number, more: Partial<CellView> = {}): CellView => ({
  row,
  column,
  text: "x",
  kind: "text",
  style: 0,
  color: null,
  fill: null,
  runs: [],
  look: null,
  bar: null,
  ...more,
});

const run = (text: string, more: Partial<CellRun> = {}): CellRun => ({
  text,
  family: "Calibri",
  size: 15,
  line: 20,
  bold: false,
  italic: false,
  strike: false,
  underline: null,
  color: null,
  script: null,
  ...more,
});

async function paint(
  cells: CellView[],
  layout: Partial<SheetLayout> = {},
  styles: Partial<SheetStyle>[] = [],
  scrollLeft = 0,
  noted: Spot[] = [],
) {
  const store = new CellStore((area: Area) => Promise.resolve(area.top === 1 ? cells : []));
  if (cells.length > 0) {
    await new Promise<void>((done) => {
      store.subscribe(() => done());
      store.request({ top: 1, left: 1, bottom: 1, right: 1 });
    });
  }
  const { pen, texts, fills, starts } = fakePen();
  const canvas = document.createElement("canvas");
  canvas.getContext = (() => pen) as unknown as typeof canvas.getContext;
  paintSheet(canvas, {
    rows: new Axis(10, 20, []),
    columns: new Axis(10, 50, []),
    layout: { ...LAYOUT, ...layout },
    styles: [PLAIN, ...styles.map((style) => ({ ...PLAIN, ...style }))],
    store,
    pictures: PICTURES,
    noted,
    scale: 1,
    scrollTop: 0,
    scrollLeft,
    width: HEAD_WIDTH + 200,
    height: 150,
  });
  const find = (text: string) => texts.find((item) => item.text === text);
  return { find, texts, fills, starts };
}

describe("paintSheet", () => {
  it("un texto largo ocupa las vecinas vacías y se corta en la primera ocupada", async () => {
    const { find } = await paint([cell(1, 1, { text: "abcdefghijklmno" }), cell(1, 3)]);
    expect(find("abcdefghijklmno")?.clip).toEqual([HEAD_WIDTH, HEAD_WIDTH + 100 - 1]);
  });

  it("la marca de una nota va en la esquina de su celda o de su combinada, si se ve", async () => {
    const merged = [{ top: 2, left: 1, bottom: 3, right: 2 }];
    const noted = [
      { row: 1, column: 1 },
      { row: 2, column: 1 },
      { row: 1, column: 9 },
    ];
    const { starts } = await paint([], { merged }, [], 0, noted);
    // Mide 6 y no tapa la línea de la derecha.
    expect(starts.filter(([color]) => color === "#ff0000")).toEqual([
      ["#ff0000", HEAD_WIDTH + 50 - 7, HEAD_HEIGHT],
      ["#ff0000", HEAD_WIDTH + 100 - 7, HEAD_HEIGHT + 20],
    ]);
  });

  it("una vecina con estilo pero sin contenido cuenta como vacía", async () => {
    const empty = cell(1, 2, { text: "", kind: "empty" });
    const { find } = await paint([cell(1, 1, { text: "abcdefgh" }), empty]);
    expect(find("abcdefgh")?.clip[1]).toBe(HEAD_WIDTH + 100 - 1);
  });

  it("un texto que empieza fuera de la vista entra en ella", async () => {
    const { find } = await paint([cell(1, 1, { text: "abcdefghijklmno" })], {}, [], 60);
    expect(find("abcdefghijklmno")?.left).toBe(HEAD_WIDTH - 60 + 3);
  });

  it("una combinada pinta su primera celda en todo el ancho y tapa las demás", async () => {
    const merged = [{ top: 1, left: 1, bottom: 2, right: 3 }];
    const { find } = await paint(
      [cell(1, 1, { text: "título", style: 1 }), cell(2, 2, { text: "tapada" })],
      { merged },
      [{ horizontal: "center" }],
    );
    expect(find("título")?.left).toBe(HEAD_WIDTH + (150 - 1 - 60) / 2);
    expect(find("tapada")).toBeUndefined();
  });

  it("el formato contable separa el signo del número", async () => {
    const { find } = await paint([cell(1, 1, { text: "$5", kind: "number", fill: [1, " "] })]);
    expect(find("$")?.left).toBe(HEAD_WIDTH + 3);
    expect(find("5")?.left).toBe(HEAD_WIDTH + 50 - 3 - LETTER);
  });

  it("un texto con varios formatos va tramo a tramo y también ocupa la vecina vacía", async () => {
    const runs = [run("abc"), run("defg", { bold: true })];
    const { find } = await paint([cell(1, 1, { text: "abcdefg", runs })]);
    expect(find("abc")).toEqual({
      text: "abc",
      left: HEAD_WIDTH + 3,
      clip: [HEAD_WIDTH, HEAD_WIDTH + 99],
    });
    expect(find("defg")?.left).toBe(HEAD_WIDTH + 3 + 30);
  });

  it("los tramos siguen la alineación y se parten en líneas", async () => {
    const runs = [run("ab "), run("cd")];
    const right = await paint([cell(1, 1, { text: "ab cd", runs, style: 1 })], {}, [
      { horizontal: "right" },
    ]);
    // Son 50 píxeles y caben 45: al ajustar, "cd" baja de línea.
    expect(right.find("cd")?.left).toBe(HEAD_WIDTH + 50 - 3 - 20);
    const wrapped = await paint([cell(1, 1, { text: "ab cd", runs, style: 1 })], {}, [
      { wrap: true },
    ]);
    expect(wrapped.find("cd")?.left).toBe(HEAD_WIDTH + 3);
  });

  it("el formato condicional manda sobre el estilo de la celda", async () => {
    const look = { ...PLAIN, fill: "#ffc7ce", horizontal: "right" };
    const { fills, find } = await paint([cell(1, 1, { style: 1, look })], {}, [
      { fill: "#92d050" },
    ]);
    expect(fills).toContain("#ffc7ce");
    expect(fills).not.toContain("#92d050");
    expect(find("x")?.left).toBe(HEAD_WIDTH + 50 - 3 - LETTER);
  });

  it("la barra va encima del relleno y debajo del texto", async () => {
    const bar = {
      origin: 0,
      share: 1,
      backwards: false,
      color: "#638ec6",
      gradient: false,
      border: null,
      axis: null,
      right_to_left: false,
    };
    const { fills } = await paint([cell(1, 1, { style: 1, bar, color: "#123456" })], {}, [
      { fill: "#92d050" },
    ]);
    expect(fills.indexOf("#638ec6")).toBeGreaterThan(fills.indexOf("#92d050"));
  });

  it("la fila o la columna da el relleno donde no hay celda", async () => {
    const bands = { row_styles: [{ first: 2, last: 2, style: 1 }] };
    const { fills } = await paint([], bands, [{ fill: "#fff2cc" }]);
    // Una vez por cada columna a la vista.
    expect(fills.filter((fill) => fill === "#fff2cc")).toHaveLength(5);
  });

  it("con columnas fijas, la fija se ve aunque la hoja se desplace", async () => {
    const { find } = await paint([cell(1, 1, { text: "fija" })], { frozen_columns: 1 }, [], 100);
    expect(find("fija")?.left).toBe(HEAD_WIDTH + 3);
  });
});

describe("al desplazar", () => {
  // 20 filas de 20 píxeles; se ven 10.
  const cells = Array.from({ length: 20 }, (_, i) => cell(i + 1, 1, { text: `fila ${i + 1}` }));
  const size = { width: HEAD_WIDTH + 200, height: HEAD_HEIGHT + 200 };

  async function scroll(change: Partial<Scene>, frozen_rows = 0) {
    const store = new CellStore((area: Area) => Promise.resolve(area.left === 1 ? cells : []));
    await new Promise<void>((done) => {
      store.subscribe(() => done());
      store.request({ top: 1, left: 1, bottom: 1, right: 1 });
    });
    const layout = { ...LAYOUT, rows: 20, frozen_rows };
    const axes = { rows: new Axis(20, 20, []), columns: new Axis(10, 50, []) };
    const start = {
      ...axes,
      layout,
      styles: [PLAIN],
      store,
      pictures: PICTURES,
      noted: [] as Spot[],
      scale: 1,
      scrollTop: 0,
      scrollLeft: 0,
      ...size,
    };
    const { pen, texts } = fakePen();
    const copies: number[][] = [];
    Object.assign(pen, { drawImage: (_: unknown, ...sides: number[]) => copies.push(sides) });
    const canvas = document.createElement("canvas");
    canvas.getContext = (() => pen) as unknown as typeof canvas.getContext;
    paintSheet(canvas, start);
    texts.length = 0;
    paintSheet(canvas, { ...start, ...change }, start);
    return {
      copies,
      rows: texts.map(({ text }) => text).filter((text) => text.startsWith("fila")),
    };
  }

  it("corre lo pintado y solo pinta las filas nuevas", async () => {
    const { copies, rows } = await scroll({ scrollTop: 40 });
    const [left, top] = [HEAD_WIDTH, HEAD_HEIGHT];
    expect(copies).toEqual([[left, top + 40, 200, 160, left, top, 200, 160]]);
    // La 10 y la 13 solo tocan la franja: su borde puede salirse hasta ella.
    expect(rows).toEqual(["fila 10", "fila 11", "fila 12", "fila 13"]);
  });

  it("la fila fija no se corre", async () => {
    const { copies } = await scroll({ scrollTop: 40 }, 1);
    expect(copies).toHaveLength(1);
    expect(copies[0][1]).toBe(HEAD_HEIGHT + 20 + 40);
  });

  it("un salto más largo que la vista o un cambio de estilos pintan todo", async () => {
    expect(await scroll({ scrollTop: 200 })).toMatchObject({ copies: [], rows: { length: 10 } });
    const restyled = await scroll({ scrollTop: 40, styles: [PLAIN] });
    expect(restyled).toMatchObject({ copies: [], rows: { length: 11 } });
    // Una nota nueva también: su marca puede caer en lo que solo se correría.
    const marked = await scroll({ scrollTop: 40, noted: [{ row: 5, column: 1 }] });
    expect(marked.copies).toEqual([]);
  });

  it("solo repinta por un bloque que se ve, entra en la vista o es de una combinada", () => {
    const layout = { ...LAYOUT, rows: 500, merged: [{ top: 1, left: 1, bottom: 200, right: 1 }] };
    const axes = { rows: new Axis(500, 20, []), columns: new Axis(100, 50, []) };
    const panes = panesOf({ ...axes, layout, scrollTop: 2000, scrollLeft: 0, ...size });
    const block = (top: number, left: number) => ({
      top,
      left,
      bottom: top + 63,
      right: left + 15,
    });
    expect(isInSight(block(65, 1), layout, panes)).toBe(true);
    expect(isInSight(block(65, 17), layout, panes)).toBe(true);
    expect(isInSight(block(1, 1), layout, panes)).toBe(true);
    expect(isInSight(block(129, 1), layout, panes)).toBe(false);
    expect(isInSight(block(65, 49), layout, panes)).toBe(false);
  });
});
