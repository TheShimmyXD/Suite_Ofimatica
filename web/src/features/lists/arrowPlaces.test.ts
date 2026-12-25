import { describe, expect, it } from "vitest";
import { LAYOUT } from "../../test/sampleBook";
import { Axis } from "../workbook/axis";
import type { View } from "../workbook/panes";
import { arrowsIn, menuPlace, sidePlace } from "./arrowPlaces";

const viewOf = (more: Partial<View> = {}): View => ({
  rows: new Axis(100, 20, []),
  columns: new Axis(20, 64, []),
  layout: LAYOUT,
  scrollTop: 0,
  scrollLeft: 0,
  width: 600,
  height: 400,
  ...more,
});
const LIST = { area: { top: 3, left: 2, bottom: 9, right: 4 }, filtering: [3], in_table: false };
const columnsIn = (view: View) => arrowsIn(view, [LIST]).map(({ column }) => column);

describe("las flechas de un filtro", () => {
  it("van abajo a la derecha de su encabezado, y dicen cuál filtra", () => {
    const seen = arrowsIn(viewOf(), [LIST]);
    // B3 va de 112 a 176 y de 62 a 82.
    expect(seen[0]).toEqual({
      ...{ area: LIST.area, column: 2, isFiltering: false },
      ...{ left: 159, top: 65, size: 16 },
    });
    expect(seen.map(({ column, isFiltering }) => [column, isFiltering])).toEqual([
      [2, false],
      [3, true],
      [4, false],
    ]);
  });

  it("caben en una celda pequeña, y en una mínima no están", () => {
    const [small] = arrowsIn(viewOf({ rows: new Axis(100, 12, []) }), [LIST]);
    expect(small).toMatchObject({ size: 10, top: 22 + 36 - 11 });
    expect(columnsIn(viewOf({ columns: new Axis(20, 7, []) }))).toEqual([]);
  });

  it("no están si su fila no se ve o si el borde de la hoja las corta", () => {
    expect(columnsIn(viewOf({ scrollTop: 60 }))).toEqual([]);
    expect(columnsIn(viewOf({ scrollTop: 44 }))).toEqual([]);
    expect(columnsIn(viewOf({ width: 48 + 64 * 3 - 3 }))).toEqual([2]);
    expect(columnsIn(viewOf({ scrollLeft: 64 * 2 - 10 }))).toEqual([3, 4]);
  });

  it("con la fila fija siguen a la vista, y lo fijo tapa las que pasan debajo", () => {
    const layout = { ...LAYOUT, frozen_rows: 3, frozen_columns: 1 };
    expect(columnsIn(viewOf({ layout, scrollTop: 500 }))).toEqual([2, 3, 4]);
    expect(columnsIn(viewOf({ layout, scrollLeft: 55 }))).toEqual([3, 4]);
  });
});

describe("lo que se despliega", () => {
  const [menu, room] = [
    { width: 280, height: 400 },
    { width: 1000, height: 700 },
  ];
  const rect = (left: number, top: number) => ({ left, top, right: left + 16, bottom: top + 16 });

  it("va debajo de la flecha y termina donde ella", () => {
    expect(menuPlace(rect(500, 100), menu, room)).toEqual({ left: 236, top: 116 });
  });
  it("nunca se sale de la ventana", () => {
    expect(menuPlace(rect(80, 600), menu, room)).toEqual({ left: 0, top: 300 });
  });
  it("lo de un renglón va a su derecha o, si no cabe, a su izquierda", () => {
    expect(sidePlace(rect(500, 100), menu, room)).toEqual({ left: 516, top: 100 });
    expect(sidePlace(rect(800, 500), menu, room)).toEqual({ left: 520, top: 300 });
  });
});
