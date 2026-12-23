import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { BookView, SheetLayout } from "./api/types";

const { askForFile } = vi.hoisted(() => ({ askForFile: vi.fn() }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: askForFile, message: vi.fn() }));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => false,
}));

const BOOK: BookView = {
  name: "obra.xlsx",
  path: "/tmp/obra.xlsx",
  is_new: false,
  tabs: [
    { index: 0, name: "Gráfico", has_cells: false, color: null },
    { index: 2, name: "Precios", has_cells: true, color: null },
    { index: 3, name: "Avance", has_cells: true, color: null },
  ],
  hidden: [],
  state: { unsaved: false, can_undo: false, can_redo: false },
};
const LAYOUT: SheetLayout = {
  rows: 3,
  columns: 2,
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

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: null, requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
});

describe("App", () => {
  it("abre el libro con que se lanzó, en su primera hoja con celdas", async () => {
    vi.spyOn(workbookApi, "current").mockResolvedValue({ book: null, requested: BOOK.path });
    const open = vi.spyOn(workbookApi, "open").mockResolvedValue(BOOK);
    render(<App />);
    expect(await screen.findByRole("tab", { name: "Precios" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(open.mock.calls[0][1]).toBe(BOOK.path);
    expect(screen.getByText("obra.xlsx")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Gráfico" })).toBeDisabled();
  });

  it("cambia de hoja con su posición en el libro", async () => {
    vi.spyOn(workbookApi, "current").mockResolvedValue({ book: BOOK, requested: null });
    render(<App />);
    fireEvent.click(await screen.findByRole("tab", { name: "Avance" }));
    await vi.waitFor(() =>
      expect(screen.getByRole("tab", { name: "Avance" })).toHaveAttribute("aria-selected", "true"),
    );
    expect(vi.mocked(workbookApi.layout).mock.lastCall?.[1]).toBe(3);
  });

  it("muestra por qué no se pudo abrir y deja la pantalla lista", async () => {
    askForFile.mockResolvedValue("/tmp/malo.xls");
    vi.spyOn(workbookApi, "open").mockRejectedValue(new Error("Es un libro antiguo."));
    render(<App />);
    await screen.findByText("Abre un libro o empieza uno nuevo.");
    fireEvent.click(screen.getByRole("button", { name: "Abrir" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Es un libro antiguo.");
  });

  it("recuerda el tema", async () => {
    const { unmount } = render(<App />);
    fireEvent.click(await screen.findByRole("button", { name: "Tema oscuro" }));
    unmount();
    render(<App />);
    expect(await screen.findByRole("button", { name: "Tema claro" })).toBeInTheDocument();
    expect(document.documentElement.dataset.theme).toBe("dark");
  });
});
