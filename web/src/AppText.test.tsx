import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { filesApi } from "./api/files";
import type { BookView, SheetLayout, TextFormat } from "./api/types";

const { askForFile, askWhereToSave, askWhatToDo } = vi.hoisted(() => ({
  askForFile: vi.fn(),
  askWhereToSave: vi.fn(),
  askWhatToDo: vi.fn(),
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({
  open: askForFile,
  save: askWhereToSave,
  message: askWhatToDo,
}));
vi.mock("@tauri-apps/api/path", () => ({
  documentDir: () => Promise.resolve("/docs"),
  join: (...pieces: string[]) => Promise.resolve(pieces.join("/")),
}));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const CLEAN = { unsaved: false, can_undo: false, can_redo: false };
const CHANGED = { unsaved: true, can_undo: true, can_redo: false };
const FORMAT: TextFormat = { delimiter: ";", decimal: ",", encoding: "cp1252" };
const TAB = { index: 2, name: "Precios", has_cells: true, color: null };
const book = (name: string, text: TextFormat | null, state = CLEAN): BookView => ({
  ...{ name, path: `/tmp/${name}`, is_new: false, tabs: [TAB], hidden: [], state, text },
});
const LAYOUT: SheetLayout = {
  ...{ rows: 10, columns: 6, row_size: 20, column_size: 64, row_bands: [], column_bands: [] },
  ...{ merged: [], row_styles: [], column_styles: [], frozen_rows: 0, frozen_columns: 0 },
  ...{ zoom: 100, shows_grid: true, drawings: [], rules_note: null },
};

/** Deja terminar las órdenes que están en la fila. */
const settle = async () => {
  for (let round = 0; round < 3; round += 1) {
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
  }
};
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const start = async (current: BookView) => {
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: current, requested: null });
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
};
const choose = (label: string, value: string) =>
  fireEvent.change(within(screen.getByRole("dialog")).getByLabelText(label), { target: { value } });

beforeEach(() => {
  vi.restoreAllMocks();
  askForFile.mockReset();
  askWhereToSave.mockReset();
  askWhatToDo.mockReset();
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "save").mockResolvedValue(CLEAN);
  vi.spyOn(filesApi, "list").mockResolvedValue({ recent: [], lost: [] });
  vi.spyOn(filesApi, "backup").mockResolvedValue(null);
});

describe("un CSV abierto", () => {
  it("dice cómo se leyó; un libro, no", async () => {
    await start(book("datos.csv", FORMAT));
    expect(screen.getByRole("region", { name: "Archivo CSV" })).toHaveTextContent(
      "separado por punto y coma, decimales con coma, Windows",
    );
  });

  it("un libro de Excel no lleva la franja", async () => {
    await start(book("obra.xlsx", null));
    expect(screen.queryByRole("region", { name: "Archivo CSV" })).toBeNull();
  });

  it("se vuelve a leer como se elija", async () => {
    const read = vi.spyOn(filesApi, "openText").mockResolvedValue(book("datos.csv", FORMAT));
    await start(book("datos.csv", FORMAT));
    fireEvent.click(button(/Leer de otra forma/));
    choose("Separador", ",");
    choose("Decimales", ".");
    choose("Codificación", "utf-8");
    fireEvent.click(button("Aceptar"));
    await settle();
    expect(read.mock.lastCall?.slice(1)).toEqual([
      "/tmp/datos.csv",
      { delimiter: ",", decimal: ".", encoding: "utf-8" },
    ]);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("con cambios sin guardar pregunta antes de volver a leer", async () => {
    const read = vi.spyOn(filesApi, "openText").mockResolvedValue(book("datos.csv", FORMAT));
    await start(book("datos.csv", FORMAT, CHANGED));
    askWhatToDo.mockResolvedValue("Cancelar");
    fireEvent.click(button(/Leer de otra forma/));
    fireEvent.click(button("Aceptar"));
    await settle();
    expect(askWhatToDo).toHaveBeenCalledTimes(1);
    expect(read).not.toHaveBeenCalled();
  });

  it("Escape cierra el cuadro sin hacer nada", async () => {
    const read = vi.spyOn(filesApi, "openText").mockResolvedValue(book("datos.csv", FORMAT));
    await start(book("datos.csv", FORMAT));
    fireEvent.click(button(/Leer de otra forma/));
    fireEvent.keyDown(screen.getByLabelText("Separador"), { key: "Escape" });
    await settle();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(read).not.toHaveBeenCalled();
  });

  it("guarda la hoja a la vista", async () => {
    await start(book("datos.csv", FORMAT, CHANGED));
    fireEvent.click(button("Guardar"));
    await settle();
    expect(vi.mocked(workbookApi.save).mock.lastCall?.[1]).toBe(TAB.index);
  });

  it("guardar como propone otro CSV, y la franja, un libro de Excel", async () => {
    const save = vi.spyOn(filesApi, "saveAs").mockResolvedValue(book("datos.xlsx", null));
    await start(book("datos.csv", FORMAT));
    askWhereToSave.mockResolvedValue(null);
    fireEvent.keyDown(window, { key: "F12" });
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0]).toMatchObject({
      defaultPath: "/tmp/datos.csv",
      filters: [{ extensions: ["csv", "txt", "tsv"] }],
    });
    askWhereToSave.mockResolvedValue("/tmp/datos.xlsx");
    fireEvent.click(button(/Guardar como libro de Excel/));
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0]).toMatchObject({
      defaultPath: "/tmp/datos.xlsx",
      filters: [{ extensions: ["xlsx"] }],
    });
    expect(save.mock.lastCall?.slice(1)).toEqual(["/tmp/datos.xlsx", TAB.index, null]);
    expect(screen.queryByRole("region", { name: "Archivo CSV" })).toBeNull();
  });
});

describe("guardar un libro como CSV", () => {
  it("pregunta cómo escribirlo y después dónde", async () => {
    const save = vi.spyOn(filesApi, "saveAs").mockResolvedValue(book("obra.csv", FORMAT));
    await start(book("obra.v2.xlsx", null));
    askWhereToSave.mockResolvedValue("/tmp/obra.v2.csv");
    fireEvent.click(button("Más formas de guardar"));
    fireEvent.click(button(/Guardar como CSV/));
    // Se ofrece lo que escribe el Excel del autor.
    expect(screen.getByLabelText("Separador")).toHaveValue(";");
    expect(screen.getByLabelText("Codificación")).toHaveValue("utf-8-sig");
    choose("Codificación", "cp1252");
    fireEvent.click(button("Aceptar"));
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0]).toMatchObject({
      defaultPath: "/tmp/obra.v2.csv",
      filters: [{ extensions: ["csv", "txt", "tsv"] }],
    });
    expect(save.mock.lastCall?.slice(1)).toEqual(["/tmp/obra.v2.csv", TAB.index, FORMAT]);
    expect(screen.getByRole("region", { name: "Archivo CSV" })).toBeInTheDocument();
  });
});
