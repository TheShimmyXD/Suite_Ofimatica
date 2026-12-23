import { describe, expect, it } from "vitest";
import { actionOf, type Typing } from "./keys";

const stroke = (key: string, held: string[] = []) => ({
  key,
  shiftKey: held.includes("shift"),
  ctrlKey: held.includes("ctrl"),
  altKey: held.includes("alt"),
  metaKey: false,
});
const typing = (mode: Typing["mode"], more: Partial<Typing> = {}): Typing => ({
  mode,
  isListing: false,
  canPoint: false,
  isPointing: false,
  ...more,
});

describe("actionOf", () => {
  it("con el editor cerrado las flechas mueven, y con Mayús extienden", () => {
    const right = { do: "move", down: 0, right: 1 };
    expect(actionOf(stroke("ArrowRight"), null, 9)).toEqual({ ...right, extend: false });
    expect(actionOf(stroke("ArrowRight", ["shift"]), null, 9)).toEqual({ ...right, extend: true });
    expect(actionOf(stroke("PageUp"), null, 9)).toMatchObject({ do: "move", down: -9 });
    expect(actionOf(stroke("Home", ["ctrl"]), null, 9)).toMatchObject({ do: "home", toTop: true });
  });

  it("al escribir encima, lo que mueve deja lo escrito; al corregir es del editor", () => {
    const down = { do: "move", down: 1, right: 0, extend: false };
    const jump = { do: "jump", down: 1, right: 0, extend: true };
    const [arrow, far] = [stroke("ArrowDown"), stroke("ArrowDown", ["ctrl", "shift"])];
    expect(actionOf(far, null, 9)).toEqual(jump);
    expect(actionOf(far, typing("enter"), 9)).toEqual({ do: "leave", by: jump });
    expect(actionOf(arrow, typing("enter"), 9)).toEqual({ do: "leave", by: down });
    expect(actionOf(arrow, typing("edit"), 9)).toBeNull();
    expect(actionOf(stroke("Home"), typing("edit"), 9)).toBeNull();
  });

  it("donde cabe una referencia señala; al corregir, solo si ya se estaba señalando", () => {
    const point = { do: "point", by: { do: "move", down: 1, right: 0, extend: false } };
    const arrow = stroke("ArrowDown");
    expect(actionOf(arrow, typing("enter", { canPoint: true }), 9)).toEqual(point);
    expect(actionOf(arrow, typing("edit", { canPoint: true }), 9)).toBeNull();
    const pointing = typing("edit", { canPoint: true, isPointing: true });
    expect(actionOf(arrow, pointing, 9)).toEqual(point);
    expect(actionOf(stroke(":"), pointing, 9)).toEqual({ do: "stretch" });
    expect(actionOf(stroke(" ", ["ctrl"]), pointing, 9)).toEqual({ do: "widen", byColumns: true });
    expect(actionOf(stroke(" "), pointing, 9)).toBeNull();
  });

  it("con la lista abierta, las flechas la recorren, Tab escribe y Escape la cierra", () => {
    const listing = typing("edit", { isListing: true });
    expect(actionOf(stroke("ArrowUp"), listing, 9)).toEqual({ do: "pick", by: -1 });
    expect(actionOf(stroke("Tab"), listing, 9)).toEqual({ do: "insert" });
    expect(actionOf(stroke("Escape"), listing, 9)).toEqual({ do: "unlist" });
    expect(actionOf(stroke("Enter"), listing, 9)).toMatchObject({ do: "advance", down: 1 });
  });

  it("Alt+Enter parte la línea y Ctrl+Enter la deja, solo si se está escribiendo", () => {
    for (const mode of ["enter", "edit"] as const) {
      expect(actionOf(stroke("Enter", ["alt"]), typing(mode), 9)).toEqual({ do: "break" });
      expect(actionOf(stroke("Enter", ["ctrl"]), typing(mode), 9)).toEqual({ do: "stay" });
    }
    expect(actionOf(stroke("Enter", ["alt"]), null, 9)).toEqual({ do: "nothing" });
    expect(actionOf(stroke("Enter", ["ctrl"]), null, 9)).toEqual({ do: "nothing" });
  });

  it("Enter y Tab avanzan, y con Mayús retroceden", () => {
    const text = typing("edit");
    expect(actionOf(stroke("Enter"), text, 9)).toEqual({ do: "advance", down: 1, right: 0 });
    expect(actionOf(stroke("Tab", ["shift"]), text, 9)).toEqual({
      do: "advance",
      down: 0,
      right: -1,
    });
  });

  it("Alt+= suma, también con Mayús, y Ctrl+AvPág cambia de hoja", () => {
    expect(actionOf(stroke("=", ["alt", "shift"]), null, 9)).toEqual({ do: "sum" });
    expect(actionOf(stroke("PageUp", ["ctrl"]), typing("enter"), 9)).toEqual({
      do: "sheet",
      by: -1,
    });
  });

  it("deja pasar las letras y los atajos de otros", () => {
    for (const key of ["a", "Dead", "="]) {
      expect(actionOf(stroke(key), null, 9)).toBeNull();
    }
    expect(actionOf(stroke("z", ["ctrl"]), null, 9)).toBeNull();
    expect(actionOf(stroke("Delete"), typing("edit"), 9)).toBeNull();
  });
});
