import { expect, it } from "vitest";
import {
  CUSTOM,
  fromCentimeters,
  inCentimeters,
  MARGINS,
  marginsId,
  papersWith,
  PAPERS,
  SCALES,
  scalingId,
  scalingText,
  wholeNumber,
} from "./pageChoices";

it("reconoce los márgenes de cada opción, también los que Excel guardó con decimales de más", () => {
  for (const { id, value } of MARGINS) {
    expect(marginsId(value)).toBe(id);
  }
  // Así escribe Excel en español los estrechos: 0,64 y 1,91 cm.
  const saved = { ...MARGINS[2].value, left: 0.25, header: 0.30000000000000004 };
  expect(marginsId(saved)).toBe("narrow");
  expect(marginsId({ ...MARGINS[0].value, top: 0.8 })).toBe(CUSTOM);
});

it("reconoce la escala; la que se ajusta no mira el porcentaje", () => {
  for (const { id, value } of SCALES) {
    expect(scalingId(value)).toBe(id);
  }
  expect(scalingId({ scale: 60, fit: [1, 0] })).toBe("columns");
  expect(scalingId({ scale: 60, fit: null })).toBe(CUSTOM);
  expect(scalingId({ scale: 100, fit: [2, 3] })).toBe(CUSTOM);
  expect(scalingText({ scale: 60, fit: null })).toBe("Escala al 60 %");
  expect(scalingText({ scale: 60, fit: [2, 0] })).toBe(
    "Ajustar a 2 de ancho por las que haga falta de alto",
  );
});

it("ofrece también el papel del libro si no es de los conocidos", () => {
  expect(papersWith(9)).toBe(PAPERS);
  expect(papersWith(256).at(-1)).toEqual({
    ...{ id: "256", label: "El que trae el libro", value: 256 },
  });
});

it("lee y muestra centímetros con coma", () => {
  expect(inCentimeters(0.7)).toBe("1,78");
  expect(inCentimeters(1)).toBe("2,54");
  expect(fromCentimeters(" 2,54 ")).toBe(1);
  expect(fromCentimeters("2.54")).toBe(1);
  expect(fromCentimeters("0")).toBe(0);
  for (const wrong of ["", "-1", "1,2,3", "abc", ","]) {
    expect(fromCentimeters(wrong)).toBeNull();
  }
});

it("solo acepta enteros entre los dos límites", () => {
  expect([wholeNumber("10", 10, 400), wholeNumber(" 400 ", 10, 400)]).toEqual([10, 400]);
  for (const wrong of ["9", "401", "", "1.5", "-20"]) {
    expect(wholeNumber(wrong, 10, 400)).toBeNull();
  }
});
