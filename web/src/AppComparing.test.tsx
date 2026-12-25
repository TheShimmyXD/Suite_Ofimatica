import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { comparisonApi, type ComparisonView } from "./api/comparing";
import { filesApi } from "./api/files";
import { bookOf, LAYOUT } from "./test/sampleBook";

const { askForFile } = vi.hoisted(() => ({ askForFile: vi.fn() }));
vi.mock("@tauri-apps/plugin-dialog", () => ({
  open: askForFile,
  save: vi.fn(),
  message: vi.fn(),
}));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const WHOLE = [{ old: 1, new: 1, count: 1_048_576 }];
const VIEW: ComparisonView = {
  book: { ...bookOf("Hoja 1"), name: "libro.respaldo.xlsx" },
  sheet_changes: [],
  pairs: [{ old: 0, new: 0, name: "Hoja 1", rows: WHOLE, columns: WHOLE, differences: [] }],
  counts: {},
  shown: 0,
};
const settle = async () => {
  for (let round = 0; round < 3; round += 1) {
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
  }
};
const option = (name: RegExp) => screen.getByRole("button", { name });
const screenShown = () => screen.queryByRole("main", { name: "Comparación" });
const choose = async (name: RegExp) => {
  fireEvent.click(option(/Más formas de guardar/));
  await settle();
  fireEvent.click(option(name));
  await settle();
};

beforeEach(async () => {
  vi.restoreAllMocks();
  askForFile.mockReset();
  vi.spyOn(filesApi, "list").mockResolvedValue({ recent: [], lost: [] });
  vi.spyOn(filesApi, "backup").mockResolvedValue({
    ...{ name: "libro.respaldo.xlsx", when: "2026-01-02T10:31:00" },
  });
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Hoja 1"), requested: null });
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  // Sin simular fallarían, y su aviso taparía el de la prueba según la carga del equipo.
  vi.spyOn(workbookApi, "annotations").mockResolvedValue({
    ...{ notes: [], links: [], author: "", locked: null },
  });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "save").mockResolvedValue(bookOf("Hoja 1").state);
  for (const reader of [workbookApi, comparisonApi]) {
    vi.spyOn(reader, "styles").mockResolvedValue([]);
    vi.spyOn(reader, "layout").mockResolvedValue(LAYOUT);
    vi.spyOn(reader, "cells").mockResolvedValue([]);
  }
  vi.spyOn(comparisonApi, "withBackup").mockResolvedValue(VIEW);
  vi.spyOn(comparisonApi, "withFile").mockResolvedValue(VIEW);
  vi.spyOn(comparisonApi, "close").mockResolvedValue({});
  render(<App />);
  await settle();
});

it("compara con el respaldo en lugar de la hoja, y Escape vuelve al libro", async () => {
  await choose(/Comparar con el respaldo/);
  expect(screenShown()).toHaveTextContent("Las dos versiones son iguales");
  expect(screen.queryByRole("button", { name: /Más formas de guardar/ })).toBeNull();
  fireEvent.keyDown(window, { key: "Escape" });
  await settle();
  expect(screenShown()).toBeNull();
  expect(comparisonApi.close).toHaveBeenCalledTimes(1);
  expect(option(/Más formas de guardar/)).toBeVisible();
});

it("compara con el archivo que se elija; sin elegir, nada cambia", async () => {
  askForFile.mockResolvedValue(null);
  await choose(/Comparar con otro archivo/);
  expect(comparisonApi.withFile).not.toHaveBeenCalled();
  askForFile.mockResolvedValue("/tmp/viejo.xlsx");
  await choose(/Comparar con otro archivo/);
  expect(vi.mocked(comparisonApi.withFile).mock.lastCall?.[1]).toBe("/tmp/viejo.xlsx");
  expect(screenShown()).not.toBeNull();
});

it("con la comparación a la vista no valen los atajos del libro", async () => {
  await choose(/Comparar con el respaldo/);
  fireEvent.keyDown(window, { key: "s", ctrlKey: true });
  await settle();
  expect(workbookApi.save).not.toHaveBeenCalled();
});

it("si no se pudo comparar, lo dice y sigue en el libro", async () => {
  vi.spyOn(comparisonApi, "withFile").mockRejectedValue(new Error("No se pudo abrir viejo.xlsx."));
  askForFile.mockResolvedValue("/tmp/viejo.xlsx");
  await choose(/Comparar con otro archivo/);
  expect(screen.getByRole("alert")).toHaveTextContent("No se pudo abrir viejo.xlsx.");
  expect(screenShown()).toBeNull();
});

it("sin respaldo, solo se puede comparar con otro archivo", async () => {
  vi.spyOn(filesApi, "backup").mockResolvedValue(null);
  fireEvent.click(option(/Más formas de guardar/));
  await settle();
  expect(option(/Comparar con el respaldo/)).toBeDisabled();
  expect(option(/Comparar con otro archivo/)).toBeEnabled();
});
