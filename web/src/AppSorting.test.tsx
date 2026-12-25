import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { listsApi, type FilterView, type ListView } from "./api/lists";
import { bookOf, edited, LAYOUT, STYLE } from "./test/sampleBook";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const LIST = { top: 1, left: 1, bottom: 9, right: 2 };
const TABLE = { top: 20, left: 1, bottom: 29, right: 2 };
const CELL = { top: 1, left: 1, bottom: 1, right: 1 };

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const button = (name: string) => screen.getByRole("button", { name });
const pick = async (name: string) => {
  fireEvent.click(button(name));
  await settle();
};
const calls = (order: "sortByCell" | "sort" | "toggle" | "clear" | "reapply") =>
  vi.mocked(listsApi[order]).mock.calls.map((call) => (call as unknown[]).slice(1));

async function openBook(filters: FilterView[] = []) {
  vi.spyOn(workbookApi, "layout").mockResolvedValue({ ...LAYOUT, filters });
  render(<App />);
  await screen.findByRole("tab", { name: "Hoja 1" });
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(782);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Hoja 1"), requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([STYLE]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(listsApi, "sortByCell").mockResolvedValue({ edited: edited(LIST), wider: null });
  vi.spyOn(listsApi, "sort").mockResolvedValue(edited(LIST));
  vi.spyOn(listsApi, "toggle").mockResolvedValue(edited(LIST));
  vi.spyOn(listsApi, "clear").mockResolvedValue(edited(LIST));
  vi.spyOn(listsApi, "reapply").mockResolvedValue(edited(LIST));
});

describe("ordenar desde la cinta", () => {
  it("por la columna de la celda activa, en los dos sentidos, sin preguntar", async () => {
    await openBook();
    await pick("Ordenar de A a Z");
    await pick("Ordenar de Z a A");
    expect(calls("sortByCell").map(([, , , descends, widens]) => [descends, widens])).toEqual([
      [false, null],
      [true, null],
    ]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("si lo elegido es parte de una lista, pregunta y manda la respuesta", async () => {
    vi.mocked(listsApi.sortByCell).mockResolvedValueOnce({ edited: null, wider: LIST });
    await openBook();
    await pick("Ordenar de Z a A");
    const asked = within(screen.getByRole("dialog", { name: "Advertencia antes de ordenar" }));
    fireEvent.click(screen.getByRole("radio", { name: "Continuar con la selección actual" }));
    fireEvent.click(asked.getByRole("button", { name: "Ordenar" }));
    await settle();
    expect(calls("sortByCell")[1]).toEqual([0, CELL, { row: 1, column: 1 }, true, false]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("cancelar el aviso no ordena", async () => {
    vi.mocked(listsApi.sortByCell).mockResolvedValueOnce({ edited: null, wider: LIST });
    await openBook();
    await pick("Ordenar de A a Z");
    await pick("Cancelar");
    expect(calls("sortByCell")).toHaveLength(1);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("'Ordenar' abre el cuadro con la lista, y al aceptar la ordena y se cierra", async () => {
    const list = {
      area: LIST,
      has_heading: true,
      headings: ["Fruta", "Precio"],
      kinds: ["text", "number"],
    } satisfies ListView;
    vi.spyOn(listsApi, "list").mockResolvedValue(list);
    await openBook();
    await pick("Ordenar");
    const column = screen.getByRole("combobox", { name: "Columna del nivel 1" });
    fireEvent.change(column, { target: { value: "2" } });
    await pick("Aceptar");
    expect(calls("sort")).toEqual([
      [0, { area: LIST, has_heading: true }, [{ column: 2, descends: false }], false],
    ]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("filtrar desde la cinta", () => {
  it("sin filtro solo se puede poner", async () => {
    await openBook();
    expect(button("Filtro")).toHaveAttribute("aria-pressed", "false");
    expect(button("Borrar lo que filtra")).toBeDisabled();
    expect(button("Volver a aplicar el filtro")).toBeDisabled();
    await pick("Filtro");
    expect(calls("toggle")).toEqual([[0, CELL]]);
  });

  it("con algo filtrado se borra y se vuelve a aplicar", async () => {
    await openBook([{ area: LIST, filtering: [2], in_table: false }]);
    expect(button("Filtro")).toHaveAttribute("aria-pressed", "true");
    await pick("Borrar lo que filtra");
    await pick("Volver a aplicar el filtro");
    expect([calls("clear"), calls("reapply")]).toEqual([[[0, CELL]], [[0, CELL]]]);
  });

  it("con las flechas puestas y nada filtrado, no hay qué borrar", async () => {
    await openBook([{ area: LIST, filtering: [], in_table: false }]);
    expect(button("Filtro")).toHaveAttribute("aria-pressed", "true");
    expect(button("Borrar lo que filtra")).toBeDisabled();
  });

  it("el de una tabla cuenta solo estando en ella, y manda sobre el de la hoja", async () => {
    await openBook([{ area: TABLE, filtering: [1], in_table: true }]);
    expect(button("Filtro")).toHaveAttribute("aria-pressed", "false");
  });

  it("en la tabla se ve lo de la tabla", async () => {
    await openBook([
      { area: { ...LIST, top: 40, bottom: 49 }, filtering: [], in_table: false },
      { area: LIST, filtering: [1], in_table: true },
    ]);
    expect(button("Borrar lo que filtra")).toBeEnabled();
  });
});
