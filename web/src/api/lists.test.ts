import { afterEach, describe, expect, it, vi } from "vitest";
import { findingApi } from "./finding";
import { listsApi, type FilterRule } from "./lists";

const SESSION = { port: 4321, token: "abc", error: null };
const LIST = { top: 1, left: 2, bottom: 9, right: 4 };
const ASKED = { what: "obra", whole: false, match_case: true };

/** Lo que salió hacia la API: la ruta y el cuerpo; sin cuerpo es una pregunta. */
async function sent(order: () => Promise<unknown>): Promise<[string, unknown]> {
  const fetched = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}"));
  await order();
  const [url, init] = fetched.mock.calls[0];
  const body = init?.body;
  return [String(url).split("/workbook")[1], body ? JSON.parse(String(body)) : null];
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("ordenar", () => {
  it("el cuadro manda la lista, sus columnas y si lleva encabezado", async () => {
    const keys = [
      { column: 3, descends: true },
      { column: 2, descends: false },
    ];
    const list = { area: LIST, has_heading: true };
    expect(await sent(() => listsApi.sort(SESSION, 2, list, keys, false))).toEqual([
      "/sheets/2/sort",
      { area: "B1:D9", keys, has_heading: true, exact: false },
    ]);
  });

  it.each([null, true, false])(
    "el botón manda la celda activa y la respuesta %s",
    async (widens) => {
      const active = { row: 4, column: 3 };
      expect(await sent(() => listsApi.sortByCell(SESSION, 0, LIST, active, true, widens))).toEqual(
        ["/sheets/0/sort/cell", { area: "B1:D9", row: 4, column: 3, descends: true, widens }],
      );
    },
  );
});

describe("filtrar", () => {
  it("lo que muestra una flecha se pregunta por su columna", async () => {
    expect(await sent(() => listsApi.column(SESSION, 1, LIST, 3))).toEqual([
      "/sheets/1/filter?area=B1:D9&column=3",
      null,
    ]);
  });

  it.each<FilterRule>([
    { above_average: true },
    { conditions: [{ comparison: "equal", text: "a*" }], needs_all: false },
    { top: { count: 10, is_top: true, is_percent: false } },
    { values: { texts: ["a"], has_blanks: true, dates: [[2026]] } },
    {},
  ])("%o va tal cual con su columna", async (rule) => {
    expect(await sent(() => listsApi.filter(SESSION, 1, LIST, 3, rule))).toEqual([
      "/sheets/1/filter",
      { area: "B1:D9", column: 3, ...rule },
    ]);
  });
});

describe("buscar y reemplazar", () => {
  it.each([
    [null, null],
    [LIST, "B1:D9"],
  ])("busca desde una celda dentro de %o", async (area, name) => {
    const [from, way] = [
      { row: 5, column: 2 },
      { backwards: true, in_values: false },
    ];
    expect(await sent(() => findingApi.find(SESSION, 0, ASKED, from, way, area))).toEqual([
      "/sheets/0/find",
      { ...ASKED, ...from, ...way, area: name },
    ]);
  });

  it("reemplaza por un texto, que puede ser vacío", async () => {
    expect(await sent(() => findingApi.replace(SESSION, 0, ASKED, "", null))).toEqual([
      "/sheets/0/replace",
      { ...ASKED, new: "", area: null },
    ]);
  });
});
