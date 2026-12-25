import { describe, expect, it } from "vitest";
import type { Area } from "../../api/types";
import { areaOf, layoutOf, MOVED } from "../../test/excelProtection";
import { cell, LAYOUT } from "../../test/sampleBook";
import { Axis, axesOf } from "../workbook/axis";
import { areaSelection, rangeOf, selectionAt, type Cell, type Ground } from "../workbook/selection";
import { canSelect, covers, nextFree, steppedBy, steppedCell, whyLocked } from "./freeCells";

const groundOf = (sheet: string): Ground => {
  const layout = layoutOf(sheet);
  return { ...axesOf(layout), merged: layout.merged, protection: layout.protection };
};
const at = (name: string): Cell => ({ row: areaOf(name).top, column: areaOf(name).left });

describe("la siguiente celda libre", () => {
  const [ROWS, COLUMNS] = [7, 6];
  const free: Area[] = [
    { top: 1, left: 5, bottom: 2, right: 6 },
    { top: 2, left: 2, bottom: 5, right: 3 },
    { top: 4, left: 5, bottom: 6, right: 5 },
    cell(7, 1),
  ];
  const merged = [
    { top: 2, left: 2, bottom: 3, right: 3 },
    { top: 6, left: 4, bottom: 6, right: 5 },
  ];
  const band = (line: number) => [{ first: line, last: line, size: 0 }];
  const ground = {
    rows: new Axis(ROWS, 20, band(5)),
    columns: new Axis(COLUMNS, 64, band(6)),
    merged,
  };
  // Ni bloqueada, ni tapada por una combinada, ni oculta.
  const counts = ({ row, column }: Cell) =>
    free.some((one) => covers([one], cell(row, column))) &&
    merged.every((one) => !covers([one], cell(row, column)) || areaIs(one, row, column)) &&
    row !== 5 &&
    column !== 6;
  const areaIs = ({ top, left }: Area, row: number, column: number) =>
    top === row && left === column;

  it.each([
    [false, false],
    [false, true],
    [true, false],
    [true, true],
  ])("es la misma que recorriendo todas (por columnas %s, hacia atrás %s)", (...ways) => {
    const [byColumns, backwards] = ways;
    const order: Cell[] = [];
    for (let row = 1; row <= ROWS; row += 1) {
      for (let column = 1; column <= COLUMNS; column += 1) {
        order.push({ row, column });
      }
    }
    if (byColumns) {
      order.sort((one, other) => one.column - other.column || one.row - other.row);
    }
    if (backwards) {
      order.reverse();
    }
    order.forEach((start, place) => {
      const round = [...order.slice(place + 1), ...order.slice(0, place + 1)];
      expect(nextFree(ground, free, start, { byColumns, backwards })).toEqual(round.find(counts));
    });
  });

  it("no hay ninguna si todas están bloqueadas u ocultas", () => {
    const way = { byColumns: false, backwards: false };
    expect(nextFree(ground, [], { row: 1, column: 1 }, way)).toBeNull();
    expect(nextFree(ground, [cell(5, 1), cell(1, 6)], { row: 1, column: 1 }, way)).toBeNull();
  });
});

describe("lo que se puede editar", () => {
  it("un área es libre si lo son todas sus celdas, aunque estén en varios rectángulos", () => {
    const closed = groundOf("Cerrada");
    expect(whyLocked(closed, areaOf("C2:C7"))).toBeNull();
    // K1:K12 cruza tres rectángulos, y la fila 9 es libre entera.
    expect(whyLocked(closed, areaOf("K1:K12"))).toBeNull();
    expect(whyLocked(closed, areaOf("C2:C8"))).not.toBeNull();
    expect(whyLocked(closed, areaOf("B2:C2"))).not.toBeNull();
    expect(whyLocked(closed, areaOf("C2:D2"))).not.toBeNull();
    expect(whyLocked(groundOf("Restos"), areaOf("B2"))).toBeNull();
  });

  it("solo se elige lo que la hoja deja", () => {
    const pick = (sheet: string, area: string) =>
      canSelect(groundOf(sheet), areaSelection(areaOf(area)));
    expect(pick("Cerrada", "B2")).toBe(true);
    expect([pick("SinElegir", "B2"), pick("SinElegir", "C2")]).toEqual([false, true]);
    expect(pick("SinElegir", "C2:D2")).toBe(false);
    expect(pick("NadaElegir", "C2")).toBe(false);
  });
});

describe("moverse donde no se eligen las bloqueadas", () => {
  const BY = {
    "+{RIGHT}": { do: "move", down: 0, right: 1, extend: true },
    "+{DOWN}": { do: "move", down: 1, right: 0, extend: true },
  } as const;
  const EXTENDED = MOVED.filter(([, , [keys]]) => keys in BY);

  it.each(EXTENDED)("%s %s %s estira como en Excel", (sheet, from, [keys], wanted) => {
    const ground = groundOf(sheet);
    const next = steppedBy(ground, selectionAt(at(from)), BY[keys as keyof typeof BY]);
    expect(rangeOf(ground.merged, next)).toEqual(areaOf(wanted));
  });

  it("una página va a su celda o, si está bloqueada, a la libre que sigue", () => {
    const ground = groundOf("SinElegir");
    expect(steppedCell(ground, at("C2"), 3, 0)).toEqual(at("C5"));
    // C8 está bloqueada, y la fila 9 es libre entera.
    expect(steppedCell(ground, at("C2"), 6, 0)).toEqual(at("C9"));
  });

  it("sin protección se mueve como siempre", () => {
    const ground = { ...axesOf(LAYOUT), merged: [] };
    expect(steppedCell(ground, at("C2"), 0, 1)).toEqual(at("D2"));
  });
});
