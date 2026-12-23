import { describe, expect, it, vi } from "vitest";
import type { Area, CellView } from "../../api/types";
import { CellStore } from "./cellStore";

const cell: CellView = {
  row: 65,
  column: 2,
  text: "uno",
  kind: "text",
  style: 0,
  color: null,
  fill: null,
  runs: [],
  look: null,
  bar: null,
};

describe("CellStore", () => {
  it("pide por bloques y no repite los que ya pidió", async () => {
    const load = vi.fn((area: Area) => Promise.resolve(area.top === 65 ? [cell] : []));
    const store = new CellStore(load);
    const painted = vi.fn();
    store.subscribe(painted);
    store.request({ top: 60, left: 1, bottom: 70, right: 5 });
    store.request({ top: 61, left: 1, bottom: 71, right: 5 });
    await vi.waitFor(() => expect(painted).toHaveBeenCalled());
    expect(load.mock.calls.map(([area]) => area)).toEqual([
      { top: 1, left: 1, bottom: 64, right: 16 },
      { top: 65, left: 1, bottom: 128, right: 16 },
    ]);
    expect(store.get(65, 2)).toEqual(cell);
    expect(store.get(1, 1)).toBeUndefined();
    expect([store.isEmpty(65, 2), store.isEmpty(65, 3)]).toEqual([false, true]);
  });

  it("tras un cambio deja ver lo viejo hasta que llega lo nuevo, y descarta lo pedido antes", async () => {
    const answers: ((cells: CellView[]) => void)[] = [];
    const store = new CellStore(() => new Promise((resolve) => answers.push(resolve)));
    const heard = vi.fn();
    store.subscribe(heard);
    const area = { top: 65, left: 1, bottom: 66, right: 2 };
    store.request(area);
    answers[0]([cell]);
    await vi.waitFor(() => expect(store.get(65, 2)).toEqual(cell));

    store.refresh();
    expect(heard).toHaveBeenLastCalledWith(null);
    store.request(area);
    store.refresh();
    store.request(area);
    expect(store.get(65, 2)).toEqual(cell);
    answers[2]([]);
    await vi.waitFor(() => expect(store.get(65, 2)).toBeUndefined());
    answers[1]([cell]);
    await Promise.resolve();
    expect(store.get(65, 2)).toBeUndefined();
  });

  it("avisa si un bloque trae algo o quita lo que había, pero no si llega vacío a lo vacío", async () => {
    let cells: CellView[] = [];
    const store = new CellStore(() => Promise.resolve(cells));
    const heard = vi.fn();
    store.subscribe(heard);
    const area = { top: 65, left: 1, bottom: 66, right: 2 };
    const ask = async () => {
      store.refresh();
      heard.mockClear();
      store.request(area);
      await new Promise((resolve) => setTimeout(resolve));
      return heard.mock.calls.length;
    };
    expect(await ask()).toBe(0);
    cells = [cell];
    expect(await ask()).toBe(1);
    cells = [];
    expect(await ask()).toBe(1);
    expect(await ask()).toBe(0);
  });

  it("avisa el error y vuelve a pedir el bloque que falló", async () => {
    const load = vi.fn(() => Promise.reject(new Error("sin API")));
    const failed = vi.fn();
    const store = new CellStore(load, failed);
    const area = { top: 1, left: 1, bottom: 2, right: 2 };
    store.request(area);
    await vi.waitFor(() => expect(failed).toHaveBeenCalledTimes(1));
    store.request(area);
    expect(load).toHaveBeenCalledTimes(2);
  });
});
