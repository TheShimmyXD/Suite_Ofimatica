import { expect, it } from "vitest";
import { sheetPrefix } from "./references";

it("una hoja lleva comillas si su nombre se puede confundir", () => {
  const names = ["Hoja1", "Año_2.a", "Mi hoja", "d'obra", "A1", "RC", "2026", "a-b"];
  expect(names.map(sheetPrefix)).toEqual([
    "Hoja1!",
    "Año_2.a!",
    "'Mi hoja'!",
    "'d''obra'!",
    "'A1'!",
    "'RC'!",
    "'2026'!",
    "'a-b'!",
  ]);
});
