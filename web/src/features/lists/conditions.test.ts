import { describe, expect, it } from "vitest";
import type { Condition } from "../../api/lists";
import { conditionOf, KIND_NAMES, lineOf } from "./conditions";

describe("las condiciones del cuadro", () => {
  it.each(KIND_NAMES)("%s vuelve a leerse igual", (kind) => {
    expect(lineOf(conditionOf({ kind, text: "obra" }))).toEqual({ kind, text: "obra" });
  });

  it("contiene y comienza por van con comodines", () => {
    const made = (["contains", "begins", "not_ends"] as const).map((kind) =>
      conditionOf({ kind, text: "ob" }),
    );
    expect(made).toEqual([
      { comparison: "equal", text: "*ob*" },
      { comparison: "equal", text: "ob*" },
      { comparison: "notEqual", text: "*ob" },
    ]);
  });

  it.each([
    [
      { comparison: "equal", text: "a*b*" },
      { kind: "equal", text: "a*b*" },
    ],
    [
      { comparison: "equal", text: "*" },
      { kind: "equal", text: "*" },
    ],
    [
      { comparison: "equal", text: "**" },
      { kind: "equal", text: "**" },
    ],
    [
      { comparison: "notEqual", text: "" },
      { kind: "not_equal", text: "" },
    ],
    // El último asterisco es un asterisco de verdad.
    [
      { comparison: "equal", text: "a~*" },
      { kind: "equal", text: "a~*" },
    ],
    [
      { comparison: "equal", text: "*a~*" },
      { kind: "ends", text: "a~*" },
    ],
    [
      { comparison: "greaterThan", text: "5*" },
      { kind: "greater", text: "5*" },
    ],
  ] as [Condition, unknown][])("%o se muestra como %o", (condition, line) => {
    expect(lineOf(condition)).toEqual(line);
  });
});
