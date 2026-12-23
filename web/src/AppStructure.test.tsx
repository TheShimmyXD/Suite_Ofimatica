import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { BookView, Edited, SheetLayout } from "./api/types";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const CHANGED = { unsaved: true, can_undo: true, can_redo: false };
const bookOf = (...names: string[]): BookView => ({
  name: "obra.xlsx",
  path: "/tmp/obra.xlsx",
  tabs: names.map((name, index) => ({ index, name, has_cells: true, color: null })),
  hidden: [],
  state: CHANGED,
});
const LAYOUT: SheetLayout = {
  rows: 10,
  columns: 6,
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
/** Lo que responde un cambio de filas, columnas u hojas. */
const rebuilt = (book: BookView, sheet: number, area: Edited["area"] = null): Edited => ({
  sheets: book.tabs.map((tab) => tab.index),
  sheet,
  area,
  styles: 0,
  resized: true,
  state: CHANGED,
  book,
});
const rows = (top: number, bottom: number) => ({ top, left: 1, bottom, right: 16_384 });

const grid = () => screen.getByTestId("grid");
const tab = (name: string) => screen.getByRole("tab", { name });
const item = (name: string) => screen.getByRole("menuitem", { name });
const cellName = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" }).value;
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
/** Los encabezados miden 48 a lo ancho y 22 a lo alto. */
const rowHead = (row: number) => ({ clientX: 20, clientY: 22 + (row - 0.5) * 20 });
const columnHead = (column: number) => ({ clientX: 48 + (column - 0.5) * 64, clientY: 10 });
const sent = () => vi.mocked(workbookApi.changeLines).mock.calls.map((call) => call.slice(1));

async function openBook() {
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
}

async function pick(name: string) {
  fireEvent.click(item(name));
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  const book = bookOf("Precios", "Avance");
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book, requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "edit").mockResolvedValue({ ...rebuilt(book, 0), book: null });
  vi.spyOn(workbookApi, "undo").mockResolvedValue(rebuilt(book, 0, rows(3, 4)));
  vi.spyOn(workbookApi, "changeLines").mockResolvedValue(rebuilt(book, 0, rows(3, 4)));
  vi.spyOn(workbookApi, "addSheet").mockResolvedValue(
    rebuilt(bookOf("Precios", "Hoja3", "Avance"), 1),
  );
  vi.spyOn(workbookApi, "removeSheet").mockResolvedValue(rebuilt(bookOf("Precios"), 0));
});

describe("filas y columnas", () => {
  it("el clic derecho en un encabezado elige esa fila y la inserta o la borra", async () => {
    await openBook();
    fireEvent.contextMenu(grid(), rowHead(5));
    await settle();
    expect(cellName()).toBe("A5");
    await pick("Insertar fila");
    expect(sent()).toEqual([[0, { first: 5, count: 1, by_columns: false }, false]]);
    expect(screen.queryByRole("menu")).toBeNull();
    fireEvent.contextMenu(grid(), columnHead(2));
    await pick("Eliminar columna");
    expect(sent()[1]).toEqual([0, { first: 2, count: 1, by_columns: true }, true]);
  });

  it("dentro de varias elegidas cuentan todas, y fuera solo la del clic", async () => {
    await openBook();
    fireEvent.pointerDown(grid(), { button: 0, ...rowHead(3) });
    fireEvent.pointerDown(grid(), { button: 0, shiftKey: true, ...rowHead(6) });
    fireEvent.pointerUp(grid());
    fireEvent.contextMenu(grid(), rowHead(4));
    await pick("Eliminar 4 filas");
    expect(sent()).toEqual([[0, { first: 3, count: 4, by_columns: false }, true]]);
    fireEvent.contextMenu(grid(), rowHead(9));
    expect(item("Insertar fila")).toBeVisible();
  });

  it("en una celda o en la esquina no hay menú", async () => {
    await openBook();
    fireEvent.contextMenu(grid(), { clientX: 100, clientY: 100 });
    fireEvent.contextMenu(grid(), { clientX: 10, clientY: 10 });
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("vuelve a pedir la hoja y deja elegidas las filas que tocó, también al deshacer", async () => {
    await openBook();
    vi.mocked(workbookApi.layout).mockClear();
    vi.mocked(workbookApi.styles).mockClear();
    fireEvent.contextMenu(grid(), rowHead(9));
    await pick("Insertar fila");
    expect(workbookApi.layout).toHaveBeenCalledTimes(1);
    expect(workbookApi.styles).toHaveBeenCalledTimes(1);
    expect(cellName()).toBe("A3");
    // Las dos filas que tocó siguen elegidas: el menú habla de ellas.
    fireEvent.contextMenu(grid(), rowHead(4));
    expect(item("Insertar 2 filas")).toBeVisible();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    fireEvent.keyDown(document.activeElement!, { key: "z", ctrlKey: true });
    await settle();
    expect(workbookApi.undo).toHaveBeenCalledTimes(1);
    expect(workbookApi.layout).toHaveBeenCalledTimes(2);
  });

  it("un cambio a la vez, y mientras tanto no se escribe", async () => {
    await openBook();
    let finish: (edited: Edited) => void = () => {};
    vi.mocked(workbookApi.changeLines).mockReturnValueOnce(
      new Promise((resolve) => (finish = resolve)),
    );
    fireEvent.contextMenu(grid(), rowHead(5));
    await pick("Eliminar fila");
    expect(screen.getByRole("status", { name: "Cambiando el libro…" })).toBeInTheDocument();
    expect(fireEvent.keyDown(document.activeElement!, { key: "Delete" })).toBe(false);
    fireEvent.contextMenu(grid(), rowHead(5));
    await pick("Eliminar fila");
    expect(sent()).toHaveLength(1);
    finish(rebuilt(bookOf("Precios", "Avance"), 0, rows(5, 5)));
    await settle();
    // Tampoco quedó en la fila, esperando a que terminara el primero.
    expect(sent()).toHaveLength(1);
    expect(screen.queryByRole("status", { name: "Cambiando el libro…" })).toBeNull();
  });

  it("si no se puede, dice por qué y todo sigue como estaba", async () => {
    await openBook();
    vi.mocked(workbookApi.changeLines).mockRejectedValueOnce(new Error("Parte una matriz."));
    fireEvent.contextMenu(grid(), rowHead(5));
    await pick("Insertar fila");
    expect(screen.getByRole("alert")).toHaveTextContent("Parte una matriz.");
    expect(cellName()).toBe("A5");
    expect(screen.queryByRole("status", { name: "Cambiando el libro…" })).toBeNull();
  });
});

describe("hojas", () => {
  it("inserta antes de la pestaña del clic y muestra la nueva", async () => {
    await openBook();
    fireEvent.contextMenu(tab("Avance"));
    await pick("Insertar hoja");
    expect(vi.mocked(workbookApi.addSheet).mock.calls[0][1]).toBe(1);
    expect(tab("Hoja3")).toHaveAttribute("aria-selected", "true");
  });

  it("borra la del clic, aunque se vea otra", async () => {
    await openBook();
    fireEvent.contextMenu(tab("Avance"));
    await pick('Eliminar "Avance"');
    expect(vi.mocked(workbookApi.removeSheet).mock.calls[0][1]).toBe(1);
    expect(screen.queryByRole("tab", { name: "Avance" })).toBeNull();
    expect(tab("Precios")).toHaveAttribute("aria-selected", "true");
  });

  it("cada hoja conserva lo elegido y su zoom aunque cambie de posición", async () => {
    await openBook();
    fireEvent.click(tab("Avance"));
    await settle();
    fireEvent.pointerDown(grid(), { button: 0, ...rowHead(7) });
    fireEvent.click(screen.getByRole("button", { name: "Acercar" }));
    const zoom = screen.getByTitle("Volver al 100 %").textContent;
    expect(zoom).not.toBe("100 %");
    fireEvent.contextMenu(tab("Avance"));
    await pick("Insertar hoja");
    expect(cellName()).toBe("A1");
    expect(screen.getByTitle("Volver al 100 %")).toHaveTextContent("100 %");
    fireEvent.click(tab("Avance"));
    await settle();
    expect(cellName()).toBe("A7");
    expect(screen.getByTitle("Volver al 100 %").textContent).toBe(zoom);
  });
});

describe("el nombre de una hoja", () => {
  const field = () => screen.getByRole<HTMLInputElement>("textbox", { name: /Nombre de la hoja/ });
  const type = (value: string) => fireEvent.change(field(), { target: { value } });

  it("se escribe en la pestaña, y la hoja conserva lo elegido", async () => {
    await openBook();
    fireEvent.pointerDown(grid(), { button: 0, ...rowHead(7) });
    fireEvent.pointerUp(grid());
    const rename = vi
      .spyOn(workbookApi, "renameSheet")
      .mockResolvedValue(rebuilt(bookOf("Ventas", "Avance"), 0));
    fireEvent.doubleClick(tab("Precios"));
    expect(field()).toHaveFocus();
    type("Ventas");
    fireEvent.keyDown(field(), { key: "Enter" });
    await settle();
    expect(rename.mock.calls.map((call) => call.slice(1))).toEqual([[0, "Ventas"]]);
    expect(tab("Ventas")).toHaveAttribute("aria-selected", "true");
    expect(cellName()).toBe("A7");
    expect(document.activeElement?.tagName).toBe("TEXTAREA");
  });

  it("si no se admite, dice por qué y sigue abierto con el teclado", async () => {
    await openBook();
    const rename = vi
      .spyOn(workbookApi, "renameSheet")
      .mockRejectedValueOnce(new Error("Ya hay una así."))
      .mockResolvedValue(rebuilt(bookOf("Ventas", "Avance"), 0));
    fireEvent.contextMenu(tab("Precios"));
    await pick("Cambiar nombre");
    type("Avance");
    act(() => field().blur());
    await settle();
    expect(screen.getByRole("alert")).toHaveTextContent("Ya hay una así.");
    expect(field()).toHaveFocus();
    type("Ventas");
    fireEvent.keyDown(field(), { key: "Enter" });
    await settle();
    expect(rename.mock.calls.map((call) => call[2])).toEqual(["Avance", "Ventas"]);
    expect(tab("Ventas")).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("el menú", () => {
  it("se maneja con flechas y Enter, y Escape devuelve el teclado a la hoja", async () => {
    await openBook();
    const editor = document.activeElement;
    fireEvent.contextMenu(grid(), rowHead(5));
    fireEvent.keyDown(document.activeElement!, { key: "ArrowDown" });
    expect(item("Insertar fila")).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
    expect(item("Eliminar fila")).toHaveFocus();
    fireEvent.keyDown(document.activeElement!, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(editor).toHaveFocus();
    expect(sent()).toEqual([]);
  });

  it("se cierra con un clic afuera", async () => {
    await openBook();
    fireEvent.contextMenu(tab("Avance"));
    fireEvent.pointerDown(document.body);
    expect(screen.queryByRole("menu")).toBeNull();
  });
});
