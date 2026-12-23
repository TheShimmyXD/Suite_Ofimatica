// Lo que hizo Excel al escribir fórmulas: tests/fixtures/excel_helps.json, de juez/ayuda.py.
import { readFileSync } from "node:fs";
import type { FormulaHelps } from "../api/types";

/** Lo que se veía tras cada paso. mode es el de la barra de estado de Excel. */
export interface Seen {
  text: string | null;
  from: number;
  to: number;
  mode: string;
  list: string[] | null;
  chosen: number | null;
}

export type Case = [
  asked: [sheet: string, spot: string, steps: string[], read: string[]],
  answer: [seen: Seen[], cells: Record<string, string>],
];

const read = (name: string): unknown =>
  JSON.parse(readFileSync(`../tests/fixtures/${name}.json`, "utf-8"));
const bank = read("excel_helps") as Record<string, Case[]>;

/** Lo que ofrece la suite en ese mismo libro, helping.xlsx. */
export const HELPS = read("helping_helps") as FormulaHelps;

/** Los casos de un grupo, con todos sus pasos. */
export const measuredCases = (group: string): Case[] => bank[group];

export interface Step {
  name: string;
  sheet: string;
  spot: string;
  keys: string;
  /** Lo que había antes de oprimir las teclas; null en el primer paso. */
  before: Seen | null;
  after: Seen;
}

/** Cada paso de un grupo por separado, con lo que había antes. */
export function measuredSteps(group: string): Step[] {
  return bank[group].flatMap(([[sheet, spot, steps], [seen]]) =>
    steps.map((keys, i) => ({
      name: `${spot}: ${steps.slice(0, i + 1).join(" ")}`,
      sheet,
      spot,
      keys,
      before: seen[i - 1] ?? null,
      after: seen[i],
    })),
  );
}
