import { describe, expect, it } from "vitest";
import type { Area, CellView, SheetLayout, StyleView } from "../../api/types";
import { Axis } from "./axis";
import { CellStore } from "./cellStore";
import { paintSheet } from "./paintSheet";
import { HEAD_WIDTH } from "./panes";

const PLAIN: StyleView = {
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
  shows_grid: true,
};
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
  let rect: [number, number] = [0, 0];
  const pen = {
    fillStyle: "",
    measureText: (text: string) => ({ width: text.length * LETTER }),
    rect: (left: number, _top: number, width: number) => (rect = [left, left + width]),
    fillText: (text: string, left: number) => texts.push({ text, left, clip: rect }),
    fillRect: () => fills.push(pen.fillStyle),
  };
  const silent = new Proxy(pen, {
    get: (target, name) => (name in target ? target[name as keyof typeof pen] : () => {}),
  });
  return { pen: silent as unknown as CanvasRenderingContext2D, texts, fills };
}

const cell = (row: number, column: number, more: Partial<CellView> = {}): CellView => ({
  row,
  column,
  text: "x",
  kind: "text",
  style: 0,
  color: null,
  fill: null,
  ...more,
});

async function paint(
  cells: CellView[],
  layout: Partial<SheetLayout> = {},
  styles: Partial<StyleView>[] = [],
  scrollLeft = 0,
) {
  const store = new CellStore((area: Area) => Promise.resolve(area.top === 1 ? cells : []));
  await new Promise<void>((done) => {
    store.subscribe(done);
    store.request({ top: 1, left: 1, bottom: 1, right: 1 });
  });
  const { pen, texts, fills } = fakePen();
  const canvas = document.createElement("canvas");
  canvas.getContext = (() => pen) as unknown as typeof canvas.getContext;
  paintSheet(canvas, {
    rows: new Axis(10, 20, []),
    columns: new Axis(10, 50, []),
    layout: { ...LAYOUT, ...layout },
    styles: [PLAIN, ...styles.map((style) => ({ ...PLAIN, ...style }))],
    store,
    scrollTop: 0,
    scrollLeft,
    width: HEAD_WIDTH + 200,
    height: 150,
  });
  const find = (text: string) => texts.find((item) => item.text === text);
  return { find, texts, fills };
}

describe("paintSheet", () => {
  it("un texto largo ocupa las vecinas vacías y se corta en la primera ocupada", async () => {
    const { find } = await paint([cell(1, 1, { text: "abcdefghijklmno" }), cell(1, 3)]);
    expect(find("abcdefghijklmno")?.clip).toEqual([HEAD_WIDTH, HEAD_WIDTH + 100 - 1]);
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
