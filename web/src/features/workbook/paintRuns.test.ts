import { describe, expect, it } from "vitest";
import type { CellRun } from "../../api/types";
import { runLines } from "./paintRuns";

const run = (text: string, size = 10): CellRun => ({
  text,
  family: "Calibri",
  size,
  line: size * 2,
  bold: false,
  italic: false,
  strike: false,
  underline: null,
  color: null,
  script: null,
});
// Cada letra mide la décima parte de su tamaño.
const measure = ({ size }: CellRun, text: string) => (text.length * size) / 10;
const lines = (runs: CellRun[], width: number, least = 0) => runLines(runs, width, least, measure);
const texts = (runs: CellRun[], width: number) =>
  lines(runs, width).map(({ pieces }) => pieces.map(({ text }) => text));

describe("runLines", () => {
  it("una palabra con dos formatos no se parte entre ellos", () => {
    expect(texts([run("una pala"), run("bra")], 8)).toEqual([["una"], ["pala", "bra"]]);
  });

  it("mide cada tramo con su letra", () => {
    expect(texts([run("abc "), run("def", 20)], 9)).toEqual([["abc"], ["def"]]);
    expect(texts([run("abc "), run("def", 20)], 10)).toEqual([["abc ", "def"]]);
  });

  it("sin ajuste es una sola línea, sin los saltos", () => {
    expect(texts([run("uno\n"), run("dos\r\ntres")], Infinity)).toEqual([["uno", "dostres"]]);
  });

  it("un salto dentro de un tramo abre línea, y una vacía conserva el alto mínimo", () => {
    const found = lines([run("a\n\nb", 5)], 100, 16);
    expect(found.map(({ pieces }) => pieces.length)).toEqual([1, 0, 1]);
    expect(found.map(({ height }) => height)).toEqual([16, 16, 16]);
  });

  it("el alto y la base son los de la letra más grande de la línea", () => {
    const [mixed] = lines([run("a", 10), run("b", 20)], Infinity);
    const [large] = lines([run("b", 20)], Infinity);
    expect([mixed.height, mixed.ascent]).toEqual([large.height, large.ascent]);
  });
});
