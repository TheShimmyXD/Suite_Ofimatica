import { describe, expect, it } from "vitest";
import type { LinkView, NoteView } from "../../api/types";
import { linkAt, notesIn, placeBeside, pinnedDrawings } from "./notes";

const RUN = {
  ...{ text: "", family: "Tahoma", size: 12, line: 14, bold: false, italic: false },
  ...{ strike: false, underline: null, color: null, script: null },
};
const note = (more: Partial<NoteView> = {}): NoteView => ({
  ...{ row: 2, column: 2, author: "Ana", runs: [{ ...RUN, text: "Hola" }], fill: "#ffffe1" },
  ...{ always_shown: true, size: [144, 79], start: null, end: null },
  ...more,
});
const link = (address: string, [top, left, bottom, right]: number[]): LinkView => ({
  ...{ area: { top, left, bottom, right }, address, kind: "web", tip: "" },
});

describe("qué tiene cada celda", () => {
  it("si dos enlaces cubren la celda manda el último", () => {
    const links = [link("uno", [1, 1, 5, 5]), link("dos", [2, 2, 2, 2])];
    expect(linkAt(links, { row: 2, column: 2 })?.address).toBe("dos");
    expect(linkAt(links, { row: 5, column: 5 })?.address).toBe("uno");
    expect(linkAt(links, { row: 6, column: 1 })).toBeNull();
  });

  it("cuenta las notas de un área con sus bordes", () => {
    const notes = [note(), note({ row: 4, column: 3 }), note({ row: 5, column: 1 })];
    expect(notesIn(notes, { top: 2, left: 2, bottom: 4, right: 3 })).toHaveLength(2);
  });
});

describe("las que siempre se ven", () => {
  it("solo ellas se pintan en la hoja, en su sitio y con cada salto aparte", () => {
    const start = { row: 1, column: 3, down: 10, right: 15 };
    const end = { row: 5, column: 5, down: 9, right: 15 };
    const runs = [
      { ...RUN, text: "Ana:", bold: true, underline: "single" },
      { ...RUN, text: "\nuno\n\ndos", color: "#ff0000" },
    ];
    const found = pinnedDrawings([note({ always_shown: false }), note({ start, end, runs })]);
    expect(found).toHaveLength(1);
    expect(found[0]).toMatchObject({ start, end });
    const [shape] = found[0].shapes;
    expect(shape).toMatchObject({ fill: "#ffffe1", outline: { color: "#000000" } });
    const pieces = shape.text!.paragraphs[0].runs;
    expect(pieces.map((run) => run.text)).toEqual(["Ana:", "\n", "uno", "\n", "\n", "dos"]);
    expect(pieces.map((run) => run.color)).toEqual(["#000000", ...Array(5).fill("#ff0000")]);
    expect([pieces[0].underline, pieces[2].underline]).toEqual([true, false]);
  });

  it("sin ancla va a la derecha de su celda, con su tamaño", () => {
    const [found] = pinnedDrawings([note({ size: [200, 50] })]);
    expect(found).toMatchObject({ start: { row: 2, column: 3, right: 15 }, end: null });
    expect(found.size).toEqual([200, 50]);
  });
});

describe("dónde sale al pasar el ratón", () => {
  const room = { left: 48, top: 22, width: 600, height: 300 };
  const cell = { left: 100, top: 100, width: 64, height: 20 };

  it("junto a la celda, 15 a la derecha y 10 arriba, y crece con el zoom", () => {
    expect(placeBeside(cell, [144, 79], room, 1)).toEqual({
      ...{ left: 179, top: 90, width: 144, height: 79 },
    });
    expect(placeBeside(cell, [288, 158], room, 2)).toEqual({
      ...{ left: 194, top: 80, width: 288, height: 158 },
    });
  });

  it("si no cabe a la derecha va a la izquierda, y nunca se sale de la vista", () => {
    expect(placeBeside({ ...cell, left: 560 }, [144, 79], room, 1).left).toBe(401);
    expect(placeBeside({ ...cell, top: 22 }, [144, 79], room, 1).top).toBe(26);
    expect(placeBeside({ ...cell, top: 300 }, [144, 79], room, 1).top).toBe(239);
  });
});
