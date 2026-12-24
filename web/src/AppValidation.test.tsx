import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { RefusedEntry, workbookApi } from "./api/client";
import { validationApi, type CellRule } from "./api/validation";
import { columnLetters, columnNumber } from "./shared/references";
import { alertOf, buttonsOf, LISTED, TYPED } from "./test/excelValidation";
import { bookOf, cell, edited, LAYOUT } from "./test/sampleBook";
import { sendKeys } from "./test/sendKeys";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const LIST: CellRule = { has_list: true, title: "", text: "" };
const RULE = { severity: "stop", title: "Ojo", text: "Va de 1 a 7." } as const;

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const editor = () => screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Celda" });
const dialog = () => screen.queryByRole("alertdialog");
const items = () => screen.queryAllByRole("option");
const nameBox = () => screen.getByRole<HTMLInputElement>("textbox", { name: "Cuadro de nombres" });
const written = () => vi.mocked(workbookApi.edit).mock.calls.map((call) => call.slice(1));
/** Lo elegido de una lista: va por su cuenta, porque queda el valor de la celda de donde sale. */
const chosen = () => vi.mocked(validationApi.pick).mock.calls.map((call) => call.slice(1));
const spotOf = (spot: string) => {
  const [, letters, row] = /^([A-Z]+)(\d+)/.exec(spot)!;
  return { row: Number(row), column: columnNumber(letters) };
};
const click = (spot: string) => {
  const { row, column } = spotOf(spot);
  fireEvent.pointerDown(screen.getByTestId("grid"), {
    clientX: 48 + (column - 0.5) * 64,
    clientY: 22 + (row - 0.5) * 20,
  });
  fireEvent.pointerUp(screen.getByTestId("grid"));
};
const press = async (keys: string) => {
  sendKeys(keys);
  await settle();
};

/** Lo que hay en las celdas de la hoja, y qué lista y qué mensaje tiene cada una. */
let texts: Record<string, string>;
let lists: Record<string, string[]>;
let rules: Record<string, CellRule>;

async function openAt(spot: string) {
  render(<App />);
  await screen.findByRole("tab", { name: "Hoja 1" });
  await settle();
  click(spot);
  await settle();
}

beforeEach(() => {
  vi.restoreAllMocks();
  [texts, lists, rules] = [{}, {}, {}];
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(782);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Hoja 1"), requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  vi.spyOn(workbookApi, "layout").mockResolvedValue({ ...LAYOUT, rows: 40 });
  vi.spyOn(workbookApi, "cells").mockResolvedValue([]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "entry").mockImplementation((_session, _sheet, row, column) => {
    const spot = `${columnLetters(column)}${row}`;
    const rule = rules[spot] ?? (lists[spot] ? LIST : null);
    return Promise.resolve({ text: texts[spot] ?? "", style: 0, note: null, rule });
  });
  vi.spyOn(workbookApi, "edit").mockImplementation((_session, _sheet, row, column, text) => {
    texts[`${columnLetters(column)}${row}`] = text;
    return Promise.resolve(edited(cell(row, column)));
  });
  vi.spyOn(workbookApi, "clear").mockResolvedValue(edited(cell(1, 1)));
  vi.spyOn(validationApi, "pick").mockImplementation((_session, _sheet, row, column) =>
    Promise.resolve(edited(cell(row, column))),
  );
  vi.spyOn(validationApi, "choices").mockImplementation((_session, _sheet, row, column) => {
    const spot = `${columnLetters(column)}${row}`;
    const found = lists[spot] ?? [];
    const picked = Math.max(found.indexOf(texts[spot] ?? ""), 0);
    return Promise.resolve({ items: found, picked, note: null });
  });
});
afterEach(cleanup);

const refuse = (alert = alertOf(TYPED[0][3][0]!)) =>
  vi.mocked(workbookApi.edit).mockRejectedValueOnce(new RefusedEntry(alert));

// Los pasos con más de una tecla tras el aviso, y los que empiezan escribiendo un número.
const ANSWERED = TYPED.filter(
  ([, spot, steps, seen]) => seen[0]?.focus && steps.length > 1 && /^B[245]$/.test(spot),
);

describe("el aviso de un valor que no cumple", () => {
  it.each(ANSWERED)("%s!%s %s queda como en Excel", async (_sheet, spot, steps, seen, left) => {
    texts[spot] = spot === "B2" ? "3" : "";
    await openAt(spot);
    refuse(alertOf(seen[0]!));
    await press(steps[0]);
    expect(
      within(dialog()!)
        .getAllByRole("button")
        .map((one) => one.textContent),
    ).toEqual(buttonsOf(seen[0]!));
    // Detrás del aviso sigue lo escrito, en su celda.
    expect(editor().value).toBe("9");
    expect(nameBox().value).toBe(spot);
    for (const keys of steps.slice(1)) {
      await press(keys);
    }
    expect(dialog()).toBeNull();
    if (left === "escribiendo") {
      expect(editor().value).toBe("9");
      expect([editor().selectionStart, editor().selectionEnd]).toEqual([0, 1]);
      expect(document.activeElement).toBe(editor());
    } else {
      expect(texts[spot]).toBe(left.text);
      expect(nameBox().value).toBe(left.selection);
      expect(document.activeElement).toBe(editor());
    }
  });

  it("al aceptarlo se manda otra vez, ya aceptado", async () => {
    await openAt("B4");
    refuse({ ...RULE, severity: "warning" });
    await press("9~");
    await press("s");
    expect(written()).toEqual([
      [0, 4, 2, "9", false],
      [0, 4, 2, "9", true],
    ]);
    expect(nameBox().value).toBe("B5");
  });

  it("desde la barra, Reintentar vuelve a la barra", async () => {
    await openAt("B2");
    const bar = screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Barra de fórmulas" });
    act(() => bar.focus());
    await settle();
    refuse(RULE);
    await press("9~");
    await press("r");
    expect(document.activeElement).toBe(bar);
    expect([bar.value, bar.selectionStart, bar.selectionEnd]).toEqual(["9", 0, 1]);
  });

  it("mientras se responde, los atajos no hacen nada", async () => {
    const save = vi.spyOn(workbookApi, "save");
    await openAt("B2");
    refuse(RULE);
    await press("9~");
    await press("^s");
    expect(save).not.toHaveBeenCalled();
    expect(dialog()).not.toBeNull();
  });

  it("si lo escrito no cumple, guardar espera y Cancelar lo deja sin guardar", async () => {
    const save = vi.spyOn(workbookApi, "save");
    await openAt("B2");
    refuse(RULE);
    await press("9");
    await press("^s");
    await press("{ESC}");
    expect(save).not.toHaveBeenCalled();
    expect(texts.B2).toBeUndefined();
  });
});

const LISTS = new Map(
  LISTED.filter(([, , steps, seen]) => steps[0] === "%{DOWN}" && seen[0]).map(
    ([, spot, , seen]) => [spot, seen[0]!.list],
  ),
);

describe("la lista de una celda", () => {
  it.each(LISTED.filter(([, spot]) => /^[AB]\d+$/.test(spot)))(
    "%s!%s %s se ve como en Excel",
    async (_sheet, spot, steps, seen, left) => {
      if (spot === "B2") {
        texts.B2 = "dos";
      } else if (spot === "B4") {
        // Excel marca el hueco de la lista, que es lo que tiene la celda.
        lists.B4 = LISTS.get(spot)!;
      }
      if (LISTS.has(spot)) {
        lists[spot] = LISTS.get(spot)!;
      }
      await openAt(spot);
      for (const [i, keys] of steps.entries()) {
        await press(keys);
        const expected = seen[i];
        const step = steps.slice(0, i + 1).join(" ");
        // Una letra con la lista abierta empieza a escribir, y se ofrece lo que empieza por ella.
        expect(
          items().map((item) => item.textContent),
          step,
        ).toEqual(expected?.list ?? []);
        const marked = items().findIndex((item) => item.ariaSelected === "true");
        expect(marked, step).toBe(expected && expected.list.length > 0 ? expected.chosen : -1);
      }
      const picked = seen.at(-1) === null && steps.length > 1 ? seen.at(-2) : null;
      if (picked && ["~", "{TAB}"].includes(steps.at(-1)!)) {
        expect(chosen()).toEqual([
          [0, spotOf(spot).row, spotOf(spot).column, picked.list[picked.chosen]],
        ]);
      } else {
        expect(chosen()).toEqual([]);
      }
      expect(written()).toEqual([]);
      if (left === "escribiendo") {
        expect(screen.getByRole("textbox", { name: "Celda" })).toBe(document.activeElement);
      } else {
        expect(nameBox().value).toBe(left.selection);
      }
    },
  );

  it("Enter escribe lo marcado aunque se tecleara con otras mayúsculas", async () => {
    lists.B11 = ["uno", "dos", "tres"];
    await openAt("B11");
    await press("UNO~");
    expect(chosen()).toEqual([[0, 11, 2, "uno"]]);
    expect(nameBox().value).toBe("B12");
  });

  it("al escribir en la barra no se ofrece: Enter deja lo escrito", async () => {
    lists.B2 = ["uno", "dos"];
    await openAt("B2");
    act(() => screen.getByRole("textbox", { name: "Barra de fórmulas" }).focus());
    await settle();
    await press("u");
    expect(items()).toHaveLength(0);
    await press("~");
    expect([chosen(), written()]).toEqual([[], [[0, 2, 2, "u", false]]]);
  });

  it("la flecha la abre y la cierra, y un clic escribe sin moverse", async () => {
    lists.B2 = ["uno", "dos"];
    await openAt("B2");
    const arrow = () => screen.getByRole("button", { name: "Elegir de la lista" });
    fireEvent.click(arrow());
    await settle();
    expect(items()).toHaveLength(2);
    fireEvent.click(arrow());
    await settle();
    expect(items()).toHaveLength(0);
    fireEvent.click(arrow());
    await settle();
    fireEvent.click(items()[1]);
    await settle();
    expect(chosen()).toEqual([[0, 2, 2, "dos"]]);
    expect([nameBox().value, items().length]).toEqual(["B2", 0]);
  });

  it("se despliega aunque se pida antes de saber si la celda tiene", async () => {
    lists.B3 = ["uno", "dos"];
    await openAt("B2");
    await press("{DOWN}%{DOWN}");
    expect(items()).toHaveLength(2);
    await press("{DOWN}~");
    expect(chosen()).toEqual([[0, 3, 2, "dos"]]);
  });

  it("se cierra al ir a otra celda, y la que no tiene lista no lleva flecha", async () => {
    lists.B2 = ["uno", "dos"];
    await openAt("B2");
    await press("%{DOWN}");
    click("C2");
    await settle();
    expect(items()).toHaveLength(0);
    expect(screen.queryByRole("button", { name: "Elegir de la lista" })).toBeNull();
    click("B2");
    await settle();
    expect(items()).toHaveLength(0);
  });

  it("dice por qué no se puede mostrar", async () => {
    lists.B2 = [];
    vi.mocked(validationApi.choices).mockResolvedValue({ items: [], picked: 0, note: "No sé." });
    await openAt("B2");
    expect(screen.queryByText("No sé.")).toBeNull();
    await press("%{DOWN}");
    expect(screen.getByText("No sé.")).toBeTruthy();
  });
});

describe("el mensaje de una celda", () => {
  it("se ve al elegirla, también mientras se escribe, y se va con ella", async () => {
    rules.B2 = { has_list: false, title: "Cantidad", text: "Un entero\nde 1 a 7." };
    await openAt("B2");
    expect(screen.getByText("Cantidad")).toBeTruthy();
    await press("4");
    expect(screen.getByText(/Un entero/)).toBeTruthy();
    await press("~");
    expect(screen.queryByText("Cantidad")).toBeNull();
  });
});
