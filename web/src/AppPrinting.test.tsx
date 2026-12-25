import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { filesApi } from "./api/files";
import { printingApi, type PageSettings } from "./api/printing";
import type { Edited } from "./api/types";
import { bookOf, LAYOUT } from "./test/sampleBook";

const { askWhere, paint } = vi.hoisted(() => ({ askWhere: vi.fn(), paint: vi.fn() }));
vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), save: askWhere, message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));
vi.mock("./features/printing/pdfPage", () => ({
  openPage: () => Promise.resolve({ width: 612, height: 792, paint, close: () => {} }),
}));

const NORMAL: PageSettings = {
  ...{ paper: 1, is_landscape: false, scale: 100, fit: null },
  margins: { left: 0.7, right: 0.7, top: 0.75, bottom: 0.75, header: 0.3, footer: 0.3 },
};
const EDITED = {
  ...{ sheets: [0], sheet: 0, area: null, styles: 0, resized: true, annotated: true, book: null },
  state: { unsaved: true, can_undo: true, can_redo: false },
} as unknown as Edited;

let settings: PageSettings;
const settle = async () => {
  for (let round = 0; round < 4; round += 1) {
    await act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
  }
};
const press = async (key: string, more: object = {}) => {
  fireEvent.keyDown(document.activeElement ?? document.body, { key, ...more });
  await settle();
};
const click = async (name: string | RegExp) => {
  fireEvent.click(screen.getByRole("button", { name }));
  await settle();
};
const pick = async (label: string, value: string) => {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
  await settle();
};
const shown = () => screen.queryByRole("main", { name: "Imprimir" });
const field = (label: string) => screen.getByLabelText<HTMLSelectElement>(label);

beforeEach(async () => {
  vi.restoreAllMocks();
  askWhere.mockReset();
  paint.mockReset().mockReturnValue({ done: Promise.resolve(), stop: () => {} });
  settings = NORMAL;
  vi.spyOn(filesApi, "list").mockResolvedValue({ recent: [], lost: [] });
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Hoja 1"), requested: null });
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "annotations").mockResolvedValue({
    ...{ notes: [], links: [], author: "", locked: null },
  });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(printingApi, "settings").mockImplementation(() => Promise.resolve(settings));
  vi.spyOn(printingApi, "setSettings").mockImplementation((_api, _sheet, next) => {
    settings = next;
    return Promise.resolve(EDITED);
  });
  vi.spyOn(printingApi, "pages").mockImplementation((_api, sheets) =>
    Promise.resolve([{ sheet: 0, pages: sheets === null ? 7 : 4, scale: 100 }]),
  );
  vi.spyOn(printingApi, "preview").mockResolvedValue(new Uint8Array([1]));
  vi.spyOn(printingApi, "printers").mockResolvedValue([
    { name: "EPSON_L3250", is_ready: true, is_default: false },
    { name: "HP", is_ready: false, is_default: true },
  ]);
  vi.spyOn(printingApi, "print").mockResolvedValue({ printer: "HP", pages: 4 });
  vi.spyOn(printingApi, "exportPdf").mockResolvedValue({ name: "Mi libro.pdf", pages: 4 });
  render(<App />);
  await settle();
  await press("p", { ctrlKey: true });
});

it("Ctrl+P abre la hoja a la vista, con la impresora del sistema y su primera página", () => {
  expect(shown()).not.toBeNull();
  expect(field("Impresora").value).toBe("HP");
  expect(field("Impresora").selectedOptions[0].text).toBe("HP (sin conexión)");
  expect(printingApi.pages).toHaveBeenLastCalledWith(expect.anything(), [0]);
  expect(printingApi.preview).toHaveBeenLastCalledWith(expect.anything(), [0], 1);
  expect(screen.getByRole("navigation", { name: "Páginas" }).textContent).toContain("de 4");
});

it("Escape vuelve a la hoja, y el botón de la barra abre lo mismo", async () => {
  await press("Escape");
  expect(shown()).toBeNull();
  await click("Imprimir");
  expect(shown()).not.toBeNull();
});

it("pasa de página con los botones, el teclado y escribiendo su número, sin salirse", async () => {
  const last = () => vi.mocked(printingApi.preview).mock.lastCall?.[2];
  await click("Página siguiente");
  expect(last()).toBe(2);
  await press("PageDown");
  expect(last()).toBe(3);
  await press("PageUp");
  expect(last()).toBe(2);
  const box = screen.getByLabelText<HTMLInputElement>("Página que se ve");
  fireEvent.change(box, { target: { value: "4" } });
  fireEvent.submit(box);
  await settle();
  expect(last()).toBe(4);
  const asked = vi.mocked(printingApi.preview).mock.calls.length;
  await press("PageDown");
  fireEvent.change(box, { target: { value: "9" } });
  fireEvent.submit(box);
  await settle();
  expect(vi.mocked(printingApi.preview).mock.calls.length).toBe(asked);
  expect(box.value).toBe("4");
});

it("un ajuste se guarda en la hoja y vuelve a pedir la página", async () => {
  const saved = () => vi.mocked(printingApi.setSettings).mock.lastCall?.slice(1);
  await pick("Orientación", "landscape");
  expect(saved()).toEqual([0, { ...NORMAL, is_landscape: true }]);
  await pick("Papel", "9");
  await pick("Escala", "columns");
  expect(saved()).toEqual([0, { ...NORMAL, is_landscape: true, paper: 9, fit: [1, 0] }]);
  await pick("Márgenes", "narrow");
  expect(settings.margins.left).toBe(0.25);
  expect(field("Márgenes").value).toBe("narrow");
  expect(printingApi.preview).toHaveBeenCalledTimes(5);
});

it("si no se puede, dice por qué y el menú vuelve a lo que tiene la hoja", async () => {
  vi.mocked(printingApi.setSettings).mockRejectedValueOnce(new Error("No cabe."));
  await pick("Márgenes", "wide");
  expect(screen.getByRole("alert").textContent).toBe("No cabe.");
  expect(field("Márgenes").value).toBe("normal");
});

it("los márgenes a mano cambian solo lo escrito, y lo que no es una medida no se acepta", async () => {
  await pick("Márgenes", "ask");
  const top = screen.getByLabelText("Superior");
  const accept = screen.getByRole<HTMLButtonElement>("button", { name: "Aceptar" });
  fireEvent.change(top, { target: { value: "mucho" } });
  expect(accept.disabled).toBe(true);
  fireEvent.change(top, { target: { value: "2,54" } });
  await click("Aceptar");
  expect(settings.margins).toEqual({ ...NORMAL.margins, top: 1 });
  expect(field("Márgenes").value).toBe("custom");
});

it("la escala a mano: un porcentaje, o páginas con el campo vacío para las que hagan falta", async () => {
  await pick("Escala", "ask");
  fireEvent.change(screen.getByLabelText("Porcentaje"), { target: { value: "60" } });
  await click("Aceptar");
  expect([settings.scale, settings.fit]).toEqual([60, null]);
  expect(field("Escala").selectedOptions[0].text).toBe("Escala al 60 %");
  await pick("Escala", "ask");
  fireEvent.click(screen.getByLabelText("Ajustar a"));
  fireEvent.change(screen.getByLabelText("Páginas de ancho"), { target: { value: "2" } });
  fireEvent.change(screen.getByLabelText("Páginas de alto"), { target: { value: "" } });
  await click("Aceptar");
  expect(settings.fit).toEqual([2, 0]);
});

it("Escape en un cuadro cierra solo el cuadro", async () => {
  await pick("Márgenes", "ask");
  fireEvent.keyDown(screen.getByLabelText("Superior"), { key: "Escape" });
  await settle();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(shown()).not.toBeNull();
});

it("imprime todo el libro con sus copias y vuelve a la hoja", async () => {
  await pick("Qué se imprime", "book");
  expect(printingApi.preview).toHaveBeenLastCalledWith(expect.anything(), null, 1);
  await pick("Impresora", "EPSON_L3250");
  await pick("Copias", "0");
  const now = () =>
    screen
      .getAllByRole<HTMLButtonElement>("button", { name: "Imprimir" })
      .find((one) => one.className === "print-now");
  expect(now()?.disabled).toBe(true);
  await pick("Copias", "3");
  await click("Imprimir");
  expect(printingApi.print).toHaveBeenCalledWith(expect.anything(), "EPSON_L3250", 3, null);
  expect(shown()).toBeNull();
});

it("si la impresora falla, se queda y dice por qué", async () => {
  vi.mocked(printingApi.print).mockRejectedValueOnce(new Error("Sin papel."));
  await click("Imprimir");
  expect(shown()).not.toBeNull();
  expect(screen.getByRole("alert").textContent).toBe("Sin papel.");
});

it("exporta a PDF junto al libro y dice cuántas páginas quedaron", async () => {
  askWhere.mockResolvedValue("/tmp/Mi libro");
  await click("Exportar a PDF...");
  expect(printingApi.exportPdf).toHaveBeenCalledWith(expect.anything(), "/tmp/Mi libro.pdf", [0]);
  expect(askWhere.mock.lastCall?.[0].defaultPath).toMatch(/\.pdf$/);
  expect(screen.getByText("Se guardó Mi libro.pdf, con 4 páginas.")).toBeTruthy();
  askWhere.mockResolvedValue(null);
  await click("Exportar a PDF...");
  expect(printingApi.exportPdf).toHaveBeenCalledTimes(1);
});

it("con la pantalla abierta los atajos no cambian el libro", async () => {
  const undo = vi.spyOn(workbookApi, "undo");
  await press("z", { ctrlKey: true });
  expect(undo).not.toHaveBeenCalled();
});

it("una hoja vacía no se imprime", async () => {
  vi.mocked(printingApi.pages).mockResolvedValue([]);
  await pick("Qué se imprime", "book");
  expect(screen.getByText(/No hay nada que imprimir/)).toBeTruthy();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Imprimir" }).disabled).toBe(true);
});
