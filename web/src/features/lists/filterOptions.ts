// Lo que ofrece el menú de una flecha según de qué sea su columna, con los textos de Excel. Sin
// React.
import type { ColumnKind, FilterRule, RuleView } from "../../api/lists";
import { conditionOf, lineOf, type KindName, type Line } from "./conditions";

/** Las dos condiciones de un cuadro. kind es "" en la que no se usa. */
export interface Draft {
  lines: [DraftLine, DraftLine];
  needsAll: boolean;
}

export interface DraftLine {
  kind: KindName | "";
  text: string;
}

/** Lo que hace una opción: filtrar ya, o preguntar antes. */
export type Pick = { rule: FilterRule } | { ask: "top" } | { ask: "conditions"; draft: Draft };

export interface Option {
  label: string;
  pick: Pick;
  /** Si va separada de la anterior. */
  isApart?: boolean;
}

interface Names {
  up: string;
  down: string;
  filters: string;
}

export const NAMES: Record<ColumnKind, Names> = {
  text: { up: "Ordenar de A a Z", down: "Ordenar de Z a A", filters: "Filtros de texto" },
  number: {
    up: "Ordenar de menor a mayor",
    down: "Ordenar de mayor a menor",
    filters: "Filtros de número",
  },
  date: {
    up: "Ordenar de más antiguo a más reciente",
    down: "Ordenar de más recientes a más antiguos",
    filters: "Filtros de fecha",
  },
};

const ask = (first: KindName | "", second: KindName | "" = ""): Pick => ({
  ask: "conditions",
  draft: {
    lines: [
      { kind: first, text: "" },
      { kind: second, text: "" },
    ],
    needsAll: true,
  },
});

const OPTIONS: Record<ColumnKind, Option[]> = {
  text: [
    { label: "Es igual a...", pick: ask("equal") },
    { label: "No es igual a...", pick: ask("not_equal") },
    { label: "Comienza por...", pick: ask("begins"), isApart: true },
    { label: "Termina con...", pick: ask("ends") },
    { label: "Contiene...", pick: ask("contains"), isApart: true },
    { label: "No contiene...", pick: ask("not_contains") },
  ],
  number: [
    { label: "Es igual a...", pick: ask("equal") },
    { label: "No es igual a...", pick: ask("not_equal") },
    { label: "Mayor que...", pick: ask("greater"), isApart: true },
    { label: "Mayor o igual que...", pick: ask("greater_or_equal") },
    { label: "Menor que...", pick: ask("less") },
    { label: "Menor o igual que...", pick: ask("less_or_equal") },
    { label: "Entre...", pick: ask("greater_or_equal", "less_or_equal") },
    { label: "Diez mejores...", pick: { ask: "top" }, isApart: true },
    { label: "Superior del promedio", pick: { rule: { above_average: true } } },
    { label: "Inferior al promedio", pick: { rule: { above_average: false } } },
  ],
  // Las de Excel que dependen del día (hoy, este mes...) no están.
  date: [
    { label: "Es igual a...", pick: ask("equal") },
    { label: "Antes...", pick: ask("less"), isApart: true },
    { label: "Después...", pick: ask("greater") },
    { label: "Entre...", pick: ask("greater_or_equal", "less_or_equal") },
  ],
};

/** Las opciones de una columna. "Filtro personalizado" llega con lo que ya la filtra. */
export function optionsOf(kind: ColumnKind, rule: RuleView | null): Option[] {
  const custom = { label: "Filtro personalizado...", pick: customOf(rule), isApart: true };
  return [...OPTIONS[kind], custom];
}

function customOf(rule: RuleView | null): Pick {
  const [first, second] = rule?.conditions.map(lineOf) ?? [];
  if (first === undefined) {
    return ask("equal");
  }
  const lines: Draft["lines"] = [first, second ?? { kind: "", text: "" }];
  // Con una sola condición, la segunda que se agregue va con "Y".
  return {
    ask: "conditions",
    draft: { lines, needsAll: second === undefined || rule!.needs_all },
  };
}

// Sin nada escrito, estas dos buscan las vacías o las que no lo están.
const TAKES_NOTHING = new Set<KindName | "">(["equal", "not_equal"]);

/** Lo que se filtra con un cuadro; null si no dice nada. */
export function ruleOf({ lines, needsAll }: Draft): FilterRule | null {
  const used = lines.filter(
    (line): line is Line => line.kind !== "" && (line.text !== "" || TAKES_NOTHING.has(line.kind)),
  );
  return used.length === 0
    ? null
    : { conditions: used.map(conditionOf), needs_all: needsAll && used.length > 1 };
}
