// El ratón en los encabezados de Excel: tests/fixtures/excel_sizes.json, de juez/medidas.py.
import { readFileSync } from "node:fs";

/** Lo que miden las columnas A a I y las filas 1 a 10, y una columna y una fila de más allá. */
interface Sizes {
  columns: number[];
  rows: number[];
  far: [number, number];
}

/** Un arrastre de by píxeles desde el borde de line, o un doble clic si by es null. */
interface Step {
  chosen: string;
  line: string;
  /** Si se tomó justo después del borde y no justo antes. */
  isAfter: boolean;
  by: number | null;
}

export interface HeadCase {
  name: string;
  step: Step;
  after: Sizes;
}

type Bank = Record<string, Sizes & { steps: [string, string, number | null][] }>;

const bank = (
  JSON.parse(readFileSync("../tests/fixtures/excel_sizes.json", "utf-8")) as { mouse: Bank }
).mouse;

export const SIZES_BEFORE: Sizes = bank.nada;

export function headCases(): HeadCase[] {
  return Object.entries(bank).flatMap(([name, { steps, ...after }]) =>
    steps.map(([chosen, line, by]) => ({
      name,
      step: { chosen, line: line.replace("+", ""), isAfter: line.endsWith("+"), by },
      after,
    })),
  );
}
