import { describe as group, expect, it } from "vitest";
import { DELIMITERS, describe, EXCEL_FORMAT, withCurrent } from "./textFormat";

group("cómo está escrito un CSV", () => {
  it("se dice en una línea", () => {
    expect(describe(EXCEL_FORMAT)).toBe(
      "separado por punto y coma, decimales con coma, UTF-8 con marca",
    );
    expect(describe({ delimiter: "\t", decimal: ".", encoding: "cp1252" })).toBe(
      "separado por tabulador, decimales con punto, Windows",
    );
  });

  it("un separador que no está en la lista también se puede elegir", () => {
    expect(withCurrent(DELIMITERS, "#").at(-1)).toEqual({ value: "#", label: "#" });
    expect(withCurrent(DELIMITERS, ";")).toBe(DELIMITERS);
  });
});
