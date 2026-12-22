import { describe, expect, it } from "vitest";
import { actionOf } from "./keys";
import type { Draft } from "./useCellEditing";

const stroke = (key: string, held: string[] = []) => ({
  key,
  shiftKey: held.includes("shift"),
  ctrlKey: held.includes("ctrl"),
  altKey: held.includes("alt"),
  metaKey: false,
});
const draft = (text: string, mode: Draft["mode"]): Draft => ({
  text,
  mode,
  place: "cell",
  sheet: 0,
  cell: { row: 1, column: 1 },
});

describe("actionOf", () => {
  it("con el editor cerrado las flechas mueven, y con Mayús extienden", () => {
    const right = { do: "move", down: 0, right: 1 };
    expect(actionOf(stroke("ArrowRight"), null, 9)).toEqual({ ...right, extend: false });
    expect(actionOf(stroke("ArrowRight", ["shift"]), null, 9)).toEqual({ ...right, extend: true });
    expect(actionOf(stroke("PageUp"), null, 9)).toMatchObject({ do: "move", down: -9 });
    expect(actionOf(stroke("Home", ["ctrl"]), null, 9)).toMatchObject({ do: "home", toTop: true });
  });

  it("Ctrl con una flecha salta, salvo con el editor abierto", () => {
    const jump = { do: "jump", down: 1, right: 0, extend: true };
    expect(actionOf(stroke("ArrowDown", ["ctrl", "shift"]), null, 9)).toEqual(jump);
    expect(actionOf(stroke("ArrowDown", ["ctrl"]), draft("12", "enter"), 9)).toBeNull();
  });

  it("al escribir encima una flecha deja lo escrito; al corregir o en una fórmula, no", () => {
    const leave = { do: "advance", down: 1, right: 0 };
    expect(actionOf(stroke("ArrowDown"), draft("12", "enter"), 9)).toEqual(leave);
    expect(actionOf(stroke("ArrowDown"), draft("12", "edit"), 9)).toBeNull();
    expect(actionOf(stroke("ArrowDown"), draft("=A1", "enter"), 9)).toBeNull();
  });

  it("Alt+Enter parte la línea solo si se está escribiendo", () => {
    for (const mode of ["enter", "edit"] as const) {
      expect(actionOf(stroke("Enter", ["alt"]), draft("12", mode), 9)).toEqual({ do: "break" });
    }
    expect(actionOf(stroke("Enter", ["alt"]), null, 9)).toEqual({ do: "nothing" });
    expect(actionOf(stroke("Enter", ["ctrl"]), draft("12", "edit"), 9)).toEqual({ do: "nothing" });
  });

  it("Enter y Tab avanzan, y con Mayús retroceden", () => {
    const text = draft("12", "edit");
    expect(actionOf(stroke("Enter"), text, 9)).toEqual({ do: "advance", down: 1, right: 0 });
    expect(actionOf(stroke("Tab", ["shift"]), text, 9)).toEqual({
      do: "advance",
      down: 0,
      right: -1,
    });
  });

  it("deja pasar las letras y los atajos de otros", () => {
    for (const key of ["a", "Dead", "="]) {
      expect(actionOf(stroke(key), null, 9)).toBeNull();
    }
    expect(actionOf(stroke("z", ["ctrl"]), null, 9)).toBeNull();
    expect(actionOf(stroke("Delete"), draft("a", "edit"), 9)).toBeNull();
  });
});
