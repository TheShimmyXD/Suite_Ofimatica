import { describe, expect, it } from "vitest";
import { measuredSteps } from "../../test/excelHelps";
import { cycleFixed } from "./fixing";

const STEPS = measuredSteps("fijar").filter(
  ({ keys, before }) => keys === "{F4}" && before !== null && !before.mode.includes("Señalar"),
);

describe("F4 deja la fórmula como Excel", () => {
  it.each(STEPS)("$name", ({ before, after }) => {
    const { text, from, to } = before!;
    const found = cycleFixed(text!, from, to) ?? { text, start: from, end: to };
    expect(found).toEqual({ text: after.text, start: after.from, end: after.to });
  });
});
