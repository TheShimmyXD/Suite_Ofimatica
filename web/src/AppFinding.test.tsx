import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { findingApi, type Listed, type Replaced } from "./api/finding";
import { bookOf, edited, LAYOUT, STYLE } from "./test/sampleBook";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const area = (top: number, left: number, bottom = top, right = left) => ({
  ...{ top, left, bottom, right },
});
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const button = (name: string) => screen.getByRole("button", { name });
const editor = () => screen.getByRole("textbox", { name: "Celda" });
const place = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" }).value;
const box = () => screen.queryByRole("dialog", { name: "Buscar y reemplazar" });
const pick = async (name: string) => {
  fireEvent.click(button(name));
  await settle();
};
const press = async (key: string, held = {}) => {
  fireEvent.keyDown(document.activeElement!, { key, ...held });
  await settle();
};
const write = (name: string, value: string) =>
  fireEvent.change(screen.getByRole("textbox", { name }), { target: { value } });
const calls = (order: "find" | "replace") =>
  vi.mocked(findingApi[order]).mock.calls.map((call) => (call as unknown[]).slice(1));
const found = (row: number, column: number, position = 1, count = 3) =>
  vi.mocked(findingApi.find).mockResolvedValueOnce({ count, position, spot: { row, column } });
const replaced = (rest: Partial<Replaced>) =>
  vi.mocked(findingApi.replace).mockResolvedValueOnce({
    ...{ edited: edited(area(1, 1)), count: 1, stopped_at: null, arrays: 0 },
    ...rest,
  });

const PERA = { what: "pera", whole: false, match_case: false };
const NEXT = { backwards: false, in_values: false };

beforeEach(async () => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(782);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Hoja 1"), requested: null });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "styles").mockResolvedValue([STYLE]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "edit").mockResolvedValue(edited(area(1, 1)));
  vi.spyOn(findingApi, "find").mockResolvedValue({ count: 0, position: 0, spot: null });
  vi.spyOn(findingApi, "replace");
  render(<App />);
  await screen.findByRole("tab", { name: "Hoja 1" });
  await settle();
});

describe("buscar", () => {
  it("se abre con el botón o con sus teclas, y al cerrarlo el teclado vuelve a la hoja", async () => {
    await pick("Buscar y reemplazar (Ctrl+B)");
    expect(screen.getByRole("tab", { name: "Buscar" })).toHaveAttribute("aria-selected", "true");
    await press("Escape");
    expect(box()).toBeNull();
    expect(editor()).toHaveFocus();
    await press("l", { ctrlKey: true });
    expect(screen.getByRole("tab", { name: "Reemplazar" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await pick("Cerrar");
    await press("b", { ctrlKey: true });
    expect(screen.getByRole("textbox", { name: "Buscar:" })).toHaveFocus();
  });

  it("va a la que sigue desde la celda activa, dice cuál es y conserva el teclado", async () => {
    await press("b", { ctrlKey: true });
    write("Buscar:", "pera");
    found(4, 3, 2);
    await press("Enter");
    expect(place()).toBe("C4");
    expect(screen.getByRole("status", { name: "" })).toHaveTextContent("2 de 3 celdas");
    expect(screen.getByRole("textbox", { name: "Buscar:" })).toHaveFocus();
    found(2, 1);
    await press("Enter", { shiftKey: true });
    expect(place()).toBe("A2");
    expect(calls("find")).toEqual([
      [0, PERA, { row: 1, column: 1 }, NEXT, null],
      [0, PERA, { row: 4, column: 3 }, { ...NEXT, backwards: true }, null],
    ]);
  });

  it("con varias celdas elegidas busca solo en ellas y no las suelta", async () => {
    await press("ArrowDown", { shiftKey: true });
    await press("ArrowRight", { shiftKey: true });
    await press("b", { ctrlKey: true });
    write("Buscar:", "pera");
    found(2, 1);
    await press("Enter");
    expect(place()).toBe("A2");
    found(2, 2);
    await press("Enter");
    expect(place()).toBe("B2");
    expect(calls("find").map(([, , from, , within]) => [from, within])).toEqual([
      [{ row: 1, column: 1 }, area(1, 1, 2, 2)],
      [{ row: 2, column: 1 }, area(1, 1, 2, 2)],
    ]);
    // Al volver a la hoja, las flechas salen de la celda activa.
    await press("Escape");
    await press("ArrowDown");
    expect(place()).toBe("B3");
  });

  it("dentro de lo elegido, la hoja se desplaza hasta la que encuentra", async () => {
    vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(120);
    for (let row = 1; row < 10; row += 1) {
      await press("ArrowDown", { shiftKey: true });
    }
    const grid = screen.getByTestId("grid");
    expect(grid.scrollTop).toBeGreaterThan(20);
    await press("b", { ctrlKey: true });
    write("Buscar:", "pera");
    found(2, 1);
    await press("Enter");
    expect(grid.scrollTop).toBe(20);
  });

  it("todos: los lista, va al primero de la hoja y suelta lo elegido, como en Excel", async () => {
    const cell = (row: number, column: number) => ({
      ...{ row, column, name: null, value: "pera", formula: null },
    });
    let respond: (found: Listed) => void = () => {};
    vi.spyOn(findingApi, "findAll").mockReturnValue(
      new Promise((resolve) => {
        respond = resolve;
      }),
    );
    await press("ArrowDown", { shiftKey: true });
    await press("ArrowRight", { shiftKey: true });
    // Lo que se escribe en la hoja se termina antes de buscar, y la lista sale igual.
    await press("b", { ctrlKey: true });
    write("Buscar:", "pera");
    fireEvent.change(editor(), { target: { value: "5" } });
    await pick("Buscar todos");
    // La respuesta llega con lo escrito ya en pantalla, como por la red.
    respond({ count: 2, cells: [cell(1, 2), cell(2, 1)] });
    await settle();
    expect(vi.mocked(findingApi.findAll).mock.lastCall?.slice(1)).toEqual([
      ...[0, PERA, false, area(1, 1, 2, 2)],
    ]);
    expect(screen.getByText("2 celdas encontradas")).toBeInTheDocument();
    expect(place()).toBe("B1");
    await press("ArrowDown");
    expect(place()).toBe("A2");
    expect(screen.getByRole("listbox")).toHaveFocus();
    // Lo elegido ya es una sola celda: el siguiente se busca en toda la hoja.
    await pick("Buscar siguiente");
    expect(calls("find")[0][4]).toBeNull();
    // Un cambio en el libro deja vieja la lista.
    fireEvent.change(editor(), { target: { value: "6" } });
    await pick("Buscar siguiente");
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("si no hay, lo dice y no se mueve; al cambiar lo buscado, lo dicho se borra", async () => {
    await press("b", { ctrlKey: true });
    write("Buscar:", "kiwi");
    fireEvent.change(screen.getByRole("combobox", { name: "Buscar en:" }), {
      target: { value: "values" },
    });
    await press("Enter");
    expect(screen.getByText("No se encontró nada con esas opciones.")).toBeInTheDocument();
    expect(place()).toBe("A1");
    expect(calls("find")[0][3]).toEqual({ backwards: false, in_values: true });
    write("Buscar:", "kiw");
    expect(screen.queryByText("No se encontró nada con esas opciones.")).toBeNull();
  });

  it("con el cuadro abierto se puede escribir en la hoja, y buscar deja lo escrito", async () => {
    await press("b", { ctrlKey: true });
    write("Buscar:", "pera");
    const grid = screen.getByTestId("grid");
    fireEvent(
      grid,
      new MouseEvent("pointerdown", { bubbles: true, clientX: 60, clientY: 30, button: 0 }),
    );
    await settle();
    expect(editor()).toHaveFocus();
    fireEvent.change(editor(), { target: { value: "5" } });
    await pick("Buscar siguiente");
    expect(vi.mocked(workbookApi.edit).mock.calls).toHaveLength(1);
    expect(calls("find")).toHaveLength(1);
  });
});

describe("reemplazar", () => {
  const open = async () => {
    await press("l", { ctrlKey: true });
    write("Buscar:", "pera");
    write("Reemplazar con:", "uva");
  };

  it("en la celda activa y va a la que sigue, siempre en lo que muestra la barra", async () => {
    await press("b", { ctrlKey: true });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "values" } });
    await open();
    replaced({});
    found(3, 2, 1, 2);
    await pick("Reemplazar");
    expect(calls("replace")).toEqual([[0, PERA, "uva", area(1, 1)]]);
    expect(calls("find")).toEqual([[0, PERA, { row: 1, column: 1 }, NEXT, null]]);
    expect(place()).toBe("B3");
  });

  it("si la celda activa no lo tiene, lo dice y no se mueve", async () => {
    await open();
    replaced({ count: 0 });
    await pick("Reemplazar");
    expect(screen.getByText(/^La celda activa no tiene/)).toBeInTheDocument();
    expect(calls("find")).toEqual([]);
  });

  it("si la fórmula quedaría mal escrita, lo dice y no sigue", async () => {
    await open();
    replaced({ count: 0, stopped_at: { row: 1, column: 1 } });
    await pick("Reemplazar");
    expect(screen.getByText(/^Se detuvo en A1/)).toBeInTheDocument();
    expect(calls("find")).toEqual([]);
  });

  it("todos: en la hoja entera o solo en lo elegido, y dice cuántas", async () => {
    await open();
    replaced({ count: 4 });
    await pick("Reemplazar todos");
    expect(screen.getByText("Se reemplazó en 4 celdas.")).toBeInTheDocument();
    await press("Escape");
    await press("ArrowDown", { shiftKey: true });
    await press("l", { ctrlKey: true });
    // Lo escrito la última vez sigue ahí.
    replaced({ count: 1 });
    await pick("Reemplazar todos");
    expect(calls("replace")).toEqual([
      [0, PERA, "uva", null],
      [0, PERA, "uva", area(1, 1, 2, 1)],
    ]);
  });
});
