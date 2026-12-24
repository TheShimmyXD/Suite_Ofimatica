import { act, createEvent, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import type { Area, BookView, Edited, SheetLayout, StyleView } from "./api/types";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const STATE = { unsaved: true, can_undo: true, can_redo: false };
const bookOf = (...names: string[]): BookView => ({
  name: "obra.xlsx",
  path: "/tmp/obra.xlsx",
  is_new: false,
  tabs: names.map((name, index) => ({ index, name, has_cells: true, color: null })),
  hidden: [],
  state: STATE,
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
const STYLE: StyleView = {
  family: "Calibri",
  size: 14.67,
  line: 20,
  bold: false,
  italic: false,
  strike: false,
  underline: null,
  color: null,
  fill: null,
  gradient: null,
  left: null,
  right: null,
  top: null,
  bottom: null,
  horizontal: null,
  vertical: null,
  wrap: false,
  shrink: false,
  indent: 0,
  points: 11,
  number_format: "General",
};
const cell = (row: number, column: number): Area => ({
  top: row,
  left: column,
  bottom: row,
  right: column,
});
const edited = (area: Area, book: BookView | null = null, sheet = 0): Edited => ({
  sheets: [sheet],
  sheet,
  area,
  styles: 1,
  resized: false,
  state: STATE,
  book,
});

/** Lo que tiene el portapapeles del sistema. */
let system = "";
let isBlocked = false;
class Item {
  constructor(readonly parts: Record<string, Promise<Blob>>) {}
}
const clipboard = {
  write: async ([item]: Item[]) => {
    const blob = await item.parts["text/plain"];
    if (isBlocked) {
      throw new Error("ocupado");
    }
    system = await blob.text();
  },
  readText: vi.fn(() => Promise.resolve(system)),
};

const grid = () => screen.getByTestId("grid");
const editor = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Celda" });
const cellName = () =>
  screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" }).value;
const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 5)));
const at = (row: number, column: number) => ({
  clientX: 48 + (column - 0.5) * 64,
  clientY: 22 + (row - 0.5) * 20,
});
const click = (row: number, column: number) => {
  fireEvent.pointerDown(grid(), { button: 0, ...at(row, column) });
  fireEvent.pointerUp(grid());
};
const press = async (key: string, ctrlKey = true) => {
  fireEvent.keyDown(editor(), { key, ctrlKey });
  await settle();
};
/** Ctrl+V: el navegador avisa con lo que tiene el sistema. */
const paste = async (text = system) => {
  const event = createEvent.paste(editor(), { clipboardData: { getData: () => text } });
  fireEvent(editor(), event);
  await settle();
  return event;
};
const openMenu = (row: number, column: number) => fireEvent.contextMenu(grid(), at(row, column));
const labels = () => screen.getAllByRole("menuitem").map((item) => item.textContent);
const pick = async (name: string) => {
  fireEvent.click(screen.getByRole("menuitem", { name }));
  await settle();
};
/** Con qué se llamó, sin la sesión. */
const sent = (name: "paste" | "cut" | "pasteText" | "repeat" | "copiedText" | "fill") =>
  vi.mocked(workbookApi[name]).mock.calls.map((call) => call.slice(1));
const copiedFrom = (area: Area) => expect.objectContaining({ sheet: 0, area }) as unknown;

async function openBook() {
  render(<App />);
  await screen.findByRole("tab", { name: "Precios" });
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  [system, isBlocked] = ["", false];
  clipboard.readText.mockReset().mockImplementation(() => Promise.resolve(system));
  vi.stubGlobal("ClipboardItem", Item);
  Object.defineProperty(navigator, "clipboard", { value: clipboard, configurable: true });
  Object.defineProperty(document, "execCommand", { value: vi.fn(() => false), writable: true });
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(400);
  const book = bookOf("Precios", "Avance");
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book, requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([STYLE]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue(LAYOUT);
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null });
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "copiedText").mockResolvedValue("5\r\n");
  vi.spyOn(workbookApi, "paste").mockResolvedValue(edited({ ...cell(4, 3), bottom: 5 }));
  vi.spyOn(workbookApi, "pasteText").mockResolvedValue(edited(cell(4, 3)));
  vi.spyOn(workbookApi, "repeat").mockResolvedValue(edited(cell(2, 2)));
  vi.spyOn(workbookApi, "fill").mockResolvedValue(edited({ ...cell(2, 2), bottom: 5 }));
  vi.spyOn(workbookApi, "undo").mockResolvedValue(edited({ ...cell(2, 2), bottom: 5 }));
  vi.spyOn(workbookApi, "cut").mockResolvedValue(
    edited(cell(4, 3), bookOf("Precios", "Avance"), 0),
  );
});

describe("copiar y pegar", () => {
  it("copia el texto al sistema y pega las celdas, no el texto", async () => {
    await openBook();
    click(2, 2);
    await press("c");
    expect([system, sent("copiedText")]).toEqual(["5\r\n", [[0, cell(2, 2)]]]);
    click(4, 3);
    // Linux devuelve el salto a su manera.
    const event = await paste("5\n");
    expect(event.defaultPrevented).toBe(true);
    expect(sent("paste")).toEqual([[0, cell(4, 3), copiedFrom(cell(2, 2)), "all", false]]);
    expect(sent("pasteText")).toEqual([]);
    expect(cellName()).toBe("C4");
  });

  it("se puede pegar varias veces", async () => {
    await openBook();
    await press("c");
    await paste();
    await paste();
    expect(sent("paste")).toHaveLength(2);
  });

  it("lo que se copió después en otro programa manda", async () => {
    await openBook();
    await press("c");
    await paste("de fuera");
    expect(sent("paste")).toEqual([]);
    expect(sent("pasteText")).toEqual([[0, cell(1, 1), "de fuera"]]);
  });

  it("un portapapeles sin texto no hace nada", async () => {
    await openBook();
    await paste("");
    expect(sent("pasteText")).toEqual([]);
  });

  it("con Escape ya no es de este libro: queda su texto", async () => {
    await openBook();
    await press("c");
    await press("Escape", false);
    await paste();
    expect([sent("paste"), sent("pasteText")]).toEqual([[], [[0, cell(1, 1), "5\r\n"]]]);
  });

  it("si el sistema no lo admite, lo dice y no pega lo de antes como si fuera nuevo", async () => {
    await openBook();
    isBlocked = true;
    await press("c");
    expect(screen.getByRole("alert").textContent).toContain("portapapeles");
    openMenu(1, 1);
    expect(labels()).not.toContain("Pegar valores");
  });

  it("mientras se escribe, Ctrl+C y el pegado son del texto", async () => {
    await openBook();
    fireEvent.change(editor(), { target: { value: "ab" } });
    await press("c");
    const event = await paste("x");
    expect(event.defaultPrevented).toBe(false);
    expect([sent("copiedText"), sent("pasteText")]).toEqual([[], []]);
  });
});

describe("cortar", () => {
  it("lleva las celdas una sola vez", async () => {
    await openBook();
    click(2, 2);
    await press("x");
    click(4, 3);
    await paste();
    expect(sent("cut")).toEqual([[0, cell(4, 3), copiedFrom(cell(2, 2))]]);
    expect(cellName()).toBe("C4");
    await paste();
    expect(sent("cut")).toHaveLength(1);
    expect(sent("pasteText")).toHaveLength(1);
  });

  it("si no se pudo, lo cortado sigue ahí", async () => {
    await openBook();
    vi.mocked(workbookApi.cut).mockRejectedValueOnce(new Error("No cabe."));
    await press("x");
    await paste();
    expect(screen.getByRole("alert").textContent).toBe("No cabe.");
    await paste();
    expect(sent("cut")).toHaveLength(2);
  });

  it("no ofrece pegado especial", async () => {
    await openBook();
    await press("x");
    openMenu(1, 1);
    expect(labels()).not.toContain("Pegar valores");
  });
});

describe("el menú del clic derecho", () => {
  it.each([
    ["Pegar valores", "values", false],
    ["Pegar fórmulas", "formulas", false],
    ["Pegar formato", "formats", false],
    ["Pegar traspuesto", "all", true],
  ])("%s", async (name, kind, turns) => {
    await openBook();
    openMenu(2, 2);
    expect(labels()).not.toContain(name);
    await pick("Copiar");
    openMenu(4, 3);
    await pick(name);
    expect(sent("paste")).toEqual([[0, cell(4, 3), copiedFrom(cell(2, 2)), kind, turns]]);
  });

  it("Pegar llega como un Ctrl+V donde el navegador lo permite", async () => {
    await openBook();
    let typed: Element | null = null;
    const command = vi.mocked(document.execCommand).mockImplementation(() => {
      typed = document.activeElement;
      return true;
    });
    openMenu(4, 3);
    // Un clic de verdad le da el teclado al botón.
    screen.getByRole("menuitem", { name: "Pegar" }).focus();
    await pick("Pegar");
    expect(command).toHaveBeenCalledWith("paste");
    expect(typed).toBe(editor());
    expect(clipboard.readText).not.toHaveBeenCalled();
  });

  it("donde no, Pegar lee el texto del sistema", async () => {
    await openBook();
    system = "7";
    openMenu(4, 3);
    await pick("Pegar");
    expect(sent("pasteText")).toEqual([[0, cell(4, 3), "7"]]);
  });

  it("sin permiso para leer lo dice, y no pega una copia vieja", async () => {
    await openBook();
    clipboard.readText.mockRejectedValue(new Error("sin permiso"));
    await press("c");
    openMenu(5, 3);
    await pick("Pegar");
    expect(screen.getByRole("alert").textContent).toContain("Ctrl+V");
    expect(sent("paste")).toEqual([]);
  });

  it("también en los encabezados, con la columna entera", async () => {
    await openBook();
    fireEvent.contextMenu(grid(), { clientX: 48 + 1.5 * 64, clientY: 10 });
    await pick("Copiar");
    const column = { top: 1, left: 2, bottom: 1_048_576, right: 2 };
    expect(sent("copiedText")).toEqual([[0, column]]);
  });
});

describe("lo copiado y los cambios del libro", () => {
  it("si entran o salen filas, su sitio ya no vale", async () => {
    await openBook();
    await press("c");
    const area = { top: 1, left: 1, bottom: 1, right: 16_384 };
    vi.spyOn(workbookApi, "undo").mockResolvedValue(edited(area, bookOf("Precios", "Avance")));
    await press("z");
    await paste();
    expect([sent("paste"), sent("pasteText").length]).toEqual([[], 1]);
  });

  it("un cambio en una celda no lo quita", async () => {
    await openBook();
    await press("c");
    vi.spyOn(workbookApi, "undo").mockResolvedValue(edited(cell(1, 1)));
    await press("z");
    await paste();
    expect(sent("paste")).toHaveLength(1);
  });
});

const button = (name: RegExp | string) => screen.getByRole("button", { name });

describe("los botones de la cinta", () => {
  it("copian, cortan y pegan como las teclas", async () => {
    await openBook();
    click(2, 2);
    expect(button("Pegado especial")).toBeDisabled();
    fireEvent.click(button(/^Copiar \(/));
    await settle();
    expect(system).toBe("5\r\n");
    click(4, 3);
    fireEvent.click(button("Pegado especial"));
    fireEvent.click(button("Pegar valores"));
    await settle();
    expect(sent("paste")).toEqual([[0, cell(4, 3), copiedFrom(cell(2, 2)), "values", false]]);
    fireEvent.click(button(/^Cortar/));
    await settle();
    fireEvent.click(button("Pegar"));
    await settle();
    expect(sent("cut")).toHaveLength(1);
  });

  it("se apagan mientras se escribe", async () => {
    await openBook();
    fireEvent.change(editor(), { target: { value: "ab" } });
    for (const name of ["Pegar", /^Copiar \(/, /^Cortar/, /^Copiar formato/]) {
      expect(button(name)).toBeDisabled();
    }
  });
});

describe("copiar formato", () => {
  const brush = () => button(/^Copiar formato/);

  it("con un clic, sirve una sola vez", async () => {
    await openBook();
    click(2, 2);
    fireEvent.click(brush());
    expect(brush()).toHaveAttribute("aria-pressed", "true");
    click(4, 3);
    await settle();
    expect(brush()).toHaveAttribute("aria-pressed", "false");
    click(5, 3);
    await settle();
    expect(sent("paste")).toEqual([[0, cell(4, 3), copiedFrom(cell(2, 2)), "formats", false]]);
  });

  it("con doble clic, hasta Escape", async () => {
    await openBook();
    fireEvent.click(brush());
    fireEvent.click(brush());
    fireEvent.doubleClick(brush());
    click(4, 3);
    await settle();
    click(5, 3);
    await settle();
    await press("Escape", false);
    click(6, 3);
    await settle();
    expect(sent("paste")).toHaveLength(2);
  });

  it("oprimirlo otra vez lo suelta", async () => {
    await openBook();
    fireEvent.click(brush());
    fireEvent.click(brush());
    click(4, 3);
    await settle();
    expect(sent("paste")).toEqual([]);
  });

  it("va a todo lo que se arrastra", async () => {
    await openBook();
    fireEvent.click(brush());
    fireEvent.pointerDown(grid(), { button: 0, ...at(4, 3) });
    fireEvent.pointerMove(grid(), at(6, 4));
    fireEvent.pointerUp(grid());
    await settle();
    const area = { top: 4, left: 3, bottom: 6, right: 4 };
    expect(sent("paste")).toEqual([[0, area, copiedFrom(cell(1, 1)), "formats", false]]);
  });
});

describe("el controlador de relleno", () => {
  /** La esquina de B2. */
  const corner = { clientX: 48 + 2 * 64 - 1, clientY: 22 + 2 * 20 - 1 };
  const pull = async (row: number, column: number) => {
    fireEvent.pointerDown(grid(), { button: 0, ...corner });
    fireEvent.pointerMove(grid(), at(row, column));
    fireEvent.pointerUp(grid());
    await settle();
  };
  const options = () => screen.queryByRole("button", { name: "Opciones de autorrelleno" });

  it("rellena hasta donde se suelta, sin cambiar antes lo elegido", async () => {
    await openBook();
    click(2, 2);
    fireEvent.pointerMove(grid(), corner);
    expect(grid()).toHaveClass("over-handle");
    fireEvent.pointerDown(grid(), { button: 0, ...corner });
    fireEvent.pointerMove(grid(), at(5, 2));
    expect([cellName(), sent("fill")]).toEqual(["B2", []]);
    fireEvent.pointerUp(grid());
    await settle();
    expect(sent("fill")).toEqual([[0, cell(2, 2), { ...cell(2, 2), bottom: 5 }, "normal"]]);
  });

  it("soltarlo en su sitio no hace nada, ni abrir el editor con doble clic", async () => {
    await openBook();
    vi.mocked(workbookApi.entry).mockResolvedValue({ text: "abc", style: 0, note: null });
    click(2, 2);
    await pull(2, 2);
    fireEvent.doubleClick(grid(), corner);
    await settle();
    expect([sent("fill"), editor().value]).toEqual([[], ""]);
    fireEvent.doubleClick(grid(), at(2, 2));
    await settle();
    expect(editor().value).toBe("abc");
  });

  it("las opciones lo deshacen y lo hacen de otro modo", async () => {
    await openBook();
    click(2, 2);
    await pull(5, 2);
    fireEvent.click(options()!);
    fireEvent.click(button("Serie de relleno"));
    await settle();
    expect(workbookApi.undo).toHaveBeenCalledTimes(1);
    const area = { ...cell(2, 2), bottom: 5 };
    expect(sent("fill")[1]).toEqual([0, cell(2, 2), area, "series"]);
    fireEvent.click(options()!);
    expect(button("Serie de relleno")).toHaveAttribute("aria-pressed", "true");
  });

  it("las opciones se van con el siguiente cambio", async () => {
    await openBook();
    click(2, 2);
    await pull(5, 2);
    expect(options()).not.toBeNull();
    await press("d");
    expect(options()).toBeNull();
  });
});

describe("rellenar", () => {
  it.each([
    ["d", true],
    ["j", false],
  ])("Ctrl+%s", async (key, isDown) => {
    await openBook();
    click(2, 2);
    await press(key);
    expect(sent("repeat")).toEqual([[0, cell(2, 2), isDown]]);
  });
});
