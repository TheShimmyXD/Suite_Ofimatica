import { expect, it } from "vitest";
import type { StyleView } from "../../api/types";
import {
  letterOf,
  pressAcross,
  pressDown,
  pressLetter,
  pressWrap,
  sizeFrom,
  sizeText,
} from "./formatButtons";

const PLAIN: StyleView = {
  family: "Calibri",
  size: 14.67,
  line: 20,
  bold: false,
  italic: false,
  strike: false,
  underline: null,
  color: null,
  fill: null,
  gradient: null,
  left: null,
  right: null,
  top: null,
  bottom: null,
  horizontal: null,
  vertical: null,
  wrap: false,
  shrink: false,
  indent: 0,
  points: 11,
  number_format: "General",
};

// Cada caso es uno de los "boton ..." medidos en Excel: tests/fixtures/excel_formats.json.
it("la letra se pone o se quita según la celda activa", () => {
  expect(pressLetter(PLAIN, "bold")).toEqual({ bold: true });
  expect(pressLetter({ ...PLAIN, bold: true }, "bold")).toEqual({ bold: false });
  expect(pressLetter({ ...PLAIN, underline: "double" }, "underline")).toEqual({ underline: false });
});

it("el lado que ya tiene se suelta: a general, o abajo", () => {
  expect(pressAcross(PLAIN, "center")).toEqual({ horizontal: "center" });
  expect(pressAcross({ ...PLAIN, horizontal: "center" }, "center")).toEqual({
    horizontal: "general",
  });
  expect(pressAcross({ ...PLAIN, horizontal: "center" }, "left")).toEqual({ horizontal: "left" });
  expect(pressDown(PLAIN, "top")).toEqual({ vertical: "top" });
  expect(pressDown({ ...PLAIN, vertical: "top" }, "top")).toEqual({ vertical: "bottom" });
  expect(pressDown(PLAIN, "bottom")).toEqual({ vertical: "bottom" });
  expect(pressWrap({ ...PLAIN, wrap: true })).toEqual({ wrap: false });
});

it("el tamaño se escribe con coma o con punto, de medio en medio", () => {
  expect(["13", " 10,5 ", "10.5", "10,3"].map(sizeFrom)).toEqual([13, 10.5, 10.5, 10.5]);
  expect(["", "0", "410", "doce", "-4"].map(sizeFrom)).toEqual([null, null, null, null, null]);
  expect(sizeText(10.5)).toBe("10,5");
});

it("las teclas del Excel en español y las del inglés", () => {
  expect(["n", "N", "2"].map(letterOf)).toEqual(["bold", "bold", "bold"]);
  expect(letterOf("b")).toBeUndefined();
  expect(["k", "3", "u", "4"].map(letterOf)).toEqual([
    "italic",
    "italic",
    "underline",
    "underline",
  ]);
  expect(letterOf("c")).toBeUndefined();
});
