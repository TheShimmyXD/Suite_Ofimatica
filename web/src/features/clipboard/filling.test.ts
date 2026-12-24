import { describe, expect, it } from "vitest";
import type { SheetLayout } from "../../api/types";
import { Axis } from "../workbook/axis";
import { sheetPoint, type View } from "../workbook/panes";
import { areaNamed, measuredDrags } from "../../test/excelDrags";
import { same } from "../workbook/selection";
import { handleAt, isOver, pulledTo } from "./filling";

const SOURCE = { top: 5, left: 3, bottom: 6, right: 4 };

describe("hasta dónde llega el arrastre, como en Excel", () => {
  // Las filas y columnas del libro donde se midió.
  const [rows, columns] = [new Axis(100, 20, []), new Axis(26, 80, [])];

  it.each(measuredDrags())("$name", ({ source, goal, x, y, selection, isEmpty }) => {
    const point = {
      x: columns.start(goal.left) + 80 * x,
      y: rows.start(goal.top) + 20 * y,
    };
    const pull = pulledTo(source, point, rows, columns);
    expect(pull?.area ?? source).toEqual(selection);
    // Lo borrado es lo que queda fuera; con todo borrado, lo elegido no cambia.
    expect(pull !== null && same(pull.area, source)).toBe(isEmpty);
  });

  it("hacia adentro dice qué se borra", () => {
    const source = areaNamed("A1:B6");
    expect(pulledTo(source, { x: 155, y: 70 }, rows, columns)).toEqual({
      area: areaNamed("A1:B4"),
      cleared: areaNamed("A5:B6"),
    });
    expect(pulledTo(source, { x: 70, y: 118 }, rows, columns)).toEqual({
      area: areaNamed("A1:A6"),
      cleared: areaNamed("B1:B6"),
    });
  });

  it("mientras no pasa de la mitad de la celda de al lado no hay nada que hacer", () => {
    const source = areaNamed("B2");
    expect(pulledTo(source, { x: 160, y: 49 }, rows, columns)).toBeNull();
    expect(pulledTo(source, { x: 158, y: 38 }, rows, columns)).toBeNull();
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

  it("un punto de la pantalla, en píxeles de la hoja", () => {
    const layout = { frozen_rows: 2, frozen_columns: 0 } as SheetLayout;
    const moved = { ...view, layout, scrollTop: 100, scrollLeft: 64 };
    expect(sheetPoint(moved, 48 + 10, 22 + 50)).toEqual({ x: 74, y: 150 });
    // Lo fijo no se desplaza.
    expect(sheetPoint(moved, 48 + 10, 22 + 30).y).toBe(30);
  });

  it("se agarra cerca, no lejos", () => {
    const handle = { x: 100, y: 100 };
    expect(isOver(handle, { x: 105, y: 95 })).toBe(true);
    expect(isOver(handle, { x: 106, y: 100 })).toBe(false);
    expect(isOver(null, { x: 0, y: 0 })).toBe(false);
  });
});
