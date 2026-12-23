import { describe, expect, it } from "vitest";
import { keysAfter, type SheetKeys } from "./sheetKeys";

let made = 0;
const create = () => `k${++made}`;
const start = (...names: string[]) => keysAfter(new Map(), [], names, create);
const step = (keys: SheetKeys, before: string[], after: string[]) =>
  keysAfter(keys, before, after, create);

describe("la clave de cada hoja", () => {
  it("es distinta en cada una y no depende del orden", () => {
    const keys = start("A", "B");
    expect(keys.get("A")).not.toBe(keys.get("B"));
    expect(step(keys, ["A", "B"], ["B", "A"])).toEqual(keys);
  });

  it("sigue a la hoja cuando cambia de nombre y cuando se deshace", () => {
    const keys = start("A", "B");
    const renamed = step(keys, ["A", "B"], ["Ventas", "B"]);
    expect(renamed.get("Ventas")).toBe(keys.get("A"));
    expect(step(renamed, ["Ventas", "B"], ["A", "B"]).get("A")).toBe(keys.get("A"));
  });

  it("no se la queda otra hoja que tome el nombre viejo", () => {
    const renamed = step(start("A"), ["A"], ["B"]);
    const added = step(renamed, ["B"], ["B", "A"]);
    expect(added.get("A")).not.toBe(added.get("B"));
  });

  it("vuelve con la hoja que se quitó", () => {
    const keys = start("A", "B");
    const removed = step(keys, ["A", "B"], ["B"]);
    expect(step(removed, ["B"], ["A", "B"]).get("A")).toBe(keys.get("A"));
  });
});
