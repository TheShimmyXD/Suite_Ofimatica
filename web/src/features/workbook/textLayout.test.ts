import { describe, expect, it } from "vitest";
import { wrapText } from "./textLayout";

// Cada letra mide 1: el ancho es cuántas caben.
const wrap = (text: string, width: number) =>
  wrapText(text, width, (piece) => piece.length).map((line) => line.text);

describe("wrapText", () => {
  it("parte por palabras y no cuenta el espacio del final", () => {
    expect(wrap("arena lavada de río", 8)).toEqual(["arena", "lavada", "de río"]);
    expect(wrap("arena de", 5)).toEqual(["arena", "de"]);
  });

  it("respeta los saltos de línea y las líneas vacías", () => {
    expect(wrap("uno\n\ndos", 10)).toEqual(["uno", "", "dos"]);
  });

  it("parte una palabra que no cabe, al menos de a una letra", () => {
    expect(wrap("corrugada", 4)).toEqual(["corr", "ugad", "a"]);
    expect(wrap("abc", 0)).toEqual(["a", "b", "c"]);
  });

  it("dice qué línea cierra cada párrafo", () => {
    const lines = wrapText("a b\nc", 1, (piece) => piece.length);
    expect(lines.map((line) => line.ends)).toEqual([false, true, true]);
  });

  it("dice dónde empieza cada línea en el texto entero, y así lo mide", () => {
    const text = "uno  dos\r\ncorrugada";
    const asked = (piece: string, start: number) => {
      expect(text.slice(start, start + piece.length)).toBe(piece);
      return piece.length;
    };
    const lines = wrapText(text, 4, asked);
    expect(lines.map((line) => line.start)).toEqual([0, 5, 10, 14, 18]);
  });
});
