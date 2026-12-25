import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { ProtectedSheet, workbookApi } from "./api/client";
import { protectionApi } from "./api/protection";
import type { Edited, SheetTab } from "./api/types";
import { validationApi } from "./api/validation";
import { areaOf, layoutOf, MOVED, TYPED, WHY } from "./test/excelProtection";
import { bookOf, cell, edited } from "./test/sampleBook";
import { sendKeys } from "./test/sendKeys";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const editor = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Celda" });
const bar = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Barra de fórmulas" });
const nameBox = () => screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" });
const notice = () => screen.queryByRole("alertdialog");
const grid = () => screen.getByTestId("grid");
const click = (spot: string, options = {}) => {
  const { top, left } = areaOf(spot);
  const place = { clientX: 48 + (left - 0.5) * 64, clientY: 22 + (top - 0.5) * 20, ...options };
  fireEvent.pointerDown(grid(), place);
  fireEvent.pointerUp(grid());
};
const press = async (keys: string) => {
  sendKeys(keys);
  await settle();
};
const written = () => vi.mocked(workbookApi.edit).mock.calls.map((call) => call.slice(2, 5));

/** Abre una hoja de protected.xlsx y va a esa celda con el cuadro de nombres. */
async function openAt(sheet: string, spot: string, lock: SheetTab["lock"] = "open") {
  const book = bookOf(sheet);
  const tabs = [{ ...book.tabs[0], lock }];
  vi.mocked(workbookApi.current).mockResolvedValue({ book: { ...book, tabs }, requested: null });
  vi.mocked(workbookApi.layout).mockResolvedValue(layoutOf(sheet));
  render(<App />);
  await screen.findByRole("tab", { name: sheet });
  await settle();
  nameBox().focus();
  fireEvent.change(nameBox(), { target: { value: spot } });
  fireEvent.keyDown(nameBox(), { key: "Enter" });
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(782);
  vi.spyOn(workbookApi, "current");
  vi.spyOn(workbookApi, "layout");
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "find").mockImplementation((_session, sheet, text) =>
    Promise.resolve({ sheet, area: areaOf(text), whole: false }),
  );
  vi.spyOn(workbookApi, "edit").mockImplementation((_session, _sheet, row, column) =>
    Promise.resolve(edited(cell(row, column))),
  );
  vi.spyOn(workbookApi, "clear").mockResolvedValue(edited(cell(1, 1)));
});
afterEach(cleanup);

// Las que decide la ventana: escribir, F2 y Retroceso. Lo demás lo rechaza el Python.
const KEYS = new Set(["9", "9~", "{F2}", "{BS}"]);
const DECIDED = TYPED.filter(
  ([sheet, spot, [first]]) =>
    KEYS.has(first) && !spot.includes(":") && !(sheet === "Rangos" && spot === "B3"),
);

describe("escribir en una hoja protegida", () => {
  it.each(DECIDED)("%s!%s %s avisa cuando avisa Excel", async (sheet, spot, steps, seen) => {
    await openAt(sheet, spot);
    await press(steps[0]);
    const hasAlert = seen[0] !== null;
    expect(notice() !== null).toBe(hasAlert);
    if (hasAlert) {
      expect(screen.getByText(WHY)).toBeTruthy();
      expect(document.activeElement?.textContent).toBe("Aceptar");
      expect(editor().value).toBe("");
      await press("~");
      expect(notice()).toBeNull();
      expect(document.activeElement).toBe(editor());
      expect(nameBox().value).toBe(spot);
      expect(written()).toEqual([]);
    }
  });

  it("un clic en la barra también avisa, y el teclado vuelve a la hoja", async () => {
    await openAt("Cerrada", "B2");
    act(() => bar().focus());
    await settle();
    expect(notice()).not.toBeNull();
    await press("~");
    expect(notice()).toBeNull();
    expect(document.activeElement).toBe(editor());
  });

  it("lo que rechaza el Python sale en el aviso y no como un error", async () => {
    await openAt("Cerrada", "B2");
    vi.mocked(workbookApi.clear).mockRejectedValue(new ProtectedSheet(WHY));
    await press("{DEL}");
    expect(notice()?.textContent).toContain(WHY);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("no se escribe en ella un elemento de su lista", async () => {
    const pick = vi.spyOn(validationApi, "pick").mockResolvedValue(edited(cell(2, 2)));
    vi.spyOn(validationApi, "choices").mockResolvedValue({ items: ["a"], picked: 0, note: null });
    const rule = { has_list: true, title: "", text: "" };
    vi.mocked(workbookApi.entry).mockResolvedValue({ text: "", style: 0, note: null, rule });
    await openAt("Cerrada", "B2");
    await press("%{DOWN}");
    await press("~");
    expect(notice()).not.toBeNull();
    expect(pick).not.toHaveBeenCalled();
  });

  it("no se corta una celda bloqueada", async () => {
    const copiedText = vi.spyOn(workbookApi, "copiedText").mockResolvedValue("2");
    await openAt("Cerrada", "B2");
    await press("^x");
    expect(notice()).not.toBeNull();
    expect(copiedText).not.toHaveBeenCalled();
  });

  it("abrir una fórmula oculta y salir sin escribir la deja como está", async () => {
    await openAt("Cerrada", "C4");
    vi.mocked(workbookApi.entry).mockResolvedValue({
      ...{ text: "", style: 0, note: null },
      is_hidden: true,
    });
    await press("{TAB}+{TAB}");
    expect(nameBox().value).toBe("C4");
    await press("{F2}~");
    expect(written()).toEqual([]);
    await press("+{TAB}");
    await press("{F2}7~");
    expect(written()).toHaveLength(1);
  });
});

// Con Mayús se prueba en freeCells.test.ts, y Ctrl+E no es de la suite.
const WALKED = MOVED.filter(([, , [keys]]) => keys !== "^e" && !/^\+\{(RIGHT|DOWN)\}$/.test(keys));

describe("moverse por una hoja protegida", () => {
  it.each(WALKED)("%s!%s %s llega a donde llega Excel", async (sheet, spot, [keys], wanted) => {
    // El borde de los datos lo dice el Python, y ahí ya es una celda libre.
    const { top: row, left: column } = areaOf(wanted);
    vi.spyOn(workbookApi, "edge").mockResolvedValue({ row, column });
    await openAt(sheet, spot);
    await press(keys);
    expect(nameBox().value).toBe(wanted.split(":")[0]);
    expect(written()).toHaveLength(keys.startsWith("9") ? 1 : 0);
  });

  it("tecleando seguido, cada valor cae en la siguiente celda libre", async () => {
    await openAt("Cerrada", "C2");
    await press("1{TAB}2{TAB}3{TAB}4~");
    expect(written()).toEqual([
      [2, 3, "1"],
      [2, 5, "2"],
      [2, 8, "3"],
      [2, 9, "4"],
    ]);
    // Enter vuelve a la columna donde empezó el Tab.
    expect(nameBox().value).toBe("C3");
  });

  it("Ctrl+flecha no llega a una celda que no se puede elegir", async () => {
    vi.spyOn(workbookApi, "edge").mockResolvedValue({ row: 2, column: 1 });
    await openAt("SinElegir", "C2");
    await press("^{LEFT}");
    expect(nameBox().value).toBe("C2");
  });

  it("un clic solo elige lo que la hoja deja", async () => {
    await openAt("SinElegir", "C2");
    click("B2");
    expect(nameBox().value).toBe("C2");
    fireEvent.contextMenu(grid(), { clientX: 48 + 96, clientY: 22 + 30 });
    expect(screen.queryByRole("menu")).toBeNull();
    click("C5");
    expect(nameBox().value).toBe("C5");
  });
});

describe("quitar la protección", () => {
  const pick = (name: string) => {
    fireEvent.contextMenu(screen.getByRole("tab"));
    fireEvent.click(screen.getByRole("menuitem", { name }));
  };
  const field = () => screen.getByLabelText<HTMLInputElement>("Contraseña");
  const done = (sheet: string): Edited => edited(cell(1, 1), bookOf(sheet));

  it("sin clave se quita al elegirlo, y ya se puede escribir", async () => {
    await openAt("Cerrada", "B2");
    const unprotect = vi.spyOn(protectionApi, "unprotect").mockResolvedValue(done("Cerrada"));
    vi.mocked(workbookApi.layout).mockResolvedValue(layoutOf("Restos"));
    pick("Desproteger hoja");
    await settle();
    expect(unprotect.mock.calls[0].slice(1)).toEqual([0, ""]);
    click("B2");
    await press("9~");
    expect(notice()).toBeNull();
    expect(written()).toEqual([[2, 2, "9"]]);
    fireEvent.contextMenu(screen.getByRole("tab"));
    expect(screen.queryByRole("menuitem", { name: /Desproteger/ })).toBeNull();
  });

  it("con clave la pide; si no es esa, lo dice y deja corregirla", async () => {
    await openAt("Clave", "B2", "key");
    const unprotect = vi
      .spyOn(protectionApi, "unprotect")
      .mockRejectedValueOnce(new Error("Esa no es la clave."))
      .mockResolvedValue(done("Clave"));
    pick("Desproteger hoja...");
    expect(field().type).toBe("password");
    expect(document.activeElement).toBe(field());
    fireEvent.change(field(), { target: { value: "otra" } });
    fireEvent.keyDown(field(), { key: "Enter" });
    await settle();
    expect(screen.getByRole("alert").textContent).toBe("Esa no es la clave.");
    fireEvent.change(field(), { target: { value: "buena" } });
    fireEvent.click(screen.getByRole("button", { name: "Aceptar" }));
    await settle();
    expect(unprotect.mock.calls.map((call) => call[2])).toEqual(["otra", "buena"]);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(editor());
  });

  it("Escape cierra el cuadro sin quitar nada", async () => {
    const unprotect = vi.spyOn(protectionApi, "unprotect");
    await openAt("Clave", "B2", "key");
    pick("Desproteger hoja...");
    // La tecla se frena, o WebKitGTK la escribiría en la celda.
    expect(fireEvent.keyDown(field(), { key: "Escape" })).toBe(false);
    await settle();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(unprotect).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(editor());
  });
});
