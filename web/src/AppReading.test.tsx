import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { BookView, SheetLayout } from "./api/types";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => false,
}));

const STATE = { unsaved: false, can_undo: false, can_redo: false };
const BOOK: BookView = {
  name: "obra.xlsx",
  path: "/tmp/obra.xlsx",
  is_new: false,
  tabs: [
    { index: 0, name: "Precios", has_cells: true, color: null },
    { index: 1, name: "Avance", has_cells: true, color: null },
  ],
  hidden: [],
  state: STATE,
};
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
  zoom: 80,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
const NOTHING = { count: null, average: null, total: null };

const box = () => screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" });
const editor = () => screen.getByRole("textbox", { name: "Celda" });
const grid = () => screen.getByTestId("grid");
const percent = () => screen.getByTitle("Volver al 100 %").textContent;
const settle = (ms = 0) => act(() => new Promise<void>((resolve) => setTimeout(resolve, ms)));
/** Lo que mide la hoja entera, con sus encabezados. */
const sheetSize = () => {
  const { width, height } = (grid().firstElementChild as HTMLElement).style;
  return [width, height];
};
const summarized = () => vi.mocked(workbookApi.summary).mock.calls.map((call) => call.slice(1));

async function goTo(text: string) {
  act(() => box().focus());
  fireEvent.change(box(), { target: { value: text } });
  fireEvent.keyDown(box(), { key: "Enter" });
  await settle();
}

beforeEach(async () => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: BOOK, requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockImplementation((_session, sheet) =>
    Promise.resolve({ ...LAYOUT, zoom: sheet === 0 ? 80 : 100 }),
  );
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue(NOTHING);
  vi.spyOn(workbookApi, "find");
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
});

describe("la barra de estado", () => {
  it("dice lo que suma el rango, con la celda activa, y calla lo que no hay", async () => {
    vi.mocked(workbookApi.summary).mockResolvedValue({ count: 3, average: "2,50", total: "7,50" });
    fireEvent.keyDown(editor(), { key: "ArrowDown", shiftKey: true });
    await settle(100);
    expect(summarized().at(-1)).toEqual([
      0,
      { top: 1, left: 1, bottom: 2, right: 1 },
      { row: 1, column: 1 },
    ]);
    const summary = screen.getByRole("status", { name: "Resumen de lo elegido" });
    expect(summary).toHaveTextContent("Promedio: 2,50Recuento: 3Suma: 7,50");
    vi.mocked(workbookApi.summary).mockResolvedValue({ ...NOTHING, count: 2 });
    fireEvent.keyDown(editor(), { key: "ArrowDown" });
    await settle(100);
    expect(summary).toHaveTextContent(/^Recuento: 2$/);
  });

  it("al arrastrar se pide una sola vez, cuando se queda quieta", async () => {
    await settle(100);
    vi.mocked(workbookApi.summary).mockClear();
    for (let turn = 0; turn < 5; turn += 1) {
      fireEvent.keyDown(editor(), { key: "ArrowDown", shiftKey: true });
    }
    await settle(100);
    expect(summarized()).toHaveLength(1);
  });
});

describe("el cuadro de nombres", () => {
  it("lleva a un rango y devuelve el teclado a la hoja", async () => {
    const area = { top: 4, left: 2, bottom: 6, right: 3 };
    vi.mocked(workbookApi.find).mockResolvedValue({ sheet: 0, area, whole: false });
    await goTo("Precio & flete");
    expect(vi.mocked(workbookApi.find).mock.calls[0].slice(1)).toEqual([0, "Precio & flete"]);
    expect(box()).toHaveValue("B4");
    expect(editor()).toHaveFocus();
    await settle(100);
    expect(summarized().at(-1)?.[1]).toEqual(area);
  });

  it("lleva a otra hoja, y a una celda más allá de lo usado agrandando la hoja", async () => {
    const area = { top: 5000, left: 40, bottom: 5000, right: 40 };
    vi.mocked(workbookApi.find).mockResolvedValue({ sheet: 1, area, whole: false });
    expect(sheetSize()[1]).toBe(`${22 + 100 * 16}px`);
    await goTo("Avance!AN5000");
    expect(screen.getByRole("tab", { name: "Avance" })).toHaveAttribute("aria-selected", "true");
    expect(box()).toHaveValue("AN5000");
    expect(sheetSize()).toEqual([`${48 + 100 * 64}px`, `${22 + 5100 * 20}px`]);
  });

  it("una columna entera no agranda la hoja", async () => {
    const area = { top: 1, left: 3, bottom: 1_048_576, right: 3 };
    vi.mocked(workbookApi.find).mockResolvedValue({ sheet: 0, area, whole: true });
    await goTo("C:C");
    await settle(100);
    expect(summarized().at(-1)?.[1]).toEqual({ ...area, bottom: 100 });
    expect(sheetSize()[1]).toBe(`${22 + 100 * 16}px`);
  });

  it("el primer clic elige todo lo que dice, y el segundo ya pone el cursor", () => {
    expect(fireEvent.mouseDown(box())).toBe(false);
    expect(box()).toHaveFocus();
    expect([box().selectionStart, box().selectionEnd]).toEqual([0, 2]);
    expect(fireEvent.mouseDown(box())).toBe(true);
  });

  it("si no lleva a nada, avisa y deja lo escrito; Escape vuelve a la hoja", async () => {
    vi.mocked(workbookApi.find).mockRejectedValue(new Error("No existe ese nombre."));
    await goTo("nada");
    expect(screen.getByRole("alert")).toHaveTextContent("No existe ese nombre.");
    expect(box()).toHaveValue("nada");
    fireEvent.keyDown(box(), { key: "Escape" });
    expect(box()).toHaveValue("A1");
    expect(editor()).toHaveFocus();
  });
});

describe("el zoom de la hoja", () => {
  it("se abre con el guardado y cada hoja lleva el suyo", async () => {
    expect(percent()).toBe("80 %");
    expect(sheetSize()).toEqual([`${48 + 26 * 51}px`, `${22 + 100 * 16}px`]);
    fireEvent.click(screen.getByRole("button", { name: "Acercar" }));
    expect(percent()).toBe("90 %");
    fireEvent.click(screen.getByRole("tab", { name: "Avance" }));
    await settle();
    expect(percent()).toBe("100 %");
    fireEvent.click(screen.getByRole("tab", { name: "Precios" }));
    await settle();
    expect(percent()).toBe("90 %");
  });

  it("con Ctrl y la rueda, sin que la hoja se desplace; sin Ctrl no cambia", () => {
    expect(fireEvent.wheel(grid(), { deltaY: -100, ctrlKey: true })).toBe(false);
    expect(percent()).toBe("90 %");
    fireEvent.wheel(grid(), { deltaY: 100, ctrlKey: true });
    fireEvent.wheel(grid(), { deltaY: 100, ctrlKey: true });
    expect(percent()).toBe("70 %");
    expect(fireEvent.wheel(grid(), { deltaY: 100 })).toBe(true);
    expect(percent()).toBe("70 %");
  });

  it("un clic cae en la celda que se ve", () => {
    // Al 80 %, las filas miden 16 y las columnas 51.
    fireEvent.pointerDown(grid(), { button: 0, clientX: 48 + 51 * 3.5, clientY: 22 + 16 * 7.5 });
    expect(box()).toHaveValue("D8");
  });
});
