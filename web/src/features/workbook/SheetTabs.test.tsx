import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { SheetTab } from "../../api/types";
import { SheetTabs } from "./SheetTabs";
import { inkOver } from "./tabColor";
import type { SheetOrders } from "./useStructure";

const tabOf = (index: number, color: string | null = null): SheetTab => ({
  index,
  name: `Hoja${index + 1}`,
  has_cells: true,
  color,
});
const yes = () => Promise.resolve(true);
const orders = {
  add: vi.fn(yes),
  remove: vi.fn(yes),
  rename: vi.fn(yes),
  move: vi.fn(yes),
  copy: vi.fn(yes),
  show: vi.fn(yes),
  paint: vi.fn(yes),
  unprotect: vi.fn(yes),
  unlock: vi.fn(() => Promise.resolve(null)),
} satisfies SheetOrders;
const onChoose = vi.fn();
const onLeave = vi.fn();

const tab = (name: string) => screen.getByRole("tab", { name });
const pick = (name: string) => fireEvent.click(screen.getByRole("menuitem", { name }));
const field = () => screen.getByRole<HTMLInputElement>("textbox");
const settle = () => act(() => Promise.resolve());

/** Cada pestaña mide 60; la Hoja3 está oculta y la Hoja6, detrás de todas, también. */
function open(tabs = [tabOf(0), tabOf(1), tabOf(3), tabOf(4)], hidden = [tabOf(2), tabOf(5)]) {
  render(
    <SheetTabs
      tabs={tabs}
      hidden={hidden}
      chosen={0}
      theme={[["#1f4e79"]]}
      onChoose={onChoose}
      orders={orders}
      onLeave={onLeave}
    />,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (
    this: HTMLElement,
  ) {
    const place = [...document.querySelectorAll("[data-sheet]")].indexOf(this);
    return place < 0 ? new DOMRect(0, 0, 600, 30) : new DOMRect(place * 60, 0, 60, 30);
  });
});

describe("arrastrar una pestaña", () => {
  const drag = (name: string, from: number, to: number) => {
    fireEvent.pointerDown(tab(name), { button: 0, clientX: from });
    fireEvent.pointerMove(tab(name), { clientX: to });
  };
  const drop = (name: string) => {
    fireEvent.pointerUp(tab(name));
    fireEvent.click(tab(name));
  };

  // Los casos medidos en Excel con ratón: juez/pestanas.py.
  it.each([
    ["Hoja1", 30, 132, 3],
    ["Hoja1", 30, 168, 3],
    ["Hoja5", 210, 72, 1],
    ["Hoja5", 210, 108, 1],
    ["Hoja1", 30, 300, 5],
    ["Hoja5", 210, -20, 0],
  ])("la %s, de %i a %i, queda antes de la posición %i", (name, from, to, before) => {
    open();
    drag(name, from, to);
    drop(name);
    expect(orders.move.mock.calls).toEqual([[Number(name.slice(4)) - 1, before]]);
    expect(onChoose).not.toHaveBeenCalled();
  });

  it("señala dónde quedará, y al soltar ya no", () => {
    open();
    drag("Hoja1", 30, 130);
    expect(tab("Hoja4")).toHaveAttribute("data-drop", "before");
    fireEvent.pointerMove(tab("Hoja1"), { clientX: 400 });
    expect(tab("Hoja4")).not.toHaveAttribute("data-drop");
    expect(tab("Hoja5")).toHaveAttribute("data-drop", "after");
    drop("Hoja1");
    expect(tab("Hoja5")).not.toHaveAttribute("data-drop");
  });

  it("donde ya estaba no la mueve, y un clic que tiembla la elige", () => {
    open();
    drag("Hoja1", 30, 90);
    drop("Hoja1");
    drag("Hoja2", 90, 93);
    drop("Hoja2");
    expect(orders.move).not.toHaveBeenCalled();
    expect(onChoose.mock.calls).toEqual([[1]]);
  });

  it("cerca de un extremo corre las pestañas que no caben", () => {
    open();
    const strip = screen.getByRole("tablist");
    // La tira va de 0 a 600.
    drag("Hoja1", 30, 300);
    expect(strip.scrollLeft).toBe(0);
    fireEvent.pointerMove(tab("Hoja1"), { clientX: 590 });
    expect(strip.scrollLeft).toBe(12);
    fireEvent.pointerMove(tab("Hoja1"), { clientX: 10 });
    expect(strip.scrollLeft).toBe(0);
  });

  it("si el sistema lo interrumpe, no mueve nada", () => {
    open();
    drag("Hoja1", 30, 130);
    fireEvent.pointerCancel(tab("Hoja1"));
    expect(tab("Hoja4")).not.toHaveAttribute("data-drop");
    fireEvent.pointerUp(tab("Hoja1"));
    expect(orders.move).not.toHaveBeenCalled();
  });

  it("con el botón derecho no arrastra", () => {
    open();
    fireEvent.pointerDown(tab("Hoja1"), { button: 2, clientX: 30 });
    fireEvent.pointerMove(tab("Hoja1"), { clientX: 200 });
    fireEvent.pointerUp(tab("Hoja1"));
    expect(orders.move).not.toHaveBeenCalled();
  });
});

describe("escribir el nombre", () => {
  // Medido en Excel tecleando en la pestaña.
  it.each(["Enter", "Tab"])("%s lo acepta", async (key) => {
    open();
    fireEvent.doubleClick(tab("Hoja2"));
    fireEvent.change(field(), { target: { value: "a/b:c*" } });
    expect([field().value, field().maxLength]).toEqual(["abc", 31]);
    fireEvent.keyDown(field(), { key });
    await settle();
    expect(orders.rename.mock.calls).toEqual([[1, "abc"]]);
    expect(onLeave).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("Escape lo deja como estaba", async () => {
    open();
    fireEvent.doubleClick(tab("Hoja2"));
    fireEvent.change(field(), { target: { value: "Ventas" } });
    fireEvent.keyDown(field(), { key: "Escape" });
    await settle();
    expect(orders.rename).not.toHaveBeenCalled();
    expect(onLeave).toHaveBeenCalledTimes(1);
  });

  it("sus teclas no llegan a la ventana", () => {
    const heard = vi.fn();
    window.addEventListener("keydown", heard);
    open();
    fireEvent.doubleClick(tab("Hoja2"));
    fireEvent.keyDown(field(), { key: "z", ctrlKey: true });
    window.removeEventListener("keydown", heard);
    expect(heard).not.toHaveBeenCalled();
  });
});

describe("el menú de la pestaña", () => {
  it("duplica, oculta y muestra", () => {
    open();
    fireEvent.contextMenu(tab("Hoja4"));
    pick("Duplicar");
    fireEvent.contextMenu(tab("Hoja4"));
    pick("Ocultar");
    fireEvent.contextMenu(tab("Hoja4"));
    pick("Mostrar...");
    expect(screen.getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "Hoja3",
      "Hoja6",
    ]);
    pick("Hoja3");
    expect(orders.copy.mock.calls).toEqual([[3]]);
    expect(orders.show.mock.calls).toEqual([
      [3, false],
      [2, true],
    ]);
    expect(screen.queryByRole("menu")).toBeNull();
  });

  it("sin hojas ocultas no ofrece mostrar", () => {
    open(undefined, []);
    fireEvent.contextMenu(tab("Hoja1"));
    expect(screen.queryByRole("menuitem", { name: "Mostrar..." })).toBeNull();
  });

  it("pone un color, y lo quita", () => {
    open();
    for (const name of ["Color de pestaña: #1f4e79", "Sin color"]) {
      fireEvent.contextMenu(tab("Hoja2"));
      pick("Color de pestaña...");
      fireEvent.click(screen.getByRole("button", { name }));
    }
    expect(orders.paint.mock.calls).toEqual([
      [1, "1F4E79"],
      [1, null],
    ]);
  });
});

describe("el color", () => {
  it("pinta la pestaña, con la letra que se lee encima", () => {
    open([tabOf(0), tabOf(1, "#ff0000")]);
    expect(tab("Hoja2")).toHaveClass("colored");
    expect(tab("Hoja2").style.getPropertyValue("--tab")).toBe("#ff0000");
    expect(tab("Hoja1")).not.toHaveClass("colored");
  });

  // Leído de una captura del Excel de la VM.
  it.each([
    ["#ff0000", "#ffffff"],
    ["#ffff00", "#000000"],
    ["#92d050", "#000000"],
    ["#d9d9d9", "#000000"],
  ])("sobre %s la letra es %s", (color, ink) => {
    expect(inkOver(color)).toBe(ink);
  });
});
