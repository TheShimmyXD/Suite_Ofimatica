import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { Area, BookView, Edited, SheetLayout } from "./api/types";
import { MOST_COLUMNS, MOST_ROWS } from "./features/workbook/axis";
import { columnLetters, columnNumber } from "./shared/references";
import { HELPS, measuredCases, type Case, type Seen } from "./test/excelHelps";
import { sendKeys } from "./test/sendKeys";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

// Las hojas de helping.xlsx.
const SHEETS = ["Hoja1", "Mi hoja", "Sumas", "Filtro"];
const STATE = { unsaved: false, can_undo: false, can_redo: false };
const BOOK: BookView = {
  name: "helping.xlsx",
  path: "/tmp/helping.xlsx",
  is_new: false,
  tabs: SHEETS.map((name, index) => ({ index, name, has_cells: true, color: null })),
  hidden: [],
  state: STATE,
};
const LAYOUT: SheetLayout = {
  rows: 60,
  columns: 23,
  row_size: 20,
  column_size: 64,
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
const MERGED = [{ top: 5, left: 4, bottom: 6, right: 5 }];
const CHANGE: Edited = {
  sheets: [],
  sheet: 0,
  area: { top: 1, left: 1, bottom: 1, right: 1 },
  styles: 0,
  resized: false,
  book: null,
  state: STATE,
};

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const editor = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Celda" });
const options = () => screen.queryAllByRole("option");
const spotOf = (row: number, column: number) => ({
  clientX: 48 + (column - 0.5) * 64,
  clientY: 22 + (row - 0.5) * 20,
});
const click = (row: number, column: number, more = {}) => {
  fireEvent.pointerDown(screen.getByTestId("grid"), { ...spotOf(row, column), ...more });
  fireEvent.pointerUp(screen.getByTestId("grid"));
};
const nameOf = ({ top, left, bottom, right }: Area) => {
  const [first, last] = [`$${columnLetters(left)}$${top}`, `$${columnLetters(right)}$${bottom}`];
  return first === last ? first : `${first}:${last}`;
};

async function openAt(sheet: string, spot: string) {
  render(<App />);
  await screen.findByRole("tab", { name: "Hoja1" });
  await settle();
  if (sheet !== "Hoja1") {
    fireEvent.click(screen.getByRole("tab", { name: sheet }));
    await settle();
  }
  const [, letters, row] = /^([A-Z]+)(\d+)/.exec(spot)!;
  click(Number(row), columnNumber(letters));
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1600);
  // Caben 38 filas: AvPág baja 37, como en la ventana donde se midió.
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(782);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: BOOK, requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockImplementation((_session, sheet) =>
    Promise.resolve({ ...LAYOUT, merged: sheet === 0 ? MERGED : [] }),
  );
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "helps").mockResolvedValue(HELPS);
  vi.spyOn(workbookApi, "entry").mockImplementation((_session, _sheet, row, column) =>
    Promise.resolve({ text: row === 1 && column === 1 ? "1" : "", style: 0, note: null }),
  );
  vi.spyOn(workbookApi, "edit").mockResolvedValue(CHANGE);
  vi.spyOn(workbookApi, "clear").mockResolvedValue(CHANGE);
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  // Solo hay datos en A1:A3 de Mi hoja; en lo demás se llega al borde de la hoja.
  vi.spyOn(workbookApi, "edge").mockImplementation((_session, sheet, from, down, right) => {
    const { row, column } = from;
    const last = sheet === 1 && column === 1 && row < 3 ? 3 : MOST_ROWS;
    return Promise.resolve({
      row: down === 0 ? row : down > 0 ? last : 1,
      column: right === 0 ? column : right > 0 ? MOST_COLUMNS : 1,
    });
  });
  vi.spyOn(workbookApi, "autoSum").mockImplementation(
    (_session, _sheet, selection, { row, column }) => {
      const pointed = { top: row < 10 ? 1 : 50, left: column, bottom: row - 1, right: column };
      const text = `=SUMA(${nameOf(pointed).replaceAll("$", "")})`;
      const draft = { row, column, text, start: 6, end: text.length - 1, pointed };
      return Promise.resolve({ selection, draft, edited: null });
    },
  );
});

// Lo que la suite hace distinto a sabiendas, por sus teclas.
const LEFT_OUT: Record<string, string> = {
  "=A5{+} {F2} {UP} {F2} {UP}": "con el cursor antes del =, Excel mete =C9 delante",
  "=1{+}2 {F2}{LEFT}{LEFT} su {TAB}": "tras elegir, Excel ofrece los valores del argumento",
  "=su{(}1{)} {HOME}{RIGHT}{RIGHT}{RIGHT}": "el juez leyó otra celda",
  "=A1  {UP}": "tras un espacio Excel ofrece todas las funciones",
  "=5% {UP}": "SendKeys no manda el %",
  "=su {END}": "Fin es de la barra de Excel",
  "= ^{PGDN} {DOWN} {BS}{BS} {UP}": "Excel escribe un nombre que no es de ahí",
  "= {RIGHT} {RIGHT} +{DOWN}": "señalar una tabla escribe la celda (LIMITES)",
  "=A1 {PGUP}": "sin nada más arriba, RePág no mueve en Excel; aquí va a la fila 1 (LIMITES)",
};
// La suite no da los valores posibles de un argumento (LIMITES).
const VALUES = "=BUSCARV{(}a1;b1:c3;2;";
const isValueList = (list: string[] | null) => /^\S+ - (?!Esta fila)/.test(list?.[0] ?? "");
const UNKNOWN = new Set(["LAMBDA", "LET", "RDTR", "SERVICIOWEB", "VALOR.CAMPO"]);
const known = (labels: string[] | null) => (labels ?? []).filter((label) => !UNKNOWN.has(label));

const nameOfCase = ([[sheet, spot, steps]]: Case) => `${sheet}!${spot}: ${steps.join(" ")}`;
const chosenCases = (group: string, isWanted: (item: Case) => boolean = () => true) =>
  measuredCases(group)
    .filter((item) => !(item[0][2].join(" ") in LEFT_OUT) && item[0][2][0] !== VALUES)
    .filter(isWanted)
    .map((item) => ({ name: nameOfCase(item), item }));

function expectSeen(seen: Seen, step: string) {
  if (seen.mode.includes("Listo")) {
    expect(editor(), step).toHaveValue("");
    return;
  }
  const field = document.activeElement as HTMLTextAreaElement;
  expect(field.value, step).toBe(seen.text);
  expect([field.selectionStart, field.selectionEnd], step).toEqual([seen.from, seen.to]);
  if (!isValueList(seen.list)) {
    const labels = options().map((one) => one.getAttribute("aria-label"));
    expect(labels, step).toEqual(known(seen.list));
    const marked = options().find((one) => one.getAttribute("aria-selected") === "true");
    expect(marked?.getAttribute("aria-label"), step).toBe(seen.list?.[seen.chosen!]);
  }
}

async function follow([[sheet, spot, steps], [seen, cells]]: Case) {
  await openAt(sheet, spot);
  for (const [i, keys] of steps.entries()) {
    sendKeys(keys);
    await settle();
    expectSeen(seen[i], steps.slice(0, i + 1).join(" "));
  }
  const { elegido: chosen, ...written } = cells;
  if (chosen !== undefined) {
    const calls = vi.mocked(workbookApi.edit).mock.calls;
    const edits = calls.map(([, on, row, column, text]) => [
      on,
      columnLetters(column) + row,
      closed(text),
    ]);
    const wanted = Object.entries(written).map(([cell, text]) => [
      SHEETS.indexOf(sheet),
      cell,
      text,
    ]);
    expect(edits).toEqual(wanted);
    // Supr borra lo elegido: así se sabe qué es.
    sendKeys("{DEL}");
    await settle();
    const [, on, area] = vi.mocked(workbookApi.clear).mock.calls[0];
    expect(`${SHEETS[on]}!${nameOf(area)}`).toBe(chosen);
  }
}

const SUMS = new Set(["Sumas!A4", "Hoja1!C10", "Hoja1!A1"]);
const isDraftSum = ([[sheet, spot, steps]]: Case) =>
  SUMS.has(`${sheet}!${spot}`) && steps.every((keys) => !keys.includes("~") || keys === "~");
const isPointing = ([, [seen]]: Case) => seen.some(({ mode }) => mode.includes("Señalar"));

// Al terminar, Excel cierra los paréntesis que faltan; aquí lo hace el Python.
const closed = (text: string) => text.replace(/^=SUMA\([^)]*$/, "$&)");

describe("cada tecla deja lo mismo que en Excel", () => {
  describe("la lista", () => {
    it.each(chosenCases("elegir"))("$name", ({ item }) => follow(item));
  });
  describe("señalar con las flechas", () => {
    it.each(chosenCases("flechas"))("$name", ({ item }) => follow(item));
  });
  describe("señalar en otra hoja", () => {
    it.each(chosenCases("hojas"))("$name", ({ item }) => follow(item));
  });
  describe("lo que mueve, los dos puntos y F4", () => {
    it.each(chosenCases("teclas", ([[, spot]]) => spot !== "A52"))("$name", ({ item }) =>
      follow(item),
    );
  });
  describe("F4 en lo señalado", () => {
    it.each(chosenCases("fijar", isPointing))("$name", ({ item }) => follow(item));
  });
  describe("Alt+=", () => {
    it.each(chosenCases("suma", isDraftSum))("$name", ({ item }) => follow(item));
  });
});

const pointer = async (act: () => void) => {
  act();
  await settle();
};
const type = async (keys: string) => {
  sendKeys(keys);
  await settle();
};
const tab = (name: string) => screen.getByRole("tab", { name });

describe("con el ratón", () => {
  it("se señala en otra hoja por su pestaña, y Enter vuelve a la de la celda", async () => {
    await openAt("Hoja1", "C10");
    await type("=SUMA{(}");
    await pointer(() => fireEvent.click(tab("Mi hoja")));
    expect(tab("Mi hoja")).toHaveAttribute("aria-selected", "true");
    await pointer(() => click(2, 2));
    const field = screen.getByRole("textbox", { name: "Barra de fórmulas" });
    expect(field).toHaveFocus();
    expect(field).toHaveValue("=SUMA('Mi hoja'!B2");
    // La celda que se escribe es de la otra hoja: aquí no hay editor.
    expect(editor()).toHaveValue("");
    await type("{DOWN}");
    await pointer(() => click(6, 3, { shiftKey: true }));
    expect(field).toHaveValue("=SUMA('Mi hoja'!B3:C6");
    await type("~");
    expect(tab("Hoja1")).toHaveAttribute("aria-selected", "true");
    expect(vi.mocked(workbookApi.edit).mock.calls[0].slice(1, 5)).toEqual([
      0,
      10,
      3,
      "=SUMA('Mi hoja'!B3:C6",
    ]);
    expect(screen.getByRole("textbox", { name: "Cuadro de nombres" })).toHaveValue("C11");
  });

  it("si no se admite, el error queda a la vista en la hoja de la celda", async () => {
    vi.spyOn(workbookApi, "edit").mockRejectedValue(new Error("Falta algo."));
    await openAt("Hoja1", "C10");
    await type("=");
    await type("^{PGDN}");
    await type("{DOWN}");
    await type("~");
    expect(tab("Hoja1")).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Falta algo.");
    expect(document.activeElement).toHaveValue("='Mi hoja'!A2");
  });

  it("con la fórmula completa, un clic en otra hoja la deja y vuelve", async () => {
    await openAt("Hoja1", "C10");
    await type("=");
    await type("^{PGDN}");
    await type("5");
    await pointer(() => click(4, 4));
    expect(vi.mocked(workbookApi.edit).mock.calls[0].slice(1, 5)).toEqual([0, 10, 3, "=5"]);
    expect(tab("Hoja1")).toHaveAttribute("aria-selected", "true");
  });

  it("en la lista, un clic marca y el doble clic escribe", async () => {
    await openAt("Hoja1", "C10");
    await type("=su");
    await pointer(() => fireEvent.click(screen.getByRole("option", { name: "SUMA" })));
    expect(screen.getByRole("option", { selected: true })).toHaveTextContent("SUMA");
    await pointer(() => fireEvent.doubleClick(screen.getByRole("option", { name: "SUMAR.SI" })));
    expect(editor()).toHaveValue("=SUMAR.SI(");
    expect(options()).toHaveLength(0);
  });

  it("tras un clic en lo escrito las flechas son del editor", async () => {
    await openAt("Hoja1", "C10");
    await type("=1{+}");
    await pointer(() => fireEvent.pointerDown(editor()));
    await type("{LEFT}");
    expect(editor()).toHaveValue("=1+");
    expect(editor().selectionStart).toBe(2);
  });
});

describe("lo que tarda", () => {
  it("si se sigue escribiendo mientras llega el borde, no se pisa", async () => {
    let arrive: (edge: { row: number; column: number }) => void = () => {};
    vi.spyOn(workbookApi, "edge").mockReturnValue(new Promise((resolve) => (arrive = resolve)));
    await openAt("Hoja1", "C10");
    await type("=");
    await type("^{UP}");
    await type("5");
    arrive({ row: 1, column: 3 });
    await settle();
    expect(editor()).toHaveValue("=5");
  });

  it("desde otra hoja, Tab avanza por las combinadas de la hoja de la celda", async () => {
    await openAt("Hoja1", "D5");
    await type("=");
    await type("^{PGDN}");
    await type("{DOWN}");
    await type("{TAB}");
    expect(screen.getByRole("textbox", { name: "Cuadro de nombres" })).toHaveValue("F5");
  });
});

describe("los argumentos", () => {
  it("se ven con el del cursor marcado, también en una fórmula que ya estaba", async () => {
    vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "=SUM(A1", style: 0, note: null });
    await openAt("Hoja1", "C10");
    await type("{F2}");
    const hint = screen.getByRole("tooltip");
    expect(hint).toHaveTextContent("SUM(número1; [número2]; ...)");
    expect(hint.querySelector("b")).toHaveTextContent("número1");
    await type(";");
    expect(hint.querySelector("b")).toHaveTextContent("[número2]");
    await type("{ESC}");
    expect(screen.queryByRole("tooltip")).toBeNull();
  });
});

describe("Alt+= con un rango", () => {
  it("deja elegido lo que diga el Python y muestra lo escrito", async () => {
    const selection = { top: 1, left: 1, bottom: 4, right: 1 };
    vi.spyOn(workbookApi, "autoSum").mockResolvedValue({ selection, draft: null, edited: CHANGE });
    await openAt("Sumas", "A1");
    await type("+{DOWN 2}");
    await type("%=");
    const [, sheet, area, active] = vi.mocked(workbookApi.autoSum).mock.calls[0];
    expect([sheet, nameOf(area), active]).toEqual([2, "$A$1:$A$3", { row: 1, column: 1 }]);
    await type("{DEL}");
    expect(nameOf(vi.mocked(workbookApi.clear).mock.calls[0][2])).toBe("$A$1:$A$4");
  });
});
