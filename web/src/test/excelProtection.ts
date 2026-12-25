// Los casos medidos en Excel en hojas protegidas: tests/fixtures/excel_protection.json.
import measured from "../../../tests/fixtures/excel_protection.json";
import areas from "../../../tests/fixtures/protected_areas.json";
import type { SheetProtection } from "../api/protection";
import type { Area, SheetLayout } from "../api/types";
import { columnNumber } from "../shared/references";
import { cell, LAYOUT } from "./sampleBook";

/** Hoja, lo elegido, las teclas, el aviso tras cada paso y cómo quedó. */
type Typed = [string, string, string[], (object | null)[], object | "escribiendo"];
/** Hoja, celda, teclas y lo elegido después. */
type Moved = [string, string, [string], string];

export const TYPED = measured.teclas as unknown as Typed[];
export const MOVED = measured.mover as unknown as Moved[];
export const WHY = "La hoja está protegida.";

/** La protección que manda el Python: tests/app/test_excel_protection.py comprueba las áreas. */
const protectionOf = (sheet: string): SheetProtection => ({
  selects_locked: sheet !== "SinElegir" && sheet !== "NadaElegir",
  selects_free: sheet !== "NadaElegir",
  free: sheet === "Rangos" ? areas.Rangos : areas.Cerrada,
  why: WHY,
});

/** Las medidas de una hoja de protected.xlsx. Restos trae la etiqueta, pero no protege. */
export const layoutOf = (sheet: string): SheetLayout => ({
  ...LAYOUT,
  rows: 9,
  columns: 11,
  merged: [
    { top: 2, left: 5, bottom: 2, right: 6 },
    { top: 3, left: 5, bottom: 3, right: 6 },
  ],
  protection: sheet === "Restos" ? null : protectionOf(sheet),
});

/** B2 o E2:F2. */
export function areaOf(name: string): Area {
  const spots = name.split(":").map((spot) => {
    const [, letters, row] = /^([A-Z]+)(\d+)$/.exec(spot)!;
    return cell(Number(row), columnNumber(letters));
  });
  return { ...spots[0], bottom: spots.at(-1)!.bottom, right: spots.at(-1)!.right };
}
