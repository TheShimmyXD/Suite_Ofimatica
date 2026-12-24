import { describe, expect, it } from "vitest";
import { LISTED } from "../../test/excelValidation";
import { markedAfter, offered } from "./choosing";

/** Lo que ofrece cada celda al desplegar su lista. */
const LISTS = new Map(
  LISTED.filter(([, , steps, seen]) => steps[0] === "%{DOWN}" && seen[0]).map(
    ([, spot, , seen]) => [spot, seen[0]!.list],
  ),
);

const TYPING = LISTED.filter(([, , steps]) => /^\w+$/.test(steps[0]) && steps.length === 1);

describe("lo que se ofrece al escribir", () => {
  it.each(TYPING.filter(([, spot]) => LISTS.has(spot)))("%s!%s: %s", (_sheet, spot, keys, seen) => {
    expect(offered(LISTS.get(spot)!, keys[0])).toEqual(seen[0]?.list ?? []);
  });

  it("mira cada palabra del elemento, no solo la primera que lo contiene", () => {
    expect(offered(["cabo abierto", "cabo"], "ab")).toEqual(["cabo abierto"]);
    expect(offered(["uno"], "")).toEqual([]);
  });
});

describe("lo marcado en la lista", () => {
  it("se mueve como en Excel y no se sale", () => {
    const keys = ["PageDown", "End", "Home"];
    const seen: number[] = [];
    keys.reduce((picked, key) => {
      seen.push(markedAfter(key, picked, 30)!);
      return seen.at(-1)!;
    }, 0);
    expect(seen).toEqual([11, 29, 0]);
    expect(markedAfter("ArrowDown", 2, 3)).toBe(2);
    expect(markedAfter("ArrowUp", 0, 3)).toBe(0);
    expect(markedAfter("ArrowRight", 0, 3)).toBe(1);
    expect(markedAfter("a", 0, 3)).toBeNull();
  });
});
