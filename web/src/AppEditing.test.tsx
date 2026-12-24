import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { BookView, Edited, SheetLayout } from "./api/types";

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
const bar = () => screen.getByRole("textbox", { name: "Barra de fórmulas" });
const cellName = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" }).value;
const press = (key: string, held = {}) =>
  fireEvent.keyDown(document.activeElement!, { key, ...held });
const write = (text: string) =>
  fireEvent.change(document.activeElement!, { target: { value: text } });
/** Lo que se mandó a escribir: hoja, fila, columna y texto. */
const written = () => vi.mocked(workbookApi.edit).mock.calls.map((call) => call.slice(1, 5));
/** Deja terminar las órdenes que están en la fila. */
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));

async function openBook() {
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
}

/** El centro de una celda en la pantalla, sin desplazar: 48 y 22 son los encabezados. */
const spotOf = (row: number, column: number) => ({
  clientX: 48 + (column - 0.5) * 64,
  clientY: 22 + (row - 0.5) * 20,
});

beforeEach(() => {
  vi.restoreAllMocks();
  askForFile.mockReset();
  askWhatToDo.mockReset();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: BOOK, requested: null });
  vi.spyOn(workbookApi, "open").mockResolvedValue(BOOK);
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockImplementation((_session, _sheet, row, column) =>
    Promise.resolve({ text: `=F${row}C${column}`, style: 0, note: null }),
  );
  vi.spyOn(workbookApi, "edit").mockImplementation((_session, sheet, row, column) =>
    Promise.resolve(edited(sheet, row, column)),
  );
  vi.spyOn(workbookApi, "helps").mockResolvedValue({ functions: [], names: [], tables: [] });
  vi.spyOn(workbookApi, "edge").mockResolvedValue({ row: 1_048_576, column: 1 });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "clear").mockResolvedValue(edited(0, 1, 1));
  vi.spyOn(workbookApi, "undo").mockResolvedValue(edited(0, 1, 1));
  vi.spyOn(workbookApi, "redo").mockResolvedValue(edited(0, 1, 1));
  vi.spyOn(workbookApi, "save").mockResolvedValue({ ...CHANGED, unsaved: false });
});

describe("elegir", () => {
  it("con las flechas, y la barra muestra lo que tiene la celda", async () => {
    await openBook();
    expect(editor()).toHaveFocus();
    press("ArrowDown");
    press("ArrowRight");
    await settle();
    // Entró en la combinada B2:C3: se escribe en su primera celda.
    expect(cellName()).toBe("B2");
    expect(bar()).toHaveValue("=F2C2");
    press("ArrowRight");
    expect(cellName()).toBe("D2");
  });

  it("con el ratón, y arrastrando se elige el rango que borra Supr", async () => {
    await openBook();
    const grid = screen.getByTestId("grid");
    fireEvent.pointerDown(grid, spotOf(5, 4));
    fireEvent.pointerMove(grid, spotOf(7, 5));
    fireEvent.pointerUp(grid);
    expect(cellName()).toBe("D5");
    press("Delete");
    await settle();
    expect(vi.mocked(workbookApi.clear).mock.calls[0].slice(1)).toEqual([
      0,
      { top: 5, left: 4, bottom: 7, right: 5 },
    ]);
  });

  it("Mayús con las flechas extiende sin mover la celda activa", async () => {
    await openBook();
    press("ArrowDown", { shiftKey: true });
    expect(cellName()).toBe("A1");
    press("Delete");
    await settle();
    expect(vi.mocked(workbookApi.clear).mock.calls[0][2]).toMatchObject({ bottom: 2, right: 1 });
  });
});

it("Ctrl con una flecha va donde diga el Python, sin pasar de lo que muestra la ventana", async () => {
  await openBook();
  press("ArrowDown", { ctrlKey: true });
  await settle();
  expect(vi.mocked(workbookApi.edge).mock.calls[0].slice(1)).toEqual([
    0,
    { row: 1, column: 1 },
    1,
    0,
  ]);
  expect(cellName()).toBe("A100");
});

describe("señalar en una fórmula", () => {
  it("un clic mete la celda, el arrastre el rango, y otro clic la cambia", async () => {
    await openBook();
    const grid = screen.getByTestId("grid");
    write("=SUMA(");
    fireEvent.pointerDown(grid, spotOf(5, 1));
    expect(editor()).toHaveValue("=SUMA(A5");
    fireEvent.pointerMove(grid, spotOf(7, 2));
    fireEvent.pointerUp(grid);
    expect(editor()).toHaveValue("=SUMA(A5:B7");
    fireEvent.pointerDown(grid, spotOf(8, 4));
    fireEvent.pointerUp(grid);
    expect(editor()).toHaveValue("=SUMA(D8");
    expect(cellName()).toBe("A1");
    write("=SUMA(D8;");
    fireEvent.pointerDown(grid, spotOf(9, 4));
    fireEvent.pointerUp(grid);
    press("Enter");
    await settle();
    expect(written()).toEqual([[0, 1, 1, "=SUMA(D8;D9"]]);
  });

  it("también desde la barra y en medio de la fórmula", async () => {
    await openBook();
    act(() => bar().focus());
    await settle();
    write("=A2+*2");
    (bar() as HTMLTextAreaElement).setSelectionRange(4, 4);
    const grid = screen.getByTestId("grid");
    fireEvent.pointerDown(grid, spotOf(5, 4));
    fireEvent.pointerUp(grid);
    expect(bar()).toHaveValue("=A2+D5*2");
    expect((bar() as HTMLTextAreaElement).selectionStart).toBe(6);
  });

  it("si la fórmula está completa, el clic la deja y elige la celda", async () => {
    await openBook();
    write("=A2");
    fireEvent.pointerDown(screen.getByTestId("grid"), spotOf(5, 4));
    await settle();
    expect(written()).toEqual([[0, 1, 1, "=A2"]]);
    expect(cellName()).toBe("D5");
  });
});

describe("escribir", () => {
  it("encima de la celda, y Enter tras Tab vuelve a la columna donde empezó", async () => {
    await openBook();
    write("5");
    press("Tab");
    write("6");
    press("Enter");
    expect(cellName()).toBe("A2");
    await settle();
    expect(written()).toEqual([
      [0, 1, 1, "5"],
      [0, 1, 2, "6"],
    ]);
  });

  it("F2 corrige lo que había y Escape lo deja como estaba", async () => {
    await openBook();
    press("F2");
    await settle();
    expect(editor()).toHaveValue("=F1C1");
    write("=F1C1+1");
    press("Escape");
    expect(editor()).toHaveValue("");
    press("F2");
    await settle();
    write("=2");
    press("Enter");
    await settle();
    expect(written()).toEqual([[0, 1, 1, "=2"]]);
  });

  it("en la barra, y el teclado vuelve a la hoja", async () => {
    await openBook();
    act(() => bar().focus());
    await settle();
    write("=SUM(A2;A3)");
    expect(editor()).toHaveValue("=SUM(A2;A3)");
    press("Enter");
    await settle();
    expect(written()).toEqual([[0, 1, 1, "=SUM(A2;A3)"]]);
    expect(editor()).toHaveFocus();
    expect(cellName()).toBe("A2");
  });

  it("si no se admite, dice por qué y devuelve el texto a su celda", async () => {
    vi.spyOn(workbookApi, "edit").mockRejectedValue(new Error("Falta un paréntesis."));
    await openBook();
    write("=SUM(");
    press("Enter");
    await settle();
    expect(screen.getByRole("alert")).toHaveTextContent("Falta un paréntesis.");
    expect(cellName()).toBe("A1");
    expect(editor()).toHaveValue("=SUM(");
    press("Escape");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("Alt+Enter mete un salto donde está el cursor, en la celda y en la barra", async () => {
    await openBook();
    for (const field of [editor, bar]) {
      act(() => field().focus());
      await settle();
      write("unodos");
      (field() as HTMLTextAreaElement).setSelectionRange(3, 3);
      press("Enter", { altKey: true });
      expect(field()).toHaveValue("uno\ndos");
      expect((field() as HTMLTextAreaElement).selectionStart).toBe(4);
      press("Enter");
      await settle();
    }
    expect(written().map((call) => call[3])).toEqual(["uno\ndos", "uno\ndos"]);
  });

  it("la barra muestra siempre una línea entera", async () => {
    await openBook();
    Object.defineProperty(bar(), "clientHeight", { value: 27 });
    bar().scrollTop = 21;
    fireEvent.scroll(bar());
    expect(bar().scrollTop).toBe(27);
  });

  it("vuelve a pedir las medidas si una fila cambió de alto", async () => {
    await openBook();
    const asked = vi.mocked(workbookApi.layout).mock.calls.length;
    vi.mocked(workbookApi.edit).mockResolvedValueOnce({ ...edited(0, 1, 1), resized: true });
    write("a");
    press("Enter");
    await settle();
    expect(workbookApi.layout).toHaveBeenCalledTimes(asked + 1);
  });

  it("vuelve a pedir las medidas solo si se escribió fuera de lo usado", async () => {
    await openBook();
    const layout = vi.mocked(workbookApi.layout);
    write("5");
    press("Enter");
    await settle();
    expect(layout).toHaveBeenCalledTimes(1);
    vi.spyOn(workbookApi, "edit").mockResolvedValue(edited(0, 40, 1));
    write("5");
    press("Enter");
    await settle();
    expect(layout).toHaveBeenCalledTimes(2);
  });
});

describe("deshacer, rehacer y guardar", () => {
  it("los botones siguen al libro, y deshacer lleva a la hoja y la celda del cambio", async () => {
    await openBook();
    expect(screen.getByRole("button", { name: "Deshacer" })).toBeDisabled();
    write("5");
    press("Enter");
    await settle();
    vi.spyOn(workbookApi, "undo").mockResolvedValue(edited(1, 4, 5));
    fireEvent.click(screen.getByRole("button", { name: "Deshacer" }));
    await settle();
    expect(screen.getByRole("tab", { name: "Avance" })).toHaveAttribute("aria-selected", "true");
    expect(cellName()).toBe("E4");
  });

  it("Ctrl+Z y Ctrl+Y son del texto con el editor abierto", async () => {
    await openBook();
    press("z", { ctrlKey: true });
    press("y", { ctrlKey: true });
    await settle();
    write("5");
    press("z", { ctrlKey: true });
    await settle();
    expect(workbookApi.undo).toHaveBeenCalledTimes(1);
    expect(workbookApi.redo).toHaveBeenCalledTimes(1);
  });

  it("Ctrl+S deja primero lo que se estaba escribiendo", async () => {
    await openBook();
    write("5");
    expect(screen.getByText("Sin guardar")).toBeInTheDocument();
    press("s", { ctrlKey: true });
    await settle();
    expect(written()).toEqual([[0, 1, 1, "5"]]);
    expect(workbookApi.save).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Sin guardar")).toBeNull();
  });
});

describe("salir sin guardar", () => {
  const close = async () => {
    const preventDefault = vi.fn();
    await act(async () => {
      await windowCalls.close?.({ preventDefault });
    });
    return preventDefault.mock.calls.length === 0;
  };

  it("sin cambios cierra sin preguntar", async () => {
    await openBook();
    expect(await close()).toBe(true);
    expect(askWhatToDo).not.toHaveBeenCalled();
  });

  it.each([
    ["Guardar", true, 1],
    ["No guardar", true, 0],
    ["Cancelar", false, 0],
  ])("con algo a medio escribir pregunta, y «%s» hace lo suyo", async (answer, closes, saves) => {
    askWhatToDo.mockResolvedValue(answer);
    await openBook();
    write("5");
    expect(await close()).toBe(closes);
    expect(written()).toHaveLength(1);
    expect(workbookApi.save).toHaveBeenCalledTimes(saves);
  });

  it("si no se pudo guardar, la ventana sigue abierta", async () => {
    askWhatToDo.mockResolvedValue("Guardar");
    vi.spyOn(workbookApi, "save").mockRejectedValue(new Error("El archivo está abierto."));
    await openBook();
    write("5");
    expect(await close()).toBe(false);
    expect(screen.getByRole("alert")).toHaveTextContent("El archivo está abierto.");
  });

  it("antes de abrir otro libro también pregunta", async () => {
    askForFile.mockResolvedValue("/tmp/otro.xlsx");
    askWhatToDo.mockResolvedValue("Cancelar");
    await openBook();
    write("5");
    fireEvent.click(screen.getByRole("button", { name: "Abrir" }));
    await settle();
    expect(askWhatToDo).toHaveBeenCalledTimes(1);
    expect(workbookApi.open).not.toHaveBeenCalled();
  });
});
