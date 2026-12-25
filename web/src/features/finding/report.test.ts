import { expect, it } from "vitest";
import type { Replaced } from "../../api/finding";
import { edited } from "../../test/sampleBook";
import { foundText, NOTHING, replacedText } from "./report";

const done = (count: number, rest: Partial<Replaced> = {}): Replaced => ({
  edited: edited({ top: 1, left: 1, bottom: 1, right: 1 }),
  count,
  stopped_at: null,
  arrays: 0,
  ...rest,
});
const C5 = { row: 5, column: 3 };

it("dice cuál es de cuántas, o que no hay", () => {
  const spot = C5;
  expect(foundText({ count: 1, position: 1, spot })).toBe("1 de 1 celda");
  expect(foundText({ count: 12_500, position: 3, spot })).toBe("3 de 12.500 celdas");
  expect(foundText({ count: 0, position: 0, spot: null })).toBe(NOTHING);
});

it.each([
  [done(0), NOTHING],
  [done(1), "Se reemplazó en 1 celda."],
  [done(4), "Se reemplazó en 4 celdas."],
  [
    done(4, { stopped_at: C5 }),
    "Se reemplazó en 4 celdas. Se detuvo en C5: su fórmula quedaría mal escrita.",
  ],
  [done(0, { stopped_at: C5 }), "Se detuvo en C5: su fórmula quedaría mal escrita."],
  [done(0, { arrays: 1 }), "1 celda no se tocó por ser de una matriz."],
  [
    done(2, { arrays: 3 }),
    "Se reemplazó en 2 celdas. 3 celdas no se tocaron por ser de una matriz.",
  ],
])("dice qué pasó al reemplazar: %#", (result, text) => {
  expect(replacedText(result)).toBe(text);
});
