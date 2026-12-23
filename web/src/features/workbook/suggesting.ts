// La lista que se abre al escribir una fórmula: funciones, nombres, tablas y sus columnas.
// Medido en Excel: "lista" y "elegir" de tests/fixtures/excel_helps.json.
import type { FormulaHelps } from "../../api/types";
import { isFormula } from "./fixing";
import { contextAt, wordBefore, type TableSpot } from "./formulaContext";
import type { Cell } from "./selection";

export interface Choice {
  label: string;
  /** Lo que se mete en la fórmula. */
  insert: string;
  kind: "function" | "name" | "table" | "column" | "part";
  /** Solo la calcula Excel. */
  uncalculated?: boolean;
}

export interface Suggestion {
  /** Lo escrito que se cambia por lo elegido, desde aquí hasta el cursor. */
  start: number;
  end: number;
  choices: Choice[];
}

// Desde cuántas letras se ofrece también lo que las tiene en medio.
const INNER_FROM = 3;
// Se escriben sin paréntesis.
const CONSTANTS = new Set(["VERDADERO", "FALSO"]);
const PARTS = ["#Todo", "#Datos", "#Encabezados", "#Totales"];
// IM.LOG2 va antes que IM.LOG10, y AÑO entre AMORTIZ y APILAR.
const ORDER = new Intl.Collator("es", { numeric: true });

/** Dónde se escribe la fórmula: los nombres de una hoja solo se ofrecen en ella. */
interface Home {
  sheet: number;
  cell: Cell;
}

/** null si ahí no hay nada que ofrecer. */
export function suggest(
  text: string,
  caret: number,
  helps: FormulaHelps,
  home: Home,
): Suggestion | null {
  if (!isFormula(text)) {
    return null;
  }
  const { inText, table } = contextAt(text, caret);
  if (inText) {
    return null;
  }
  const found = table === null ? wordsAt(text, caret, helps, home) : partsAt(table, helps, home);
  if (found === null || found.start === null) {
    return null;
  }
  const { start, all } = found;
  const typed = text.slice(start, caret);
  const choices = table === null ? matching(all, typed, helps) : startingWith(all, typed);
  return choices.length === 0 ? null : { start, end: caret, choices };
}

/** La fórmula con lo elegido ya puesto, y dónde queda el cursor. */
export function withChoice(text: string, { start, end }: Suggestion, { insert }: Choice) {
  return { text: text.slice(0, start) + insert + text.slice(end), caret: start + insert.length };
}

function wordsAt(text: string, caret: number, helps: FormulaHelps, { sheet }: Home) {
  const typed = wordBefore(text.slice(0, caret));
  const start = caret - typed.length;
  // Después de una hoja va una celda; con $ también lo es.
  if (typed === "" || "!$".includes(text[start - 1])) {
    return null;
  }
  const names = helps.names.filter((name) => name.sheet === null || name.sheet === sheet);
  const all: Choice[] = [
    ...helps.functions.map(({ name, calculated }) => ({
      label: name,
      insert: CONSTANTS.has(name) ? name : `${name}(`,
      kind: "function" as const,
      uncalculated: !calculated,
    })),
    ...names.map(({ name }) => ({ label: name, insert: name, kind: "name" as const })),
    ...helps.tables.map(({ name }) => ({ label: name, insert: name, kind: "table" as const })),
  ];
  return { start, all };
}

function partsAt({ name, start, ofRow, wrapped }: TableSpot, helps: FormulaHelps, home: Home) {
  const { row, column } = home.cell;
  const own = helps.tables.find(
    ({ sheet, body: { top, left, bottom, right } }) =>
      sheet === home.sheet && top <= row && row <= bottom && left <= column && column <= right,
  );
  const wanted = name.toLowerCase();
  const table = name ? helps.tables.find((one) => one.name.toLowerCase() === wanted) : own;
  if (table === undefined) {
    return null;
  }
  const columns = table.columns.map((label): Choice => {
    const written = label.replace(/[[\]#']/g, "'$&");
    // Con @ y sin corchetes propios, un nombre con espacios los necesita.
    const isPlain = /^[\p{L}\d_]+$/u.test(label);
    const insert = ofRow && !wrapped && !isPlain ? `[${written}]` : written;
    return { label, insert, kind: "column" };
  });
  const row_: Choice = { label: "@ - Esta fila", insert: "@", kind: "part" };
  // Sin nombre delante, la fórmula está en la tabla: solo se ofrece su fila.
  const parts = name ? PARTS.map((label): Choice => ({ label, insert: label, kind: "part" })) : [];
  return { start, all: ofRow ? columns : [row_, ...columns, ...parts] };
}

/** Lo que empieza por lo escrito y, desde tres letras, lo que lo tiene en medio. */
function matching(all: Choice[], typed: string, helps: FormulaHelps): Choice[] {
  const wanted = typed.toLowerCase();
  const older = new Set(helps.functions.filter((one) => one.older).map((one) => one.name));
  // Las funciones viejas van al final de su grupo.
  const rank = ({ label, kind }: Choice) => {
    const at = label.toLowerCase().indexOf(wanted);
    if (at < 0 || (at > 0 && wanted.length < INNER_FROM)) {
      return -1;
    }
    return (at === 0 ? 0 : 2) + (kind === "function" && older.has(label) ? 1 : 0);
  };
  return all
    .map((choice) => ({ choice, rank: rank(choice) }))
    .filter((one) => one.rank >= 0)
    .sort((a, b) => a.rank - b.rank || ORDER.compare(a.choice.label, b.choice.label))
    .map((one) => one.choice);
}

/** Las columnas y partes de una tabla siguen en su orden. */
function startingWith(all: Choice[], typed: string): Choice[] {
  const wanted = typed.toLowerCase();
  const reach = wanted.length < INNER_FROM ? 0 : Infinity;
  return all.filter(({ label }) => {
    const at = label.toLowerCase().indexOf(wanted);
    return at >= 0 && at <= reach;
  });
}
