import { describe, expect, it } from "vitest";
import type { SheetLayout } from "../../api/types";
import { Axis } from "../workbook/axis";
import type { View } from "../workbook/panes";
import { handleAt, isOver, stretchedTo } from "./filling";

const SOURCE = { top: 5, left: 3, bottom: 6, right: 4 };

describe("hasta dónde se rellena", () => {
  it.each([
    ["adentro", 5, 4, null],
    ["abajo", 9, 3, { ...SOURCE, bottom: 9 }],
    ["arriba", 2, 4, { ...SOURCE, top: 2 }],
    ["a la derecha", 6, 8, { ...SOURCE, right: 8 }],
    ["a la izquierda", 5, 1, { ...SOURCE, left: 1 }],
    ["en diagonal, más abajo", 10, 6, { ...SOURCE, bottom: 10 }],
    ["en diagonal, más a la derecha", 7, 9, { ...SOURCE, right: 9 }],
  ])("%s", (_name, row, column, area) => {
    expect(stretchedTo(SOURCE, { row, column })).toEqual(area);
  });
});

describe("dónde está el controlador", () => {
  const view: View = {
    rows: new Axis(100, 20, []),
    columns: new Axis(50, 64, []),
    layout: { frozen_rows: 0, frozen_columns: 0 } as SheetLayout,
    scrollTop: 0,
    scrollLeft: 0,
    width: 600,
    height: 400,
  };

  it("en la esquina de abajo a la derecha, también al desplazar", () => {
    expect(handleAt(view, SOURCE)).toEqual({ x: 48 + 4 * 64 - 1, y: 22 + 6 * 20 - 1 });
    expect(handleAt({ ...view, scrollTop: 40 }, SOURCE)?.y).toBe(22 + 4 * 20 - 1);
  });

  it("no está si su celda no se ve o queda bajo los encabezados", () => {
    expect(handleAt({ ...view, scrollTop: 400 }, SOURCE)).toBeNull();
    expect(handleAt(view, { ...SOURCE, bottom: 90 })).toBeNull();
    // La fila 19 se ve a medias.
    expect(handleAt(view, { ...SOURCE, bottom: 19 })).toBeNull();
    expect(handleAt(view, { ...SOURCE, right: 9 })).toBeNull();
  });

  it("con filas fijas, cada parte con su desplazamiento", () => {
    const layout = { frozen_rows: 6, frozen_columns: 0 } as SheetLayout;
    expect(handleAt({ ...view, layout, scrollTop: 400 }, SOURCE)?.y).toBe(22 + 6 * 20 - 1);
  });

  it("se agarra cerca, no lejos", () => {
    const handle = { x: 100, y: 100 };
    expect(isOver(handle, { x: 105, y: 95 })).toBe(true);
    expect(isOver(handle, { x: 106, y: 100 })).toBe(false);
    expect(isOver(null, { x: 0, y: 0 })).toBe(false);
  });
});
