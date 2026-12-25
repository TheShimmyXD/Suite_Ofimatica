// Los cambios de una comparación: su lista, sus textos y qué línea de una versión es cuál en la otra.
import type {
  ChangeKind,
  ComparisonView,
  Difference,
  Run,
  SheetChange,
  StylePart,
} from "../../api/comparing";
import type { Area } from "../../api/types";
import { cellName, columnLetters } from "../../shared/references";
import { MOST_COLUMNS } from "../workbook/axis";

export type Side = "old" | "new";
export const otherSide = (side: Side): Side => (side === "old" ? "new" : "old");

/** Un cambio de la lista; pair es la posición de su hoja en la comparación. */
export interface Change extends Difference {
  pair: number;
}

/** El color va sobre la hoja, que es blanca en los dos temas. Los tres primeros, como los de Spreadsheet Compare. */
export const KINDS: Record<ChangeKind, { name: string; color: string }> = {
  value: { name: "Valores", color: "#2f9e44" },
  formula: { name: "Fórmulas", color: "#8e44ad" },
  result: { name: "Resultados", color: "#1098ad" },
  format: { name: "Formato", color: "#e08e00" },
  lines: { name: "Filas y columnas", color: "#c2255c" },
};
export const KIND_ORDER = Object.keys(KINDS) as ChangeKind[];

const ONE: Record<Exclude<ChangeKind, "lines" | "format">, string> = {
  value: "Valor",
  formula: "Fórmula",
  result: "Resultado",
};
const PARTS: Record<StylePart, string> = {
  number: "formato de número",
  font: "letra",
  fill: "relleno",
  border: "bordes",
  alignment: "alineación",
  protection: "protección",
  merged: "celdas combinadas",
};

export const listOf = (view: ComparisonView): Change[] =>
  view.pairs.flatMap((pair, place) =>
    pair.differences.map((difference) => ({ ...difference, pair: place })),
  );

const ofRows = ({ left, right }: Area) => left === 1 && right === MOST_COLUMNS;

/** "Fila 12", "Columnas C a E", "B4" o "B4:C6". */
export function areaText(area: Area, kind: ChangeKind): string {
  if (kind === "lines") {
    const [name, first, last] = ofRows(area)
      ? ["Fila", String(area.top), String(area.bottom)]
      : ["Columna", columnLetters(area.left), columnLetters(area.right)];
    return first === last ? `${name} ${first}` : `${name}s ${first} a ${last}`;
  }
  const first = cellName(area.top, area.left);
  const last = cellName(area.bottom, area.right);
  return first === last ? first : `${first}:${last}`;
}

/** Dónde está hoy; lo borrado, dónde estaba. */
export const placeText = (change: Difference): string =>
  areaText((change.new ?? change.old)!, change.kind);

/** Dónde estaba antes, si lo que entró o salió lo corrió. */
export function formerPlace(change: Difference): string | null {
  if (change.old === null || change.new === null) {
    return null;
  }
  const before = areaText(change.old, change.kind);
  return before === areaText(change.new, change.kind) ? null : before;
}

/** Qué cambió: "Valor", "Fila insertada" o "Relleno y letra". */
export function changeText(change: Difference): string {
  if (change.kind === "lines") {
    const area = (change.new ?? change.old)!;
    const isOne = ofRows(area) ? area.top === area.bottom : area.left === area.right;
    const verb = change.new === null ? "borrada" : "insertada";
    return `${ofRows(area) ? "Fila" : "Columna"}${isOne ? "" : "s"} ${verb}${isOne ? "" : "s"}`;
  }
  if (change.kind !== "format") {
    return ONE[change.kind];
  }
  const names = change.parts.map((part) => PARTS[part]);
  const text = [names.slice(0, -1).join(", "), names[names.length - 1]].filter(Boolean).join(" y ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function sheetChangeText({ kind, old_name, new_name, is_visible }: SheetChange): string {
  switch (kind) {
    case "added":
      return `Hoja nueva: ${new_name}`;
    case "removed":
      return `Hoja borrada: ${old_name}`;
    case "renamed":
      return `La hoja ${old_name} ahora se llama ${new_name}`;
    case "moved":
      return `La hoja ${new_name} cambió de lugar`;
    case "visibility":
      return `La hoja ${new_name} ${is_visible ? "se volvió a mostrar" : "se ocultó"}`;
  }
}

/** Dónde queda una línea en la otra versión. Si allí no está, la que le sigue. */
export function lineAcross(
  runs: Run[],
  line: number,
  from: Side,
): { line: number; isExact: boolean } {
  const to = otherSide(from);
  for (const run of runs) {
    if (line < run[from]) {
      return { line: run[to], isExact: false };
    }
    if (line < run[from] + run.count) {
      return { line: run[to] + line - run[from], isExact: true };
    }
  }
  const last = runs[runs.length - 1];
  return { line: last[to] + last.count - 1, isExact: false };
}

/** El cambio de esa celda. Una con valor y formato nuevos da el valor. */
export function changeAt(
  changes: Change[],
  pair: number,
  side: Side,
  row: number,
  column: number,
): number {
  let found = -1;
  for (const [place, change] of changes.entries()) {
    const area = change.pair === pair ? change[side] : null;
    const isThere =
      area !== null &&
      area.top <= row &&
      row <= area.bottom &&
      area.left <= column &&
      column <= area.right;
    if (
      isThere &&
      (found < 0 || KIND_ORDER.indexOf(change.kind) < KIND_ORDER.indexOf(changes[found].kind))
    ) {
      found = place;
    }
  }
  return found;
}
