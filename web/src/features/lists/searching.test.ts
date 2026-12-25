import { describe, expect, it } from "vitest";
import { SEARCHES, valuesOf } from "../../test/excelLists";
import { acceptedMarks, foundLeaves } from "./searching";
import { branchesOf, leavesOf } from "./valueTree";

describe("buscar en la lista de una flecha", () => {
  it("el banco trae las 39 búsquedas", () => {
    expect(SEARCHES).toHaveLength(39);
  });

  it.each(SEARCHES)("en $name, '$text' deja a la vista lo de Excel", ({ all, text, found }) => {
    const leaves = foundLeaves(leavesOf(valuesOf(all)), text);
    expect(branchesOf(leaves).map(({ depth, label }) => [depth, label])).toEqual(
      found.map(([depth, label]) => [depth, label]),
    );
  });

  it("un signo del texto no es un comodín", () => {
    const texts = ["xa*b", "a.b(1)", "acb(1)"];
    const leaves = texts.map((text, id) => ({ id, date: null, text }));
    const seen = (search: string) => foundLeaves(leaves, search).map((leaf) => leaf.text);
    // Con ~ se busca como cualquier texto: basta con que lo contenga.
    expect(seen("a~*")).toEqual(["xa*b"]);
    expect(seen("a.b(*")).toEqual(["a.b(1)"]);
  });

  it("las tildes cuentan", () => {
    const [{ all }] = SEARCHES;
    const found = foundLeaves(leavesOf(valuesOf(all)), "árbol");
    expect(found.map((leaf) => leaf.text)).toEqual(["Árbol"]);
  });
});

describe("aceptar una búsqueda", () => {
  const leaves = [0, 1, 2].map((id) => ({ id, date: null, text: "abc"[id] }));
  const [before, found] = [[true, false, false], leaves.slice(1)];

  it("deja solo lo encontrado que sigue marcado", () => {
    expect(acceptedMarks(before, found, [true, true, false], false)).toEqual([false, true, false]);
  });

  it("al agregar conserva lo que ya se veía, también si se desmarcó", () => {
    expect(acceptedMarks(before, found, [true, true, false], true)).toEqual([true, true, false]);
    expect(acceptedMarks([true, true, true], found, [true, true, false], true)).toEqual([
      ...[true, true, true],
    ]);
  });
});
