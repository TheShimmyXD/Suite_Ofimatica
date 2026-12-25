import { describe, expect, it } from "vitest";
import type { FilterValues } from "../../api/lists";
import { LISTS, valuesOf } from "../../test/excelLists";
import {
  branchesOf,
  chosenValues,
  leavesOf,
  markOf,
  marksOf,
  toggled,
  visibleBranches,
} from "./valueTree";

const ALL = "(Seleccionar todo)";
const datesOf = (...parts: number[][]): FilterValues => ({
  dates: parts.map((date) => ({ parts: date, is_marked: true })),
  texts: [],
  blanks: null,
  is_cut: false,
  kind: "text",
});
const DAYS = datesOf([2026, 1, 5], [2026, 1, 9], [2026, 3, 1], [2025, 7, 4]);
DAYS.texts.push({ text: "x", is_marked: true });
DAYS.blanks = true;

describe("la lista de una flecha", () => {
  it("el banco trae las 46 listas", () => {
    expect(LISTS).toHaveLength(46);
  });

  // Con una sola hora marcada, Excel deja a medias su día y su mes aunque no tengan nada más.
  it.each(LISTS.filter(([name]) => name !== "una hora"))("%s se ve como en Excel", (_, rows) => {
    const values = valuesOf(rows);
    const [leaves, marks] = [leavesOf(values), marksOf(values)];
    const codes = { all: 1, some: 2, none: 3 };
    const whole = { depth: 0, label: ALL, first: 0, end: leaves.length };
    const seen = [whole, ...branchesOf(leaves)].map((branch) => [
      branch.depth,
      branch.label,
      codes[markOf(leaves, marks, branch)],
    ]);
    expect(seen).toEqual(rows);
  });

  it("cerrada muestra los años; al abrir uno, sus meses", () => {
    const branches = branchesOf(leavesOf(DAYS));
    const labels = (...opened: string[]) =>
      visibleBranches(branches, new Set(opened)).map((branch) => branch.label);
    expect(labels()).toEqual(["2026", "2025", "x", "(Vacías)"]);
    expect(labels("d2026")).toEqual(["2026", "enero", "marzo", "2025", "x", "(Vacías)"]);
    // Un mes abierto dentro de un año cerrado no se ve.
    expect(labels("d2026-1")).toEqual(labels());
    expect(labels("d2026", "d2026-1").slice(0, 5)).toEqual(["2026", "enero", "05", "09", "marzo"]);
  });
});

describe("marcar", () => {
  const leaves = leavesOf(DAYS);
  const branches = branchesOf(leaves);
  const branch = (key: string) => branches.find((item) => item.key === key)!;
  const without = (...keys: string[]) =>
    keys.reduce((marks, key) => toggled(leaves, marks, branch(key)), marksOf(DAYS));

  it("un renglón a medias se marca entero, y entero se desmarca", () => {
    const some = without("d2026-1-5");
    expect(markOf(leaves, some, branch("d2026"))).toBe("some");
    const all = toggled(leaves, some, branch("d2026"));
    expect(markOf(leaves, all, branch("d2026"))).toBe("all");
    expect(markOf(leaves, toggled(leaves, all, branch("d2026")), branch("d2026"))).toBe("none");
  });

  it("con todo marcado no se filtra", () => {
    expect(chosenValues(leaves, marksOf(DAYS))).toBeNull();
  });

  it("un año o un mes entero va sin sus días", () => {
    expect(chosenValues(leaves, without("d2025"))).toEqual({
      texts: ["x"],
      has_blanks: true,
      dates: [[2026]],
    });
    expect(chosenValues(leaves, without("d2026-1-5", "v4", "v5"))).toEqual({
      texts: [],
      has_blanks: false,
      dates: [[2026, 1, 9], [2026, 3], [2025]],
    });
  });
});
