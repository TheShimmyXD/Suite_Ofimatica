import { describe, expect, it } from "vitest";
import type { SheetLayout } from "../../api/types";
import { isBlank } from "./scrollBench";

const layout: SheetLayout = {
  rows: 500,
  columns: 10,
  row_size: 20,
  column_size: 64,
  row_bands: [],
  column_bands: [],
  merged: [],
  row_styles: [],
  column_styles: [],
  frozen_rows: 1,
  frozen_columns: 0,
  zoom: 100,
  shows_grid: true,
  drawings: [],
  rules_note: null,
};
const at = (scrollTop: number) => ({
  scrollTop,
  scrollLeft: 0,
  clientWidth: 600,
  clientHeight: 400,
});

describe("isBlank", () => {
  it("mira el bloque que está a la vista", () => {
    expect(isBlank(layout, at(0), new Set())).toBe(true);
    expect(isBlank(layout, at(0), new Set(["A1"]))).toBe(false);
    expect(isBlank(layout, at(3000), new Set(["A1"]))).toBe(true);
    expect(isBlank(layout, at(3000), new Set(["A1", "A129"]))).toBe(false);
  });

  it("la fila fija también cuenta, aunque la vista esté lejos", () => {
    expect(isBlank(layout, at(3000), new Set(["A129"]))).toBe(true);
  });
});
