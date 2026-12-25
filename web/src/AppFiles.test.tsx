import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { filesApi, type KnownFiles } from "./api/files";
import type { BookView, SheetLayout } from "./api/types";

const { askForFile, askWhereToSave, askWhatToDo, documents, windowCalls } = vi.hoisted(() => ({
  askForFile: vi.fn(),
  askWhereToSave: vi.fn(),
  askWhatToDo: vi.fn(),
  documents: vi.fn(),
  windowCalls: { close: null as ((event: { preventDefault: () => void }) => unknown) | null },
}));
vi.mock("@tauri-apps/plugin-dialog", () => ({
  open: askForFile,
  save: askWhereToSave,
  message: askWhatToDo,
}));
vi.mock("@tauri-apps/api/path", () => ({
  documentDir: documents,
  join: (...pieces: string[]) => Promise.resolve(pieces.join("/")),
}));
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
const book = (name: string, state = CLEAN): BookView => ({
  name,
  path: `/tmp/${name}`,
  is_new: false,
  tabs: [{ index: 0, name: "Precios", has_cells: true, color: null }],
  hidden: [],
  state,
});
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
  zoom: 100,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
const WHEN = "2026-01-02T10:31:00";
const RECENT = { path: "/tmp/ayer.xlsx", name: "ayer.xlsx", folder: "/tmp", when: WHEN };
const LOST = { key: "sesion-1", name: "obra.xlsx", folder: "/tmp", when: WHEN };
const NOTHING: KnownFiles = { recent: [], lost: [] };

/** Deja terminar las órdenes que están en la fila. */
const settle = async () => {
  for (let round = 0; round < 3; round += 1) {
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
  }
};
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const notice = () => screen.queryByRole("region", { name: "Cambios sin guardar" });

async function start(files: KnownFiles, current: BookView | null) {
  vi.spyOn(filesApi, "list").mockResolvedValue(files);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: current, requested: null });
  render(<App />);
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  for (const ask of [askForFile, askWhereToSave, askWhatToDo]) {
    ask.mockReset();
  }
  const named = (path: string) => Promise.resolve(book(path.replace("/tmp/", "")));
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "open").mockImplementation((_api, path) => named(path));
  vi.spyOn(workbookApi, "save").mockResolvedValue(CLEAN);
  vi.spyOn(filesApi, "saveAs").mockImplementation((_api, path) => named(path));
  vi.spyOn(filesApi, "recover").mockResolvedValue(book("obra.xlsx", CHANGED));
  vi.spyOn(filesApi, "discard").mockResolvedValue(NOTHING);
  vi.spyOn(filesApi, "discardChanges").mockResolvedValue({});
  vi.spyOn(filesApi, "backup").mockResolvedValue(null);
});

describe("recientes", () => {
  it("se abren desde la pantalla de inicio", async () => {
    await start({ recent: [RECENT], lost: [] }, null);
    const list = screen.getByRole("region", { name: "Libros recientes" });
    fireEvent.click(within(list).getByRole("button", { name: /ayer\.xlsx/ }));
    await settle();
    expect(vi.mocked(workbookApi.open).mock.lastCall?.[1]).toBe(RECENT.path);
    expect(screen.queryByRole("region", { name: "Libros recientes" })).toBeNull();
  });

  it("desde la flecha preguntan antes de dejar un libro con cambios", async () => {
    await start({ recent: [RECENT], lost: [] }, book("obra.xlsx", CHANGED));
    askWhatToDo.mockResolvedValue("Cancelar");
    fireEvent.click(button("Libros recientes"));
    fireEvent.click(button(/ayer\.xlsx/));
    await settle();
    expect(askWhatToDo).toHaveBeenCalledTimes(1);
    expect(workbookApi.open).not.toHaveBeenCalled();
  });

  it("pedir la lista no tapa el error de un libro que no abrió", async () => {
    vi.spyOn(workbookApi, "open").mockRejectedValue(new Error("No existe el archivo."));
    await start({ recent: [RECENT], lost: [] }, null);
    fireEvent.click(button(/ayer\.xlsx/));
    await settle();
    fireEvent.click(button("Libros recientes"));
    await settle();
    expect(screen.getByRole("alert")).toHaveTextContent("No existe el archivo.");
  });
});

describe("libro nuevo", () => {
  const made: BookView = { ...book("Libro1"), path: "Libro1.xlsx", is_new: true };
  const press = (key: string) => fireEvent.keyDown(window, { key, ctrlKey: true });
  const target = "/tmp/presupuesto.xlsx";
  beforeEach(() => {
    vi.spyOn(filesApi, "create").mockResolvedValue(made);
    documents.mockReset().mockResolvedValue("/home/yo/Documentos");
  });

  it.each([
    ["el botón de la barra", () => fireEvent.click(button("Nuevo"))],
    ["la pantalla de inicio", () => fireEvent.click(button("Libro nuevo"))],
    ["Ctrl+U", () => press("u")],
  ])("se empieza con %s", async (_name, act) => {
    await start(NOTHING, null);
    act();
    await settle();
    expect(filesApi.create).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Libro1")).toBeInTheDocument();
    expect(screen.queryByText("Sin guardar")).toBeNull();
  });

  it("pregunta antes de dejar un libro con cambios", async () => {
    await start(NOTHING, book("obra.xlsx", CHANGED));
    askWhatToDo.mockResolvedValue("Cancelar");
    press("u");
    await settle();
    expect(filesApi.create).not.toHaveBeenCalled();
  });

  it.each([
    ["el botón", () => fireEvent.click(button("Guardar"))],
    ["Ctrl+S", () => press("s")],
  ])("la primera vez, %s de guardar pregunta dónde", async (_name, act) => {
    await start(NOTHING, made);
    askWhereToSave.mockResolvedValue(target);
    act();
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0]).toMatchObject({
      defaultPath: "/home/yo/Documentos/Libro1.xlsx",
      filters: [{ extensions: ["xlsx"] }],
    });
    expect(vi.mocked(filesApi.saveAs).mock.lastCall?.[1]).toBe(target);
    expect(workbookApi.save).not.toHaveBeenCalled();
    expect(screen.getByText("presupuesto.xlsx")).toBeInTheDocument();
    // Ya con archivo y sin cambios, no hay nada que guardar.
    expect(button("Guardar")).toBeDisabled();
  });

  it("sin carpeta Documentos se propone solo el nombre", async () => {
    documents.mockRejectedValue(new Error("no hay"));
    await start(NOTHING, made);
    askWhereToSave.mockResolvedValue(null);
    press("s");
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0]).toMatchObject({ defaultPath: "Libro1.xlsx" });
  });

  it("no se deja si al guardarlo no se dijo dónde", async () => {
    await start({ recent: [RECENT], lost: [] }, { ...made, state: CHANGED });
    askWhatToDo.mockResolvedValue("Guardar");
    askWhereToSave.mockResolvedValue(null);
    press("u");
    await settle();
    expect(askWhereToSave).toHaveBeenCalledTimes(1);
    expect(filesApi.create).not.toHaveBeenCalled();
  });

  it("lo que se estaba escribiendo se guarda una sola vez", async () => {
    const edit = vi.spyOn(workbookApi, "edit").mockResolvedValue({
      ...{ sheets: [0], sheet: 0, area: null, styles: 0, resized: false, annotated: false },
      ...{ state: CHANGED, book: null },
    });
    await start(NOTHING, made);
    askWhatToDo.mockResolvedValue("Guardar");
    askWhereToSave.mockResolvedValue(target);
    fireEvent.change(document.activeElement!, { target: { value: "hola" } });
    press("u");
    await settle();
    expect(edit).toHaveBeenCalledTimes(1);
    expect(filesApi.saveAs).toHaveBeenCalledTimes(1);
  });

  it("se deja después de guardarlo", async () => {
    await start(NOTHING, { ...made, state: CHANGED });
    askWhatToDo.mockResolvedValue("Guardar");
    askWhereToSave.mockResolvedValue(target);
    press("u");
    await settle();
    expect(filesApi.saveAs).toHaveBeenCalledTimes(1);
    expect(filesApi.create).toHaveBeenCalledTimes(1);
  });
});

describe("guardar como", () => {
  it.each([
    ["Ctrl+Mayús+S", { key: "S", ctrlKey: true, shiftKey: true }],
    ["F12", { key: "F12" }],
  ])("con %s el libro abierto pasa a ser el nuevo", async (_name, keys) => {
    await start(NOTHING, book("obra.xlsx", CHANGED));
    askWhereToSave.mockResolvedValue("/tmp/copia.xlsx");
    fireEvent.keyDown(document.body, keys);
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0]).toEqual({
      defaultPath: "/tmp/obra.xlsx",
      filters: [{ name: "Libro de Excel", extensions: ["xlsx"] }],
    });
    expect(vi.mocked(filesApi.saveAs).mock.lastCall?.[1]).toBe("/tmp/copia.xlsx");
    expect(workbookApi.save).not.toHaveBeenCalled();
    expect(screen.getByText("copia.xlsx")).toBeInTheDocument();
    expect(screen.queryByText("Sin guardar")).toBeNull();
  });

  it("un libro con macros sigue siendo .xlsm, y cancelar no guarda nada", async () => {
    await start(NOTHING, book("obra.xlsm"));
    askWhereToSave.mockResolvedValue(null);
    fireEvent.click(button("Más formas de guardar"));
    fireEvent.click(button("Guardar como..."));
    await settle();
    expect(askWhereToSave.mock.lastCall?.[0].filters[0].extensions).toEqual(["xlsm"]);
    expect(filesApi.saveAs).not.toHaveBeenCalled();
  });
});

describe("recuperar", () => {
  it("abre lo que quedó sin guardar y quita el aviso", async () => {
    await start({ recent: [], lost: [LOST] }, null);
    expect(notice()).toHaveTextContent("obra.xlsx (2 ene 2026, 10:31)");
    vi.mocked(filesApi.list).mockResolvedValue(NOTHING);
    fireEvent.click(button("Recuperar"));
    await settle();
    expect(vi.mocked(filesApi.recover).mock.lastCall?.[1]).toBe(LOST.key);
    expect(screen.getByText("Sin guardar")).toBeInTheDocument();
    expect(notice()).toBeNull();
  });

  it.each([
    ["Conservar", 0],
    ["Descartar", 1],
  ])("descartar pregunta, y «%s» hace lo suyo", async (answer, times) => {
    await start({ recent: [], lost: [LOST] }, null);
    askWhatToDo.mockResolvedValue(answer);
    fireEvent.click(button("Descartar"));
    await settle();
    expect(filesApi.discard).toHaveBeenCalledTimes(times);
    expect(notice() === null).toBe(times === 1);
  });
});

describe("respaldo", () => {
  it("se ofrece con su hora y trae el libro como cambio sin guardar", async () => {
    await start(NOTHING, book("obra.xlsx"));
    vi.mocked(filesApi.backup).mockResolvedValue({ name: "obra.respaldo.xlsx", when: WHEN });
    const restore = vi.spyOn(filesApi, "restoreBackup").mockResolvedValue({
      sheets: [0],
      sheet: 0,
      area: null,
      styles: 0,
      resized: true,
      state: CHANGED,
      book: book("obra.xlsx", CHANGED),
    });
    fireEvent.click(button("Más formas de guardar"));
    await settle();
    fireEvent.click(button(/Volver al respaldo.*10:31/));
    await settle();
    expect(restore.mock.lastCall?.[1]).toBe(0);
    expect(screen.getByText("Sin guardar")).toBeInTheDocument();
  });

  it("sin respaldo no se puede elegir", async () => {
    await start(NOTHING, book("obra.xlsx"));
    fireEvent.click(button("Más formas de guardar"));
    await settle();
    expect(button("Volver al respaldo")).toBeDisabled();
  });
});

describe("cerrar", () => {
  it.each([
    ["No guardar", 1],
    ["Cancelar", 0],
  ])("con «%s» la copia de recuperación se olvida %i veces", async (answer, times) => {
    await start(NOTHING, book("obra.xlsx", CHANGED));
    askWhatToDo.mockResolvedValue(answer);
    await act(async () => {
      await windowCalls.close?.({ preventDefault: () => {} });
    });
    expect(filesApi.discardChanges).toHaveBeenCalledTimes(times);
  });
});
