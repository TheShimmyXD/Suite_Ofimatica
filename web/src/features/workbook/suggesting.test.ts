import { describe, expect, it } from "vitest";
import { columnNumber } from "../../shared/references";
import { HELPS, measuredSteps, type Step } from "../../test/excelHelps";
import { suggest, withChoice } from "./suggesting";

// La suite no las ofrece: las rechaza al escribir o no las conoce.
const LEFT_OUT = new Set(["LAMBDA", "LET", "RDTR", "SERVICIOWEB", "VALOR.CAMPO"]);
/** Los valores posibles de un argumento, como "FALSO - Coincidencia exacta": la suite no los da. */
const isValueList = (list: string[] | null) => /^\S+ - (?!Esta fila)/.test(list?.[0] ?? "");

const homeOf = ({ sheet, spot }: Step) => {
  const [, letters, row] = /^([A-Z]+)(\d+)/.exec(spot)!;
  const cell = { row: Number(row), column: columnNumber(letters) };
  return { sheet: sheet === "Hoja1" ? 0 : 1, cell };
};

// Con =año Excel no ofrece FRAC.AÑO, aunque con =ocu sí ofrece CONJUNTOCUBO: la suite la ofrece.
const TYPED = measuredSteps("lista").filter(
  ({ keys, after }) =>
    keys !== "=año" && after.mode.includes("Introducir") && !isValueList(after.list),
);
const PICKED = measuredSteps("elegir").filter(
  ({ keys, before }) => keys === "{TAB}" && before?.list && !isValueList(before.list),
);

describe("la lista ofrece lo mismo que Excel y en el mismo orden", () => {
  it.each(TYPED)("$name", (step) => {
    const { text, to, list } = step.after;
    const found = suggest(text!, to, HELPS, homeOf(step));
    const wanted = (list ?? []).filter((label) => !LEFT_OUT.has(label));
    expect(found?.choices.map(({ label }) => label) ?? []).toEqual(wanted);
  });
});

describe("lo elegido queda escrito como en Excel", () => {
  it.each(PICKED)("$name", (step) => {
    const { text, to, chosen } = step.before!;
    const suggestion = suggest(text!, to, HELPS, homeOf(step))!;
    const written = withChoice(text!, suggestion, suggestion.choices[chosen!]);
    expect(written).toEqual({ text: step.after.text, caret: step.after.to });
  });
});

it("marca las funciones que solo calcula Excel", () => {
  const { choices } = suggest("=pronostico.", 12, HELPS, {
    sheet: 0,
    cell: { row: 1, column: 1 },
  })!;
  const marks = choices.map(({ label, uncalculated }) => [label, uncalculated]);
  expect(marks).toContainEqual(["PRONOSTICO.ETS", true]);
  expect(marks).toContainEqual(["PRONOSTICO.LINEAL", false]);
});
