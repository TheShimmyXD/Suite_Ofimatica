import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { LineResize } from "./api/types";
import { bookOf, cell, edited, LAYOUT, STYLE } from "./test/sampleBook";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const COLUMN = { top: 1, left: 2, bottom: 1_048_576, right: 2 };
const grid = () => screen.getByTestId("grid");
const item = (name: string) => screen.getByRole("menuitem", { name });
const cellName = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" }).value;
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
// Las columnas miden 64 y las filas 20; el encabezado, 48 por 22.
const columnEdge = (column: number, by = 0) => ({ clientX: 48 + column * 64 + by, clientY: 10 });
const rowEdge = (row: number, by = 0) => ({ clientX: 20, clientY: 22 + row * 20 + by });
const columnHead = (column: number) => columnEdge(column, -32);
const sent = (): LineResize[] =>
  vi.mocked(workbookApi.resizeLines).mock.calls.map(([, , change]) => change);

async function openBook() {
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
}

async function drag(from: object, to: object) {
  fireEvent.pointerDown(grid(), { button: 0, ...from });
  fireEvent.pointerMove(grid(), to);
  fireEvent.pointerUp(grid(), to);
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
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Precios"), requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([STYLE]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "edit").mockResolvedValue(edited(cell(1, 1)));
  vi.spyOn(workbookApi, "format").mockResolvedValue(edited(COLUMN));
  vi.spyOn(workbookApi, "lineSize").mockResolvedValue(8.43);
  vi.spyOn(workbookApi, "resizeLines").mockResolvedValue({ ...edited(COLUMN), resized: true });
});

describe("arrastrar el borde de un encabezado", () => {
  it("cambia esa columna, vuelve a pedir la hoja y no mueve lo elegido", async () => {
    await openBook();
    vi.mocked(workbookApi.layout).mockClear();
    await drag(columnEdge(2, -1), columnEdge(2, 24));
    expect(sent()).toEqual([{ first: 2, last: 2, of_rows: false, pixels: 89 }]);
    expect(workbookApi.layout).toHaveBeenCalledTimes(1);
    expect(cellName()).toBe("A1");
  });

  it("mientras tanto muestra la línea y la medida", async () => {
    await openBook();
    fireEvent.pointerMove(grid(), rowEdge(3, -1));
    expect(grid()).toHaveClass("over-row");
    fireEvent.pointerDown(grid(), { button: 0, ...rowEdge(3, -1) });
    fireEvent.pointerMove(grid(), rowEdge(3, 9));
    expect(screen.getByText("Alto: 30 píxeles")).toBeVisible();
    fireEvent.pointerCancel(grid());
    expect(screen.queryByText(/píxeles/)).toBeNull();
    fireEvent.pointerUp(grid(), rowEdge(3, 9));
    expect(sent()).toEqual([]);
  });

  it("con zoom, manda la medida al 100 %", async () => {
    vi.mocked(workbookApi.layout).mockResolvedValue({ ...LAYOUT, zoom: 200 });
    await openBook();
    const end = 48 + 2 * 128;
    await drag({ clientX: end - 1, clientY: 10 }, { clientX: end + 19, clientY: 10 });
    expect(sent()).toEqual([{ first: 2, last: 2, of_rows: false, pixels: 74 }]);
  });

  it("con varias elegidas cambian todas", async () => {
    await openBook();
    await drag(columnHead(2), columnHead(4));
    await drag(columnEdge(3, -1), columnEdge(3, 9));
    expect(sent()).toEqual([{ first: 2, last: 4, of_rows: false, pixels: 74 }]);
  });

  it("un clic en el borde sin moverlo no hace nada, ni elige la columna", async () => {
    await openBook();
    await drag(columnEdge(2, -1), columnEdge(2, -1));
    expect(sent()).toEqual([]);
    expect(cellName()).toBe("A1");
  });

  it("elegir columnas pasando por sus bordes no cambia su ancho", async () => {
    await openBook();
    fireEvent.pointerDown(grid(), { button: 0, ...columnHead(1) });
    fireEvent.pointerMove(grid(), columnEdge(3, -1));
    expect(grid()).not.toHaveClass("over-column");
    fireEvent.pointerUp(grid(), columnEdge(3, -1));
    await settle();
    expect(sent()).toEqual([]);
    fireEvent.contextMenu(grid(), columnHead(2));
    expect(item("Insertar 3 columnas")).toBeVisible();
  });

  it("el doble clic autoajusta y no abre el editor", async () => {
    await openBook();
    fireEvent.doubleClick(grid(), rowEdge(4, -1));
    await settle();
    expect(sent()).toEqual([{ first: 4, last: 4, of_rows: true, fits: true }]);
    expect(screen.getByRole("textbox", { name: "Celda" })).toHaveValue("");
  });
});

describe("el menú de un encabezado", () => {
  it("oculta y muestra las elegidas", async () => {
    await openBook();
    fireEvent.contextMenu(grid(), columnHead(2));
    await pick("Ocultar");
    fireEvent.contextMenu(grid(), columnHead(2));
    await pick("Mostrar");
    const lines = { first: 2, last: 2, of_rows: false };
    expect(sent()).toEqual([
      { ...lines, hidden: true },
      { ...lines, hidden: false },
    ]);
  });

  it("el cuadro muestra la medida de ahora y manda la escrita", async () => {
    await openBook();
    fireEvent.contextMenu(grid(), columnHead(2));
    await pick("Ancho de columna...");
    const field = screen.getByRole("textbox", { name: "Ancho de columna (caracteres)" });
    expect(field).toHaveValue("8,43");
    expect(field).toHaveFocus();
    fireEvent.change(field, { target: { value: "12,5" } });
    // false es que se frenó: si no, el Enter llegaría a la celda activa.
    expect(fireEvent.keyDown(field, { key: "Enter" })).toBe(false);
    await settle();
    expect(sent()).toEqual([{ first: 2, last: 2, of_rows: false, typed: 12.5 }]);
    expect(screen.getByRole("textbox", { name: "Celda" })).toHaveFocus();
  });

  it("Escape, o la misma medida, no cambian nada", async () => {
    await openBook();
    for (const key of ["Escape", "Enter"]) {
      fireEvent.contextMenu(grid(), { clientX: 20, clientY: 22 + 50 });
      await pick("Alto de fila...");
      const field = screen.getByRole("textbox", { name: "Alto de fila (puntos)" });
      fireEvent.keyDown(field, { key });
      await settle();
      expect(screen.queryByRole("textbox", { name: "Alto de fila (puntos)" })).toBeNull();
    }
    expect(sent()).toEqual([]);
  });
});

describe("la cinta con columnas enteras", () => {
  it("manda la columna hasta la última fila de la hoja", async () => {
    await openBook();
    await drag(columnHead(2), columnHead(2));
    fireEvent.keyDown(document.activeElement!, { key: "n", ctrlKey: true });
    await settle();
    const [, , area, change] = vi.mocked(workbookApi.format).mock.calls[0];
    expect(area).toEqual(COLUMN);
    expect(change).toEqual({ bold: true });
  });
});
