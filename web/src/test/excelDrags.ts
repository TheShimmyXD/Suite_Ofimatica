// Hasta dónde llega el controlador en Excel: tests/fixtures/excel_dragging.json, de juez/arrastrar.py.
import { readFileSync } from "node:fs";
import type { Area } from "../api/types";

type Step = [verb: string, ...rest: (string | number)[]];

interface Case {
  steps: Step[];
  after: { cells: Record<string, string>; selection: string };
}

export interface Drag {
  name: string;
  source: Area;
  /** La celda donde se suelta, y en qué parte de su ancho y de su alto. */
  goal: Area;
  x: number;
  y: number;
  selection: Area;
  /** Si se borró todo lo elegido: la selección no cambia y no queda nada. */
  isEmpty: boolean;
}

/** B2 o A1:C5. */
export function areaNamed(name: string): Area {
  const [first, last = first] = name.split(":").map((text) => {
    const [, letters, row] = /^([A-Z]+)(\d+)$/.exec(text)!;
    const column = [...letters].reduce((sum, letter) => sum * 26 + letter.charCodeAt(0) - 64, 0);
    return { row: Number(row), column };
  });
  return { top: first.row, left: first.column, bottom: last.row, right: last.column };
}

const holds = (area: Area, { top, left }: Area): boolean =>
  area.top <= top && top <= area.bottom && area.left <= left && left <= area.right;

/** Los arrastres en hojas sin filas ocultas: ahí todas miden lo mismo. */
export function measuredDrags(): Drag[] {
  const text = readFileSync("../tests/fixtures/excel_dragging.json", "utf-8");
  const bank = JSON.parse(text) as Record<string, string | Record<string, Case>>;
  const cases = Object.values(bank).flatMap((group) =>
    typeof group === "string" ? [] : Object.entries(group),
  );
  return cases.flatMap(([name, { steps, after }]) => {
    const drag = steps.find(([verb]) => verb === "drag");
    const chosen = steps.find(([verb]) => verb === "select");
    if (!drag || !chosen || steps.some(([verb]) => verb === "filter" || verb === "hide")) {
      return [];
    }
    const [source, goal] = [areaNamed(String(chosen[1])), areaNamed(String(drag[1]))];
    // Sin decir la parte, el juez suelta apenas pasada la mitad.
    const [x, y] = [
      drag[3] ?? (goal.left < source.left ? 0.4 : 0.6),
      drag[4] ?? (goal.top < source.top ? 0.4 : 0.6),
    ].map(Number);
    const isEmpty =
      after.selection === chosen[1] &&
      !Object.keys(after.cells).some((place) => holds(source, areaNamed(place)));
    return [{ name, source, goal, x, y, selection: areaNamed(after.selection), isEmpty }];
  });
}
