import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { workbookApi } from "./api/client";
import { listsApi, type ColumnView, type FilterValues } from "./api/lists";
import type { CellView } from "./api/types";
import { bookOf, edited, LAYOUT } from "./test/sampleBook";
import { sendKeys } from "./test/sendKeys";

vi.mock("@tauri-apps/plugin-dialog", () => ({ open: vi.fn(), message: vi.fn() }));
vi.mock("@tauri-apps/api/window", () => ({
  getCurrentWindow: () => ({ onCloseRequested: () => Promise.resolve(() => {}) }),
}));
vi.mock("./api/session", () => ({
  waitForSession: () => Promise.resolve({ port: 1, token: "t", error: null }),
  runsInDesktop: () => true,
}));

const LIST = { top: 1, left: 1, bottom: 9, right: 2 };
const textsOf = (...texts: string[]) => texts.map((text) => ({ text, is_marked: true }));
const VALUES: FilterValues = {
  dates: [],
  texts: textsOf("pera", "piña", "uva"),
  blanks: true,
  is_cut: false,
  kind: "text",
};
const DAYS = [
  [2026, 1, 30],
  [2026, 1, 31],
  [2026, 2, 1],
  [2025, 5, 4],
];
const DATES: FilterValues = {
  ...{ dates: DAYS.map((parts) => ({ parts, is_marked: true })), texts: [], blanks: null },
  ...{ is_cut: false, kind: "date" },
};

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 0)));
const editor = () => screen.getByRole("textbox", { name: "Celda" });
const arrow = (name = "Fruta") => screen.getByRole("button", { name: `Filtro de ${name}` });
const menu = () => screen.queryByRole("dialog", { name: /^Filtro de/ });
const tree = () => screen.getByRole("tree");
const rows = () =>
  within(tree())
    .getAllByRole("treeitem")
    .map((row) => [row.textContent, row.getAttribute("aria-checked")]);
const row = (name: string) => within(tree()).getByText(name, { exact: true }).parentElement!;
const press = async (keys: string) => {
  sendKeys(keys);
  await settle();
};
const click = async (one: Element) => {
  fireEvent.click(one);
  await settle();
};
const pick = (name: string) => click(screen.getByRole("button", { name }));
const seek = (text: string) =>
  fireEvent.change(screen.getByRole("textbox", { name: "Buscar" }), { target: { value: text } });
/** Lo que se mandó filtrar, y en qué columna. */
const sent = () => vi.mocked(listsApi.filter).mock.calls.map((call) => call.slice(3));

async function openArrow(view: Partial<ColumnView> = {}, name = "Fruta") {
  const whole = { values: VALUES, is_filtering: false, rule: null, ...view };
  vi.spyOn(listsApi, "column").mockResolvedValue(whole);
  render(<App />);
  await screen.findByRole("tab", { name: "Hoja 1" });
  await click(await screen.findByRole("button", { name: `Filtro de ${name}` }));
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(782);
  vi.spyOn(workbookApi, "current").mockResolvedValue({ book: bookOf("Hoja 1"), requested: null });
  vi.spyOn(workbookApi, "styles").mockResolvedValue([]);
  vi.spyOn(workbookApi, "formatChoices").mockResolvedValue({ numbers: [], colors: [] });
  const filters = [{ area: LIST, filtering: [2], in_table: false }];
  vi.spyOn(workbookApi, "layout").mockResolvedValue({ ...LAYOUT, rows: 40, filters });
  const heading = { row: 1, column: 1, text: "Fruta", kind: "text", style: 0, runs: [] };
  vi.spyOn(workbookApi, "cells").mockResolvedValue([heading as unknown as CellView]);
  vi.spyOn(workbookApi, "recalculate").mockResolvedValue([]);
  vi.spyOn(workbookApi, "summary").mockResolvedValue({ count: null, average: null, total: null });
  vi.spyOn(workbookApi, "entry").mockResolvedValue({ text: "", style: 0, note: null, rule: null });
  vi.spyOn(listsApi, "filter").mockResolvedValue(edited(LIST));
  vi.spyOn(listsApi, "sort").mockResolvedValue(edited(LIST));
});

describe("la flecha de un filtro", () => {
  it("despliega los valores de su columna, y otro clic la cierra", async () => {
    await openArrow();
    expect(vi.mocked(listsApi.column).mock.calls[0].slice(1)).toEqual([0, LIST, 1]);
    expect(rows()).toEqual([
      ["(Seleccionar todo)", "true"],
      ["pera", "true"],
      ["piña", "true"],
      ["uva", "true"],
      ["(Vacías)", "true"],
    ]);
    fireEvent.pointerDown(arrow());
    await click(arrow());
    expect(menu()).toBeNull();
    expect(editor()).toHaveFocus();
  });

  it("desplegada no lleva letrero, que taparía el menú", async () => {
    await openArrow();
    expect(arrow()).not.toHaveAttribute("title");
    await click(arrow());
    expect(arrow()).toHaveAttribute("title", "Fruta: (Mostrar todo)");
  });

  it("al ofrecer 'Agregar', la lista le cede un renglón y el menú mide lo mismo", async () => {
    await openArrow();
    expect(tree()).toHaveStyle({ height: "180px" });
    seek("pi");
    expect(tree()).toHaveStyle({ height: "160px" });
    seek("nada");
    expect(screen.getByText("Sin coincidencias")).toHaveStyle({ height: "180px" });
  });

  it("sin encabezado dice su columna, y se nota la que filtra", async () => {
    await openArrow({}, "(Columna B)");
    expect(arrow("(Columna B)")).toHaveClass("filtering");
    expect(arrow()).not.toHaveClass("filtering");
  });

  it("un clic afuera la cierra; adentro, no", async () => {
    await openArrow();
    fireEvent.pointerDown(tree());
    expect(menu()).not.toBeNull();
    fireEvent.pointerDown(document.body);
    expect(menu()).toBeNull();
  });

  it("la rueda en la hoja o cambiar el tamaño de la ventana la cierran", async () => {
    await openArrow();
    fireEvent.wheel(tree());
    expect(menu()).not.toBeNull();
    fireEvent.wheel(screen.getByTestId("grid"));
    expect(menu()).toBeNull();
    await click(arrow());
    fireEvent(window, new Event("resize"));
    expect(menu()).toBeNull();
  });

  it("Alt+Abajo en el encabezado la despliega; en otra celda, no", async () => {
    await openArrow();
    await press("{ESC}");
    expect(menu()).toBeNull();
    await press("%{DOWN}");
    expect(menu()).not.toBeNull();
    await press("{ESC}{DOWN}%{DOWN}");
    expect(menu()).toBeNull();
  });

  it("ordena la lista por su columna, con los textos de su clase", async () => {
    await openArrow({ values: { ...VALUES, kind: "number" } });
    await pick("Ordenar de mayor a menor");
    expect(vi.mocked(listsApi.sort).mock.calls[0].slice(1)).toEqual([
      0,
      { area: LIST, has_heading: true },
      [{ column: 1, descends: true }],
      false,
    ]);
    expect(menu()).toBeNull();
  });
});

describe("elegir valores", () => {
  it("se mandan los que quedan marcados", async () => {
    await openArrow();
    await click(row("piña"));
    expect(rows()[0][1]).toBe("mixed");
    await click(row("(Vacías)"));
    await pick("Aceptar");
    expect(sent()).toEqual([
      [1, { values: { texts: ["pera", "uva"], has_blanks: false, dates: [] } }],
    ]);
    expect(menu()).toBeNull();
  });

  it("sin nada marcado no se puede aceptar", async () => {
    await openArrow();
    await click(row("(Seleccionar todo)"));
    expect(screen.getByRole("button", { name: "Aceptar" })).toBeDisabled();
    await press("{ENTER}");
    expect(menu()).not.toBeNull();
    expect(sent()).toEqual([]);
  });

  it("todo marcado quita el filtro, y si no había ninguno no cambia nada", async () => {
    await openArrow();
    await pick("Aceptar");
    expect([menu(), sent()]).toEqual([null, []]);
    const texts = [{ text: "pera", is_marked: false }, ...textsOf("uva")];
    vi.mocked(listsApi.column).mockResolvedValue({
      ...{ values: { ...VALUES, texts }, is_filtering: true, rule: null },
    });
    await click(arrow());
    await click(row("pera"));
    await pick("Aceptar");
    expect(sent()).toEqual([[1, {}]]);
  });

  it("se borra el filtro solo si lo hay", async () => {
    await openArrow();
    expect(screen.getByRole("button", { name: 'Borrar filtro de "Fruta"' })).toBeDisabled();
    vi.mocked(listsApi.column).mockResolvedValue({
      values: VALUES,
      is_filtering: true,
      rule: null,
    });
    await press("{ESC}");
    await click(arrow());
    await pick('Borrar filtro de "Fruta"');
    expect(sent()).toEqual([[1, {}]]);
  });

  it("al buscar queda solo lo encontrado, o se agrega a lo que ya se veía", async () => {
    const texts = [
      ...textsOf("pera"),
      ...["piña", "uva"].map((text) => ({ text, is_marked: false })),
    ];
    await openArrow({ values: { ...VALUES, texts, blanks: false }, is_filtering: true });
    seek("pi");
    expect(rows()).toEqual([
      ["(Seleccionar todos los resultados de búsqueda)", "true"],
      ["piña", "true"],
    ]);
    await press("{ENTER}");
    await click(arrow());
    seek("pi");
    await click(screen.getByRole("checkbox", { name: "Agregar la selección actual al filtro" }));
    await pick("Aceptar");
    expect(sent().map(([, rule]) => rule)).toEqual([
      { values: { texts: ["piña"], has_blanks: false, dates: [] } },
      { values: { texts: ["pera", "piña"], has_blanks: false, dates: [] } },
    ]);
  });

  it("sin coincidencias no hay qué aceptar, y al borrar lo buscado vuelve lo marcado", async () => {
    await openArrow();
    await click(row("uva"));
    seek("zz");
    expect(screen.getByText("Sin coincidencias")).toBeVisible();
    expect(screen.getByRole("button", { name: "Aceptar" })).toBeDisabled();
    seek("");
    expect(rows()[3]).toEqual(["uva", "false"]);
  });

  it("de 10 000 valores pinta los que se ven", async () => {
    const texts = textsOf(...Array.from({ length: 10_000 }, (_, i) => `v${i}`));
    await openArrow({ values: { ...VALUES, texts, blanks: null, is_cut: true } });
    expect(rows()).toHaveLength(10);
    expect(screen.getByText("No se muestran todos los valores.")).toBeVisible();
    fireEvent.scroll(tree(), { target: { scrollTop: 20_000 } });
    expect(rows()[0][0]).toBe("v999");
    fireEvent.scroll(tree(), { target: { scrollTop: 10_001 * 20 } });
    expect(rows().at(-1)?.[0]).toBe("v9999");
  });
});

describe("las fechas", () => {
  it("se abren por año y por mes, y un mes marca sus días", async () => {
    await openArrow({ values: DATES });
    expect(rows().map(([text]) => text)).toEqual(["(Seleccionar todo)", "2026", "2025"]);
    await click(row("2026").querySelector(".value-fold")!);
    expect(rows().map(([text]) => text)).toEqual([
      ...["(Seleccionar todo)", "2026", "enero", "febrero", "2025"],
    ]);
    await click(row("enero"));
    expect(rows().map(([, mark]) => mark)).toEqual(["mixed", "mixed", "false", "true", "true"]);
    await pick("Aceptar");
    const dates = [[2026, 2], [2025]];
    expect(sent()).toEqual([[1, { values: { texts: [], has_blanks: false, dates } }]]);
  });

  it("con el teclado: abrir, entrar, marcar y volver al año", async () => {
    await openArrow({ values: DATES });
    const aimed = () =>
      document.getElementById(tree().getAttribute("aria-activedescendant")!)?.textContent;
    await press("{DOWN}");
    expect(tree()).toHaveFocus();
    await press("{DOWN}{RIGHT}{RIGHT}");
    expect(aimed()).toBe("enero");
    await press("{RIGHT}{RIGHT}{DOWN} ");
    expect([aimed(), row("31").getAttribute("aria-checked")]).toEqual(["31", "false"]);
    await press("{LEFT}");
    expect(aimed()).toBe("enero");
    await press("{LEFT}{LEFT}");
    expect(aimed()).toBe("2026");
    await press("{LEFT}{END}");
    expect(aimed()).toBe("2025");
    await press("{HOME}{UP}");
    expect(screen.getByRole("textbox", { name: "Buscar" })).toHaveFocus();
  });

  it("al buscar se ve abierto lo que contiene lo encontrado", async () => {
    await openArrow({ values: DATES });
    seek("feb");
    expect(
      rows()
        .map(([text]) => text)
        .slice(1),
    ).toEqual(["2026", "febrero", "01"]);
  });
});

describe("las condiciones", () => {
  const ask = async (filters: string, option: string) => {
    await pick(filters);
    await click(screen.getByRole("menuitem", { name: option }));
  };
  const write = (name: string, value: string) =>
    fireEvent.change(screen.getByRole("textbox", { name }), { target: { value } });

  it("'Contiene' abre el cuadro con esa condición y filtra lo escrito", async () => {
    await openArrow();
    await ask("Filtros de texto", "Contiene...");
    expect(menu()).toBeNull();
    const box = screen.getByRole("dialog", { name: "Autofiltro personalizado" });
    expect(within(box).getByRole("combobox", { name: "Condición 1" })).toHaveValue("contains");
    expect(within(box).getByRole("textbox", { name: "Valor 1" })).toHaveFocus();
    expect(within(box).getByRole("button", { name: "Aceptar" })).toBeDisabled();
    write("Valor 1", "er");
    await press("{ENTER}");
    const conditions = [{ comparison: "equal", text: "*er*" }];
    expect(sent()).toEqual([[1, { conditions, needs_all: false }]]);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(editor()).toHaveFocus();
  });

  it("'Entre' pide las dos, y se pueden unir por O", async () => {
    await openArrow({ values: { ...VALUES, kind: "number" } });
    await ask("Filtros de número", "Entre...");
    write("Valor 1", "2");
    write("Valor 2", "7");
    fireEvent.click(screen.getByRole("radio", { name: "O" }));
    await pick("Aceptar");
    const conditions = [
      { comparison: "greaterThanOrEqual", text: "2" },
      { comparison: "lessThanOrEqual", text: "7" },
    ];
    expect(sent()).toEqual([[1, { conditions, needs_all: false }]]);
  });

  it("los diez mejores se cambian de cuántos, de lado y a por ciento", async () => {
    await openArrow({ values: { ...VALUES, kind: "number" } });
    await ask("Filtros de número", "Diez mejores...");
    const count = screen.getByRole("spinbutton", { name: "Cuántos" });
    expect(count).toHaveValue(10);
    fireEvent.change(count, { target: { value: "501" } });
    expect(screen.getByRole("button", { name: "Aceptar" })).toBeDisabled();
    fireEvent.change(count, { target: { value: "20" } });
    fireEvent.change(screen.getByRole("combobox", { name: "Cuáles" }), {
      target: { value: "bottom" },
    });
    fireEvent.change(screen.getByRole("combobox", { name: "De qué" }), {
      target: { value: "percent" },
    });
    await pick("Aceptar");
    expect(sent()).toEqual([[1, { top: { count: 20, is_top: false, is_percent: true } }]]);
  });

  it("el promedio filtra sin preguntar", async () => {
    await openArrow({ values: { ...VALUES, kind: "number" } });
    await ask("Filtros de número", "Inferior al promedio");
    expect(sent()).toEqual([[1, { above_average: false }]]);
  });

  it("con el teclado: se despliegan a la derecha, y Escape cierra primero eso", async () => {
    await openArrow();
    await press("{UP}{RIGHT}");
    expect(screen.getByRole("menuitem", { name: "Es igual a..." })).toHaveFocus();
    await press("{UP}");
    expect(screen.getByRole("menuitem", { name: "Filtro personalizado..." })).toHaveFocus();
    await press("{ESC}");
    expect(screen.queryByRole("menuitem")).toBeNull();
    expect(screen.getByRole("button", { name: "Filtros de texto" })).toHaveFocus();
    await press("{ESC}");
    expect(menu()).toBeNull();
    expect(editor()).toHaveFocus();
  });

  it("Escape deja el cuadro sin filtrar", async () => {
    await openArrow();
    await ask("Filtros de texto", "Filtro personalizado...");
    await press("{ESC}");
    expect([screen.queryByRole("dialog"), sent()]).toEqual([null, []]);
  });
});
