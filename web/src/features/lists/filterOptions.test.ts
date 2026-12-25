import { describe, expect, it } from "vitest";
import type { RuleView } from "../../api/lists";
import { optionsOf, ruleOf, type Draft } from "./filterOptions";

const labels = (kind: "text" | "number" | "date") => optionsOf(kind, null).map((one) => one.label);
const RULE: RuleView = {
  conditions: [
    { comparison: "equal", text: "p*" },
    { comparison: "greaterThan", text: "5" },
  ],
  needs_all: false,
  top: null,
  above_average: null,
  other: false,
};
const customOf = (rule: RuleView | null) => {
  const { pick } = optionsOf("text", rule).at(-1)!;
  return "ask" in pick && pick.ask === "conditions" ? pick.draft : null;
};
const draft = (lines: Draft["lines"], needsAll = true): Draft => ({ lines, needsAll });
const NONE = { kind: "", text: "" } as const;

describe("las opciones del menú", () => {
  // Leídas en el Excel de la VM el 2026-12-25.
  it("son las de Excel para cada clase de columna", () => {
    expect(labels("text")).toEqual([
      ...["Es igual a...", "No es igual a...", "Comienza por...", "Termina con..."],
      ...["Contiene...", "No contiene...", "Filtro personalizado..."],
    ]);
    expect(labels("number")).toEqual([
      ...["Es igual a...", "No es igual a...", "Mayor que...", "Mayor o igual que..."],
      ...["Menor que...", "Menor o igual que...", "Entre...", "Diez mejores..."],
      ...["Superior del promedio", "Inferior al promedio", "Filtro personalizado..."],
    ]);
    expect(labels("date")).toEqual([
      ...["Es igual a...", "Antes...", "Después...", "Entre...", "Filtro personalizado..."],
    ]);
  });

  it("'Filtro personalizado' trae las condiciones que ya hay", () => {
    expect(customOf(RULE)).toEqual({
      lines: [
        { kind: "begins", text: "p" },
        { kind: "greater", text: "5" },
      ],
      needsAll: false,
    });
    const one = { ...RULE, conditions: RULE.conditions.slice(0, 1) };
    expect(customOf(one)).toEqual({ lines: [{ kind: "begins", text: "p" }, NONE], needsAll: true });
    const top = { ...RULE, conditions: [], top: { count: 3, is_top: true, is_percent: false } };
    expect(customOf(top)?.lines).toEqual([{ kind: "equal", text: "" }, NONE]);
    expect(customOf(null)?.needsAll).toBe(true);
  });
});

describe("lo que se filtra con un cuadro", () => {
  it("lleva las condiciones escritas, unidas por Y o por O", () => {
    const lines: Draft["lines"] = [
      { kind: "greater_or_equal", text: "2" },
      { kind: "less_or_equal", text: "7" },
    ];
    const conditions = [
      { comparison: "greaterThanOrEqual", text: "2" },
      { comparison: "lessThanOrEqual", text: "7" },
    ];
    expect(ruleOf(draft(lines))).toEqual({ conditions, needs_all: true });
    expect(ruleOf(draft(lines, false))).toEqual({ conditions, needs_all: false });
  });

  it("una sin texto no cuenta, salvo para buscar las vacías", () => {
    expect(ruleOf(draft([{ kind: "contains", text: "" }, NONE]))).toBeNull();
    expect(ruleOf(draft([{ kind: "", text: "algo" }, NONE]))).toBeNull();
    expect(ruleOf(draft([{ kind: "not_equal", text: "" }, NONE]))).toEqual({
      conditions: [{ comparison: "notEqual", text: "" }],
      needs_all: false,
    });
  });
});
