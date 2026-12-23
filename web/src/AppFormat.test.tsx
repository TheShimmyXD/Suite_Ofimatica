import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { BookView, Edited, FormatChoices, SheetLayout, StyleView } from "./api/types";

const { askForFile, askWhatToDo, windowCalls } = vi.hoisted(() => ({
  askForFile: vi.fn(),
  askWhatToDo: vi.fn(),
  windowCalls: { close: null as ((event: { preventDefault: () => void }) => unknown) | null },
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: askForFile, message: askWhatToDo }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({
    onCloseRequested: (handler: typeof windowCalls.close) => {
      windowCalls.close = handler;
      return Promise.resolve(() => {});
    },
  }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const CLEAN = { unsaved: false, can_undo: false, can_redo: false };
const CHANGED = { unsaved: true, can_undo: true, can_redo: false };
const BOOK: BookView = {
  name: "obra.xlsx",
  path: "/tmp/obra.xlsx",
  is_new: false,
  tabs: [
    { index: 0, name: "Precios", has_cells: true, color: null },
    { index: 1, name: "Avance", has_cells: true, color: null },
  ],
  hidden: [],
  state: CLEAN,
};
// B2:C3 es una combinada.
const LAYOUT: SheetLayout = {
  rows: 10,
  columns: 6,
  row_size: 20,
  column_size: 64,
  row_bands: [],
  column_bands: [],
  merged: [{ top: 2, left: 2, bottom: 3, right: 3 }],
  row_styles: [],
  column_styles: [],
  frozen_rows: 0,
  frozen_columns: 0,
  zoom: 100,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
const STYLE: StyleView = {
  family: "Calibri",
  size: 14.67,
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
};
const CHOICES: FormatChoices = {
  numbers: [
    { key: "general", name: "General", code: "General" },
    { key: "percent", name: "Porcentaje", code: "0%" },
  ],
  colors: [["#4472c4", "#d9e1f2"]],
};
const edited = (sheet: number, row: number, column: number): Edited => ({
  sheets: [sheet],
  sheet,
  area: { top: row, left: column, bottom: row, right: column },
  styles: 0,
  resized: false,
  book: null,
  state: CHANGED,
});

const editor = () => screen.getByRole("textbox", { name: "Celda" });
const press = (key: string, held = {}) =>
  fireEvent.keyDown(document.activeElement!, { key, ...held });
const write = (text: string) =>
  fireEvent.change(document.activeElement!, { target: { value: text } });
/** Deja terminar las órdenes que están en la fila. */
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));

async function openBook() {
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  askForFile.mockReset();
  askWhatToDo.mockReset();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: BOOK, requested: null });
  vi.spyOn(workbookApi, "open").mockResolvedValue(BOOK);
  vi.spyOn(workbookApi, "styles").mockResolvedValue([STYLE, { ...STYLE, bold: true, points: 14 }]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue(CHOICES);
  vi.spyOn(workbookApi, "format").mockResolvedValue({ ...edited(0, 1, 1), styles: 2 });
  vi.spyOn(workbookApi, "decimals").mockResolvedValue({ ...edited(0, 1, 1), styles: 2 });
  vi.spyOn(workbookApi, "merge").mockResolvedValue({ ...edited(0, 1, 1), styles: 2 });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockImplementation((_session, _sheet, row, column) =>
    Promise.resolve({ text: `=F${row}C${column}`, style: row + column > 2 ? 1 : 0, note: null }),
  );
  vi.spyOn(workbookApi, "edit").mockImplementation((_session, sheet, row, column) =>
    Promise.resolve(edited(sheet, row, column)),
  );
  vi.spyOn(workbookApi, "edge").mockResolvedValue({ row: 1_048_576, column: 1 });
  vi.spyOn(workbookApi, "clear").mockResolvedValue(edited(0, 1, 1));
  vi.spyOn(workbookApi, "undo").mockResolvedValue(edited(0, 1, 1));
  vi.spyOn(workbookApi, "redo").mockResolvedValue(edited(0, 1, 1));
  vi.spyOn(workbookApi, "save").mockResolvedValue({ ...CHANGED, unsaved: false });
});

const button = (name: string) => screen.getByRole("button", { name });
const click = async (name: string) => {
  fireEvent.click(button(name));
  await settle();
};
const A1 = { top: 1, left: 1, bottom: 1, right: 1 };
/** Lo que se mandó cambiar: hoja, rango y qué. */
const formats = () => vi.mocked(workbookApi.format).mock.calls.map((call) => call.slice(1));

it("los botones muestran la celda activa y cambian todo lo elegido", async () => {
  await openBook();
  expect(button("Negrita (Ctrl+N)")).toHaveAttribute("aria-pressed", "false");
  press("ArrowRight");
  await settle();
  expect(button("Negrita (Ctrl+N)")).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("textbox", { name: "Tamaño de la letra" })).toHaveValue("14");
  press("ArrowRight", { shiftKey: true });
  await click("Negrita (Ctrl+N)");
  expect(formats()).toEqual([[0, { top: 1, left: 2, bottom: 1, right: 3 }, { bold: false }]]);
  expect(editor()).toHaveFocus();
});

it("Ctrl+N pone negrita, y escribiendo la tecla es del texto", async () => {
  await openBook();
  press("n", { ctrlKey: true });
  await settle();
  expect(formats()).toEqual([[0, A1, { bold: true }]]);
  write("hola");
  press("n", { ctrlKey: true });
  await settle();
  expect(formats()).toHaveLength(1);
  expect(button("Negrita (Ctrl+N)")).toBeDisabled();
});

it("el color elegido queda en el botón", async () => {
  await openBook();
  await click("Elegir: color de relleno");
  await click("Color de relleno: #d9e1f2");
  await click("Color de relleno");
  await click("Elegir: color de relleno");
  await click("Sin relleno");
  const fills = ["D9E1F2", "D9E1F2", "none"].map((fill) => [0, A1, { fill }]);
  expect(formats()).toEqual(fills);
  expect(screen.queryByRole("button", { name: "Sin relleno" })).toBeNull();
});

it("el borde elegido también", async () => {
  await openBook();
  await click("Elegir los bordes");
  await click("Borde inferior doble");
  await click("Borde inferior doble");
  const borders = { edges: ["bottom"], line: "double" };
  expect(formats()).toEqual([
    [0, A1, { borders }],
    [0, A1, { borders }],
  ]);
});

it("un menú se cierra con Escape, sin que la hoja reciba la tecla", async () => {
  await openBook();
  await click("Letra");
  expect(button("Arial")).toBeVisible();
  press("Escape");
  await settle();
  expect(screen.queryByRole("button", { name: "Arial" })).toBeNull();
  await click("Letra");
  fireEvent.pointerDown(screen.getByTestId("grid"), { clientX: 60, clientY: 30 });
  await settle();
  expect(screen.queryByRole("button", { name: "Arial" })).toBeNull();
});

it("el tamaño se escribe, y el teclado vuelve a la hoja", async () => {
  await openBook();
  const size = screen.getByRole("textbox", { name: "Tamaño de la letra" });
  fireEvent.pointerDown(size);
  expect(size).toHaveFocus();
  write("13,5");
  press("Enter");
  await settle();
  expect(formats()).toEqual([[0, A1, { size: 13.5 }]]);
  expect(editor()).toHaveFocus();
  fireEvent.pointerDown(size);
  write("99999");
  press("Enter");
  await settle();
  expect(formats()).toHaveLength(1);
  expect(size).toHaveValue("11");
});

it("número, decimales y combinar", async () => {
  await openBook();
  await click("Porcentaje");
  await click("Formato de número");
  await click("General");
  expect(formats()).toEqual([
    [0, A1, { number_format: "0%" }],
    [0, A1, { number_format: "General" }],
  ]);
  await click("Aumentar decimales");
  await click("Disminuir decimales");
  const steps = vi.mocked(workbookApi.decimals).mock.calls.map((call) => call.slice(2));
  const cell = { row: 1, column: 1 };
  expect(steps).toEqual([
    [A1, cell, 1],
    [A1, cell, -1],
  ]);
  await click("Combinar");
  await click("Elegir cómo combinar");
  await click("Separar celdas");
  expect(vi.mocked(workbookApi.merge).mock.calls.map((call) => call[3])).toEqual([
    "center",
    "split",
  ]);
});
