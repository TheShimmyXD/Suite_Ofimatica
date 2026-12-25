import { describe, expect, it } from "vitest";
import type { Difference } from "../../api/comparing";
import { Axis } from "../workbook/axis";
import { changeAt, changeText, formerPlace, lineAcross, placeText, type Change } from "./changes";
import { scrollAcross, scrollToCenter } from "./tiedScroll";

const area = (top: number, left: number, bottom = top, right = left) => ({
  ...{ top, left, bottom, right },
});
const change = (parts: Partial<Difference>): Change => ({
  ...{ kind: "value", old: area(4, 2), new: area(4, 2), parts: [], before: "", after: "" },
  ...parts,
  pair: 0,
});
// Entraron dos filas antes de la 6 y se borró la 20 de antes.
const RUNS = [
  { old: 1, new: 1, count: 5 },
  { old: 6, new: 8, count: 14 },
  { old: 21, new: 22, count: 1000 },
];

describe("los textos de un cambio", () => {
  it("dice qué filas o columnas entraron o salieron", () => {
    const rows = change({ kind: "lines", old: null, new: area(6, 1, 7, 16_384) });
    expect([placeText(rows), changeText(rows)]).toEqual(["Filas 6 a 7", "Filas insertadas"]);
    const column = change({ kind: "lines", old: area(1, 3, 1_048_576, 3), new: null });
    expect([placeText(column), changeText(column)]).toEqual(["Columna C", "Columna borrada"]);
  });

  it("dice dónde estaba solo si se corrió", () => {
    expect(formerPlace(change({}))).toBeNull();
    expect(formerPlace(change({ new: area(6, 2) }))).toBe("B4");
    expect(formerPlace(change({ old: null }))).toBeNull();
  });

  it("nombra lo que cambió del formato", () => {
    const text = (...parts: Difference["parts"]) => changeText(change({ kind: "format", parts }));
    expect(text("fill")).toBe("Relleno");
    expect(text("fill", "font")).toBe("Relleno y letra");
    expect(text("number", "fill", "border")).toBe("Formato de número, relleno y bordes");
  });
});

describe("qué línea es cuál", () => {
  it("va y vuelve entre las dos versiones", () => {
    expect(lineAcross(RUNS, 6, "old")).toEqual({ line: 8, isExact: true });
    expect(lineAcross(RUNS, 8, "new")).toEqual({ line: 6, isExact: true });
    expect(lineAcross(RUNS, 500, "old")).toEqual({ line: 501, isExact: true });
  });

  it("la que no está en la otra da la que le sigue", () => {
    expect(lineAcross(RUNS, 7, "new")).toEqual({ line: 6, isExact: false });
    expect(lineAcross(RUNS, 20, "old")).toEqual({ line: 22, isExact: false });
  });
});

describe("el desplazamiento de las dos hojas", () => {
  const rail = { axis: new Axis(200, 20, []), frozen: 0 };
  const rails = { old: rail, new: rail };

  it("deja arriba la misma fila", () => {
    expect(scrollAcross(rails, RUNS, "new", "old", 0)).toBe(0);
    // La fila 11 de ahora es la 9 de antes; media fila sigue siendo media fila.
    expect(scrollAcross(rails, RUNS, "new", "old", 210)).toBe(170);
    // En las filas nuevas la otra espera en la que les sigue.
    expect(scrollAcross(rails, RUNS, "new", "old", 110)).toBe(100);
    expect(scrollAcross(rails, RUNS, "new", "old", 130)).toBe(100);
  });

  it("cuenta las filas fijas de cada una", () => {
    const fixed = { ...rails, new: { ...rail, frozen: 2 } };
    expect(scrollAcross(fixed, [{ old: 1, new: 1, count: 200 }], "new", "old", 60)).toBe(100);
  });

  it("una línea a la vista no mueve la hoja; una lejos queda a media pantalla", () => {
    expect(scrollToCenter(rail, 5, 40, 200)).toBe(40);
    expect(scrollToCenter(rail, 100, 0, 200)).toBe(1890);
    expect(scrollToCenter(rail, 2, 500, 200)).toBe(0);
  });
});

it("en una celda con dos cambios da el valor antes que el formato", () => {
  const found = [change({ kind: "format", new: area(1, 1, 9, 9) }), change({})];
  expect(changeAt(found, 0, "new", 4, 2)).toBe(1);
  expect(changeAt(found, 0, "new", 5, 2)).toBe(0);
  expect(changeAt(found, 0, "new", 10, 2)).toBe(-1);
  expect(changeAt(found, 1, "new", 4, 2)).toBe(-1);
});
