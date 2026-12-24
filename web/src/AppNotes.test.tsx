import { message } from "@tauri-apps/plugin-dialog";
import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { BookView, Edited, SheetAnnotations, SheetLayout } from "./api/types";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const STATE = { unsaved: true, can_undo: true, can_redo: false };
const BOOK: BookView = {
  ...{ name: "obra.xlsx", path: "/tmp/obra.xlsx", is_new: false, hidden: [], state: STATE },
  tabs: [{ index: 0, name: "Precios", has_cells: true, color: null }],
};
const LAYOUT: SheetLayout = {
  ...{ rows: 10, columns: 6, row_size: 20, column_size: 64, row_bands: [], column_bands: [] },
  ...{ merged: [{ top: 4, left: 1, bottom: 5, right: 2 }], row_styles: [], column_styles: [] },
  ...{ frozen_rows: 0, frozen_columns: 0, zoom: 100, shows_grid: true, drawings: [] },
  rules_note: null,
};
const RUN = {
  ...{ family: "Tahoma", size: 12, line: 14, italic: false, strike: false },
  ...{ underline: null, color: null, script: null },
};
const noteOn = (row: number, column: number, text: string) => ({
  ...{ row, column, author: "Ana", fill: "#ffffe1", always_shown: false },
  runs: [
    { ...RUN, text: "Ana:", bold: true },
    { ...RUN, text: `\n${text}`, bold: false },
  ],
  size: [144, 79] as [number, number],
  ...{ start: null, end: null },
});
const at = (row: number, column: number) => ({
  ...{ top: row, left: column, bottom: row, right: column },
});
const FOUND: SheetAnnotations = {
  notes: [noteOn(2, 2, "Revisar"), noteOn(4, 1, "Combinada")],
  links: [
    { area: at(6, 1), address: "https://example.com/", kind: "web", tip: "Un ejemplo" },
    { area: at(7, 1), address: "'Hoja 3'!B5", kind: "place", tip: "" },
    { area: at(8, 1), address: "otro.xlsx", kind: "other", tip: "" },
  ],
  ...{ author: "Ana", locked: null },
};
const EDITED: Edited = {
  ...{ sheets: [], sheet: 0, area: at(2, 2), styles: 0, resized: false, state: STATE },
  ...{ book: null, annotated: true },
};

const grid = () => screen.getByTestId("grid");
const item = (name: string) => screen.getByRole("menuitem", { name });
/** Las opciones de la celda, sin las del portapapeles. */
const items = () =>
  screen
    .getAllByRole("menuitem")
    .map((option) => option.textContent)
    .filter((label) => !["Cortar", "Copiar", "Pegar"].includes(label));
const field = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Nota" });
const cellName = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" }).value;
const wait = (ms = 0) => act(() => new Promise<void>((resolve) => setTimeout(resolve, ms)));
const over = (row: number, column: number) => ({
  ...{ clientX: 48 + (column - 0.5) * 64, clientY: 22 + (row - 0.5) * 20 },
});
const press = async (row: number, column: number, more = {}) => {
  fireEvent.pointerDown(grid(), { button: 0, ...over(row, column), ...more });
  fireEvent.pointerUp(grid());
  await wait();
};
const openMenu = async (row: number, column: number) => {
  fireEvent.contextMenu(grid(), over(row, column));
  await wait();
};
const written = () => vi.mocked(workbookApi.writeNote).mock.calls.map((call) => call.slice(1));

async function openBook() {
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await wait();
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.mocked(message).mockReset();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: BOOK, requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "annotations").mockResolvedValue(FOUND);
  vi.spyOn(workbookApi, "writeNote").mockResolvedValue(EDITED);
  vi.spyOn(workbookApi, "removeNotes").mockResolvedValue(EDITED);
  vi.spyOn(workbookApi, "openLink").mockResolvedValue({});
  vi.spyOn(workbookApi, "save").mockResolvedValue({ ...STATE, unsaved: false });
});

describe("ver", () => {
  it("la nota sale con el ratón quieto en su celda y se va al salir", async () => {
    await openBook();
    fireEvent.pointerMove(grid(), over(2, 2));
    // Al pasar de largo no sale nada.
    await wait(100);
    expect(screen.queryByRole("note")).toBeNull();
    await wait(200);
    expect(screen.getByRole("note")).toHaveTextContent("Ana: Revisar");
    fireEvent.pointerMove(grid(), over(2, 3));
    expect(screen.queryByRole("note")).toBeNull();
    // Cualquier celda de una combinada muestra la de la primera.
    fireEvent.pointerMove(grid(), over(5, 2));
    await wait(300);
    expect(screen.getByRole("note")).toHaveTextContent("Combinada");
    fireEvent.scroll(grid());
    expect(screen.queryByRole("note")).toBeNull();
  });

  it("la caja mide lo que hay entre sus esquinas", async () => {
    const start = { row: 1, column: 3, down: 10, right: 15 };
    const end = { row: 5, column: 6, down: 5, right: 10 };
    const notes = [{ ...noteOn(2, 2, "Ancha"), start, end }];
    vi.mocked(workbookApi.annotations).mockResolvedValue({ ...FOUND, notes });
    await openBook();
    fireEvent.pointerMove(grid(), over(2, 2));
    await wait(300);
    expect(screen.getByRole("note")).toHaveStyle({ width: "187px", height: "75px" });
  });

  it("un enlace dice a dónde va, aunque traiga otro letrero", async () => {
    await openBook();
    fireEvent.pointerMove(grid(), over(6, 1));
    await wait(300);
    expect(screen.getByRole("tooltip")).toHaveTextContent("https://example.com/");
    expect(screen.getByRole("tooltip")).toHaveTextContent("Un ejemplo");
  });
});

describe("escribir", () => {
  it("una nueva empieza con el nombre y queda al hacer clic en otra celda", async () => {
    await openBook();
    await openMenu(3, 3);
    expect(items()).toEqual(["Nueva nota"]);
    fireEvent.click(item("Nueva nota"));
    await wait();
    expect(field()).toHaveFocus();
    expect(field().value).toBe("Ana:\n");
    fireEvent.change(field(), { target: { value: "Ana:\nHola" } });
    await press(8, 4);
    expect(written()).toEqual([[0, { row: 3, column: 3 }, "Ana:\nHola"]]);
    expect(screen.queryByRole("textbox", { name: "Nota" })).toBeNull();
    // El cambio no devuelve lo elegido a la celda de la nota.
    expect(cellName()).toBe("D8");
  });

  it("Shift+F2 edita la de la celda, y Escape la deja escrita una sola vez", async () => {
    await openBook();
    await press(5, 2);
    const sheet = screen.getByRole("textbox", { name: "Celda" });
    fireEvent.keyDown(sheet, { key: "F2", shiftKey: true });
    await wait();
    expect(field().value).toBe("Ana:\nCombinada");
    fireEvent.change(field(), { target: { value: "Otra" } });
    const open = field();
    act(() => {
      open.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
      // Al quitar el campo, el navegador también avisa que perdió el teclado.
      open.dispatchEvent(new FocusEvent("focusout", { bubbles: true }));
    });
    await wait();
    expect(written()).toEqual([[0, { row: 4, column: 1 }, "Otra"]]);
    expect(sheet).toHaveFocus();
  });

  it("un clic que no elige otra celda también la deja escrita", async () => {
    vi.mocked(message).mockResolvedValue("Cancelar");
    await openBook();
    await openMenu(3, 3);
    fireEvent.click(item("Nueva nota"));
    await wait();
    await press(6, 1, { ctrlKey: true });
    expect(written()).toEqual([[0, { row: 3, column: 3 }, "Ana:\n"]]);
  });

  it("Ctrl+S guarda también la nota que se escribe", async () => {
    await openBook();
    await openMenu(2, 2);
    fireEvent.click(item("Editar nota"));
    await wait();
    fireEvent.change(field(), { target: { value: "Otra" } });
    fireEvent.keyDown(field(), { key: "s", ctrlKey: true });
    await wait();
    const [[wroteAt], [savedAt]] = [workbookApi.writeNote, workbookApi.save].map(
      (order) => vi.mocked(order as typeof workbookApi.save).mock.invocationCallOrder,
    );
    expect(wroteAt).toBeLessThan(savedAt);
  });

  it("tras el cambio pide otra vez las notas, y no las celdas ni las medidas", async () => {
    await openBook();
    vi.mocked(workbookApi.layout).mockClear();
    const changed = { ...FOUND, notes: [] };
    vi.mocked(workbookApi.annotations).mockResolvedValue(changed);
    await openMenu(2, 2);
    fireEvent.click(item("Eliminar nota"));
    await wait();
    expect(workbookApi.layout).not.toHaveBeenCalled();
    await openMenu(2, 2);
    expect(items()).toEqual(["Nueva nota"]);
  });

  it("con varias celdas elegidas borra las notas de todas", async () => {
    await openBook();
    await press(1, 1);
    await press(5, 3, { shiftKey: true });
    await openMenu(2, 2);
    fireEvent.click(item("Eliminar 2 notas"));
    await wait();
    const area = { top: 1, left: 1, bottom: 5, right: 3 };
    expect(vi.mocked(workbookApi.removeNotes).mock.calls[0].slice(1)).toEqual([0, area]);
  });

  it("si no se pueden cambiar o leer, la hoja se ve y el menú dice por qué", async () => {
    vi.mocked(workbookApi.annotations).mockRejectedValue(new Error("Las notas están dañadas."));
    await openBook();
    await openMenu(2, 2);
    expect(screen.getByRole("menu")).toHaveTextContent("Las notas están dañadas.");
    expect(items()).toEqual([]);
    fireEvent.keyDown(window, { key: "Escape" });
    fireEvent.keyDown(screen.getByRole("textbox", { name: "Celda" }), {
      ...{ key: "F2", shiftKey: true },
    });
    expect(screen.queryByRole("textbox", { name: "Nota" })).toBeNull();
  });
});

describe("abrir un enlace", () => {
  const opened = () => vi.mocked(workbookApi.openLink).mock.calls.map((call) => call.slice(1));

  it("muestra la dirección y solo la abre si se acepta", async () => {
    await openBook();
    await press(6, 1);
    expect(message).not.toHaveBeenCalled();
    vi.mocked(message).mockResolvedValue("Cancelar");
    await press(6, 1, { ctrlKey: true });
    expect(vi.mocked(message).mock.calls[0][0]).toBe("https://example.com/");
    expect(opened()).toEqual([]);
    vi.mocked(message).mockResolvedValue("Abrir");
    await press(6, 1, { ctrlKey: true });
    expect(opened()).toEqual([[0, { row: 6, column: 1 }, "https://example.com/"]]);
  });

  it("un sitio del libro lleva allá, sin preguntar", async () => {
    vi.spyOn(workbookApi, "find").mockResolvedValue({ sheet: 0, area: at(5, 4), whole: false });
    await openBook();
    await press(7, 1, { ctrlKey: true });
    expect(vi.mocked(workbookApi.find).mock.calls[0].slice(1)).toEqual([0, "'Hoja 3'!B5"]);
    expect(cellName()).toBe("D5");
    expect([message, workbookApi.openLink].map((f) => vi.mocked(f).mock.calls.length)).toEqual([
      0, 0,
    ]);
  });

  it("un archivo se muestra y no se abre", async () => {
    await openBook();
    vi.mocked(message).mockResolvedValue("Abrir");
    await openMenu(8, 1);
    fireEvent.click(item("Abrir enlace"));
    await wait();
    expect(vi.mocked(message).mock.calls[0][0]).toContain("otro.xlsx");
    expect(opened()).toEqual([]);
  });
});
