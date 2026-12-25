import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { workbookApi } from "../../api/client";
import { comparisonApi, type ComparisonView, type Difference } from "../../api/comparing";
import { bookOf, LAYOUT } from "../../test/sampleBook";
import type { Workbook } from "../workbook/useWorkbook";
import { ComparisonScreen } from "./ComparisonScreen";
import { useComparison } from "./useComparison";

const spot = (row: number, column: number) => ({
  ...{ top: row, left: column, bottom: row, right: column },
});
const value = (row: number, before: string, after: string): Difference => ({
  ...{ kind: "value", old: spot(row, 2), new: spot(row, 2), parts: [], before, after },
});
const WHOLE = [{ old: 1, new: 1, count: 1_048_576 }];
const VIEW: ComparisonView = {
  book: { ...bookOf("Hoja 1"), name: "libro.respaldo.xlsx" },
  sheet_changes: [
    { kind: "renamed", old: 1, new: 1, old_name: "Datos", new_name: "Resumen", is_visible: true },
  ],
  pairs: [
    { old: 0, new: 0, name: "Igual", rows: WHOLE, columns: WHOLE, differences: [] },
    {
      ...{ old: 1, new: 1, name: "Resumen", rows: WHOLE, columns: WHOLE },
      differences: [value(4, "40", "41"), { ...value(5, "", ""), kind: "format", parts: ["fill"] }],
    },
    {
      old: 2,
      new: 2,
      name: "Lista",
      rows: WHOLE,
      columns: WHOLE,
      differences: [value(9, "a", "b")],
    },
  ],
  counts: { value: 2, format: 1, sheets: 1 },
  shown: 3,
};
const API = { port: 1, token: "t", error: null };
const command = ((order) => order(API)) as Workbook["command"];

function Window() {
  const comparison = useComparison({ command });
  return comparison.view === null ? (
    <button onClick={() => void comparison.withBackup()}>Comparar</button>
  ) : (
    <ComparisonScreen comparison={comparison} name="libro.xlsx" zoom={100} theme="light" />
  );
}

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const click = async (one: Element) => {
  fireEvent.click(one);
  await settle();
};
const list = () => screen.getByRole("listbox", { name: "Cambios" });
const texts = () =>
  within(list())
    .getAllByRole("option")
    .map((row) => [...row.children].map((cell) => cell.textContent));
const chosen = () => within(list()).queryByRole("option", { selected: true })?.textContent;

async function compare(view = VIEW) {
  vi.spyOn(comparisonApi, "withBackup").mockResolvedValue(view);
  render(<Window />);
  await click(screen.getByRole("button", { name: "Comparar" }));
}

beforeEach(() => {
  vi.restoreAllMocks();
  for (const api of [comparisonApi, workbookApi]) {
    vi.spyOn(api, "layout").mockResolvedValue(LAYOUT);
    vi.spyOn(api, "styles").mockResolvedValue([]);
    vi.spyOn(api, "cells").mockResolvedValue([]);
  }
  vi.spyOn(comparisonApi, "close").mockResolvedValue({});
});

it("empieza por la primera hoja que cambió, con las dos versiones y la lista", async () => {
  await compare();
  expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Resumen");
  expect(comparisonApi.layout).toHaveBeenCalledExactlyOnceWith(API, 1);
  expect(workbookApi.layout).toHaveBeenCalledExactlyOnceWith(API, 1);
  expect(screen.getByRole("group", { name: "Antes, libro.respaldo.xlsx" })).toBeInTheDocument();
  expect(screen.getByRole("group", { name: "Ahora, libro.xlsx" })).toBeInTheDocument();
  expect(screen.getByText("4 cambios")).toBeInTheDocument();
  expect(screen.getByText("La hoja Datos ahora se llama Resumen")).toBeInTheDocument();
  expect(texts()).toEqual([
    ["Resumen", "B4", "Valor", "40", "41"],
    ["Resumen", "B5", "Relleno", "", ""],
    ["Lista", "B9", "Valor", "a", "b"],
  ]);
});

it("las flechas recorren los cambios y pasan de hoja", async () => {
  await compare();
  for (const key of ["ArrowDown", "ArrowDown", "ArrowDown", "ArrowDown"]) {
    fireEvent.keyDown(list(), { key });
    await settle();
  }
  expect(chosen()).toContain("ListaB9");
  expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Lista");
  expect(workbookApi.layout).toHaveBeenLastCalledWith(API, 2);
  fireEvent.keyDown(list(), { key: "Home" });
  await settle();
  expect(chosen()).toContain("ResumenB4");
  expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Resumen");
});

it("se puede ver una sola clase de cambio", async () => {
  await compare();
  const values = screen.getByRole("button", { name: "Valores 2" });
  await click(values);
  expect(values).toHaveAttribute("aria-pressed", "false");
  expect(texts()).toEqual([["Resumen", "B5", "Relleno", "", ""]]);
  await click(values);
  expect(texts()).toHaveLength(3);
});

it("Escape cierra la comparación y suelta la otra versión", async () => {
  await compare();
  fireEvent.keyDown(window, { key: "Escape" });
  await settle();
  expect(screen.getByRole("button", { name: "Comparar" })).toBeInTheDocument();
  expect(comparisonApi.close).toHaveBeenCalledOnce();
});

it("dos versiones iguales lo dicen, y no hay lista", async () => {
  await compare({
    ...VIEW,
    sheet_changes: [],
    pairs: [VIEW.pairs[0]],
    counts: { sheets: 0 },
    shown: 0,
  });
  expect(screen.getByText("Las dos versiones son iguales")).toBeInTheDocument();
  expect(screen.queryByRole("listbox")).toBeNull();
});

it("con demasiados cambios dice cuántos se listan, y solo pinta los que se ven", async () => {
  const many = Array.from({ length: 5000 }, (_, place) => value(place + 1, "a", "b"));
  const pair = { ...VIEW.pairs[0], differences: many };
  await compare({ ...VIEW, pairs: [pair], counts: { value: 7000 }, shown: 5000 });
  expect(screen.getByText("Se listan los primeros 5,000 de 7,000 cambios.")).toBeInTheDocument();
  expect(texts().length).toBeLessThan(40);
});
