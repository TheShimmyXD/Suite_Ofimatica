import { describe, expect, it } from "vitest";
import type { Run, TextBox } from "../../api/types";
import { textLines } from "./shapeText";

const run = (text: string, more: Partial<Run> = {}): Run => ({
  text,
  family: "Calibri",
  size: 10,
  bold: false,
  italic: false,
  underline: false,
  strike: false,
  color: "#000000",
  ...more,
});
const boxOf = (runs: Run[], wrap = true): TextBox => ({
  paragraphs: [{ runs, align: "l", size: 10 }],
  anchor: "t",
  margins: [0, 0, 0, 0],
  wrap,
  clips: [true, true],
});
/** Cada letra mide la mitad de su alto. */
const measure = ({ size }: Run, text: string) => (text.length * size) / 2;
const linesOf = (box: TextBox, width: number) =>
  textLines(box, width, measure).map(({ pieces }) => pieces.map(({ text }) => text));

describe("textLines", () => {
  it("parte por palabras y no cuenta el espacio del final", () => {
    expect(linesOf(boxOf([run("uno dos tres")]), 35)).toEqual([["uno dos"], ["tres"]]);
  });

  it("sigue la línea con otro formato", () => {
    const runs = [run("uno "), run("dos tres", { bold: true })];
    expect(linesOf(boxOf(runs), 35)).toEqual([["uno ", "dos"], ["tres"]]);
  });

  it("sin ajuste solo parte en los saltos", () => {
    const runs = [run("uno dos"), run("\n"), run("tres")];
    expect(linesOf(boxOf(runs, false), 1)).toEqual([["uno dos"], ["tres"]]);
  });

  it("una palabra más ancha que el cuadro va sola", () => {
    expect(linesOf(boxOf([run("a larguísima b")]), 20)).toEqual([["a"], ["larguísima"], ["b"]]);
  });

  it("el alto es el de la letra más grande, y el de un párrafo vacío, el suyo", () => {
    const [mixed] = textLines(boxOf([run("a"), run("B", { size: 20 })]), 100, measure);
    const [empty] = textLines(boxOf([]), 100, measure);
    expect([mixed.height, mixed.width]).toEqual([20 * 1.221, 15]);
    expect(empty.height).toBeCloseTo(12.21);
  });
});
