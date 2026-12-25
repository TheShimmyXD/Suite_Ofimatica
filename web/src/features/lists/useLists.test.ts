import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { listsApi, type ColumnView } from "../../api/lists";
import type { ApiSession } from "../../api/types";
import { edited, LAYOUT } from "../../test/sampleBook";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";
import { useLists } from "./useLists";

const API: ApiSession = { port: 1, token: "t", error: null };
const LIST = { top: 1, left: 1, bottom: 9, right: 3 };
const PART = { top: 2, left: 2, bottom: 5, right: 2 };
const VIEW: ColumnView = {
  values: { dates: [], texts: [], blanks: null, is_cut: false, kind: "text" },
  is_filtering: false,
  rule: null,
};
const filters = [{ area: LIST, filtering: [2], in_table: false }];

/** El hook sobre un libro de mentira. finish cambia el libro, como al terminar de escribir. */
function open({ finish = () => true as boolean } = {}) {
  let revision = 1;
  const kept: unknown[] = [];
  const editing = {
    range: PART,
    active: { row: 2, column: 2 },
    finish: () => Promise.resolve(finish()),
  } as unknown as CellEditing;
  const workbook = () =>
    ({
      sheet: { index: 4, key: "sheet1", layout: { ...LAYOUT, filters } },
      revision,
      command: (order: (api: ApiSession) => Promise<unknown>) => order(API),
    }) as unknown as Workbook;
  const keep = async (order: (api: ApiSession) => Promise<unknown>) => {
    kept.push(await order(API));
    return true;
  };
  const hook = renderHook(() => useLists(workbook(), editing, keep));
  const edit = () => {
    revision += 1;
    hook.rerender();
  };
  return { lists: () => hook.result.current, kept, edit };
}

beforeEach(() => {
  vi.spyOn(listsApi, "column").mockResolvedValue(VIEW);
  vi.spyOn(listsApi, "filter").mockResolvedValue(edited(LIST));
  vi.spyOn(listsApi, "sort").mockResolvedValue(edited(LIST));
  vi.spyOn(listsApi, "sortByCell").mockResolvedValue({ edited: edited(PART), wider: null });
  vi.spyOn(listsApi, "list").mockResolvedValue({
    area: LIST,
    has_heading: true,
    headings: [],
    kinds: [],
  });
});
afterEach(() => {
  vi.restoreAllMocks();
});

describe("la flecha de un filtro", () => {
  it("se despliega con lo de su columna y otro clic la cierra", async () => {
    const { lists } = open();
    await act(() => lists().toggleArrow(LIST, 2));
    expect(listsApi.column).toHaveBeenCalledWith(API, 4, LIST, 2);
    expect(lists().arrow).toEqual({ area: LIST, column: 2, view: VIEW });
    await act(() => lists().toggleArrow(LIST, 2));
    expect(lists().arrow).toBeNull();
    await act(() => lists().toggleArrow(LIST, 3));
    expect(lists().arrow?.column).toBe(3);
  });

  it("se abre aunque terminar lo que se escribía cambie el libro", async () => {
    const book = open({
      finish: () => {
        book.edit();
        return true;
      },
    });
    // La respuesta llega después de que la pantalla muestre el cambio.
    let answer: (view: ColumnView) => void = () => {};
    vi.mocked(listsApi.column).mockReturnValue(new Promise((resolve) => (answer = resolve)));
    await act(async () => void book.lists().toggleArrow(LIST, 2));
    await act(async () => answer(VIEW));
    expect(book.lists().arrow).not.toBeNull();
    act(book.edit);
    expect(book.lists().arrow).toBeNull();
  });

  it("no se abre si lo que se escribía no se admite", async () => {
    const { lists } = open({ finish: () => false });
    await act(() => lists().toggleArrow(LIST, 2));
    expect(listsApi.column).not.toHaveBeenCalled();
  });

  it("filtra y ordena su lista, y se cierra", async () => {
    const { lists } = open();
    for (const pick of [
      () => lists().filterBy(lists().arrow!, { above_average: true }),
      () => lists().sortArrow(lists().arrow!, true),
    ]) {
      await act(() => lists().toggleArrow(LIST, 2));
      await act(async () => pick());
      expect(lists().arrow).toBeNull();
    }
    expect(listsApi.filter).toHaveBeenCalledWith(API, 4, LIST, 2, { above_average: true });
    const list = { area: LIST, has_heading: true };
    const keys = [{ column: 2, descends: true }];
    expect(listsApi.sort).toHaveBeenCalledWith(API, 4, list, keys, false);
  });
});

describe("los botones de ordenar", () => {
  it("con una columna de una lista más ancha se pregunta y se repite con la respuesta", async () => {
    vi.mocked(listsApi.sortByCell).mockResolvedValueOnce({ edited: null, wider: LIST });
    const { lists, kept } = open();
    await act(async () => lists().sortCell(true));
    expect(lists().doubt?.wider).toEqual(LIST);
    expect(kept).toEqual([null]);
    await act(async () => lists().answer(lists().doubt!, false));
    expect(lists().doubt).toBeNull();
    const active = { row: 2, column: 2 };
    expect(vi.mocked(listsApi.sortByCell).mock.calls).toEqual([
      [API, 4, PART, active, true, null],
      [API, 4, PART, active, true, false],
    ]);
  });

  it("el cuadro se llena con la lista de lo elegido", async () => {
    const { lists } = open();
    await act(() => lists().askSort());
    expect(listsApi.list).toHaveBeenCalledWith(API, 4, PART);
    expect(lists().sorting?.area).toEqual(LIST);
  });
});
