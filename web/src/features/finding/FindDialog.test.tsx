import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import type { FoundCell } from "../../api/finding";
import { FindDialog } from "./FindDialog";
import { tabOf, type Tab } from "./findTabs";
import type { Asked, Finding } from "./useFinding";

const ASKED: Asked = { what: "pera", text: "", whole: false, match_case: false, in_values: false };

const CELLS: FoundCell[] = [
  { row: 2, column: 1, name: "fruta", value: "pera", formula: null },
  { row: 3, column: 28, name: null, value: "pera!", formula: '=A2&"!"' },
  { row: 6, column: 3, name: null, value: "pera", formula: null },
];

function openBox(
  tab: Tab,
  asked: Partial<Asked> = {},
  report: string | null = null,
  shown: Partial<Pick<Finding, "cells" | "active">> = {},
) {
  const calls = {
    ...{ open: vi.fn(), close: vi.fn(), ask: vi.fn() },
    ...{ findNext: vi.fn(), replaceOne: vi.fn(), replaceAll: vi.fn() },
    ...{ listAll: vi.fn(), goTo: vi.fn() },
  };
  const finding: Finding = {
    ...{ tab, asked: { ...ASKED, ...asked }, report },
    ...{ cells: null, active: { row: 1, column: 1 } },
    ...shown,
    ...calls,
  };
  render(<FindDialog finding={finding} tab={tab} />);
  return calls;
}
const field = (name: string) => screen.getByRole<HTMLInputElement>("textbox", { name });
const button = (name: string) => screen.getByRole("button", { name });

it("al abrirse deja marcado lo que se buscó la última vez", () => {
  openBox("find");
  const what = field("Buscar:");
  expect(what).toHaveFocus();
  expect([what.selectionStart, what.selectionEnd]).toEqual([0, 4]);
});

it("buscar no muestra lo de reemplazar, ni al revés lo de buscar en valores", () => {
  openBox("find");
  expect(screen.queryByRole("button", { name: "Reemplazar todos" })).toBeNull();
  expect(screen.queryByRole("textbox", { name: "Reemplazar con:" })).toBeNull();
  expect(screen.getByRole("combobox", { name: "Buscar en:" })).toHaveValue("formulas");
});

it("la pestaña de reemplazar", () => {
  const calls = openBox("replace", { in_values: true });
  expect(screen.queryByRole("combobox")).toBeNull();
  fireEvent.change(field("Reemplazar con:"), { target: { value: "uva" } });
  expect(calls.ask).toHaveBeenLastCalledWith({ text: "uva" });
  fireEvent.click(button("Reemplazar"));
  fireEvent.click(button("Reemplazar todos"));
  expect(calls.replaceOne).toHaveBeenCalledTimes(1);
  expect(calls.replaceAll).toHaveBeenCalledTimes(1);
});

it("Enter y el botón buscan el siguiente, y con Mayús el anterior", () => {
  const { findNext } = openBox("find");
  fireEvent.keyDown(field("Buscar:"), { key: "Enter" });
  fireEvent.keyDown(field("Buscar:"), { key: "Enter", shiftKey: true });
  fireEvent.click(button("Buscar siguiente"));
  fireEvent.click(button("Buscar siguiente"), { shiftKey: true });
  // Enter en un botón es pulsarlo: el navegador ya manda su clic.
  fireEvent.keyDown(button("Cerrar"), { key: "Enter" });
  expect(findNext.mock.calls).toEqual([[false], [true], [false], [true]]);
});

it("sin nada que buscar no se puede", () => {
  const { findNext } = openBox("replace", { what: "" });
  for (const name of ["Buscar todos", "Buscar siguiente", "Reemplazar", "Reemplazar todos"]) {
    expect(button(name)).toBeDisabled();
  }
  fireEvent.keyDown(field("Buscar:"), { key: "Enter" });
  expect(findNext).not.toHaveBeenCalled();
});

it("Escape cierra, Ctrl+L y Ctrl+B cambian de pestaña y ninguna tecla sale del cuadro", () => {
  const outside = vi.fn();
  window.addEventListener("keydown", outside);
  const { close, open } = openBox("find");
  const what = field("Buscar:");
  fireEvent.keyDown(what, { key: "z", ctrlKey: true });
  fireEvent.keyDown(what, { key: "L", ctrlKey: true });
  what.setSelectionRange(1, 1);
  fireEvent.keyDown(what, { key: "b", ctrlKey: true });
  expect([what.selectionStart, what.selectionEnd]).toEqual([0, 4]);
  fireEvent.keyDown(what, { key: "Escape" });
  window.removeEventListener("keydown", outside);
  expect(open.mock.calls).toEqual([["replace"]]);
  expect(close).toHaveBeenCalledTimes(1);
  expect(outside).not.toHaveBeenCalled();
});

it("la lista dice el nombre, la celda, el valor y la fórmula", () => {
  openBox("find", {}, null, { cells: CELLS, active: { row: 3, column: 28 } });
  const rows = within(screen.getByRole("listbox")).getAllByRole("option");
  const texts = rows.map((row) => [...row.children].map(({ textContent }) => textContent));
  expect(texts).toEqual([
    ["fruta", "$A$2", "pera", ""],
    ["", "$AB$3", "pera!", '=A2&"!"'],
    ["", "$C$6", "pera", ""],
  ]);
  expect(rows.map((row) => row.getAttribute("aria-selected"))).toEqual(["false", "true", "false"]);
});

it.each([
  [3, "ArrowDown", 6],
  [3, "ArrowUp", 2],
  [6, "ArrowDown", 6],
  [2, "ArrowUp", 2],
  [3, "Home", 2],
  [3, "End", 6],
  // Con la celda activa fuera de la lista, se entra por la primera.
  [9, "ArrowDown", 2],
  [9, "ArrowUp", 2],
])("en la fila %i, %s lleva a la fila %i", (from, key, to) => {
  const active = CELLS.find(({ row }) => row === from) ?? { row: from, column: 1 };
  const { goTo } = openBox("find", {}, null, { cells: CELLS, active });
  fireEvent.keyDown(screen.getByRole("listbox"), { key });
  expect(goTo.mock.lastCall?.[0]).toMatchObject({ row: to });
});

it("un clic en la lista lleva a esa celda y le deja el teclado a la lista", () => {
  const { goTo } = openBox("replace", {}, null, { cells: CELLS });
  field("Buscar:").focus();
  fireEvent.click(screen.getAllByRole("option")[2]);
  expect(goTo).toHaveBeenCalledWith(CELLS[2]);
  expect(screen.getByRole("listbox")).toHaveFocus();
});

it("las opciones y el resultado", () => {
  const { ask } = openBox("find", {}, "3 de 12 celdas");
  fireEvent.click(screen.getByRole("checkbox", { name: "Coincidir mayúsculas y minúsculas" }));
  fireEvent.click(
    screen.getByRole("checkbox", { name: "Coincidir con el contenido de toda la celda" }),
  );
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "values" } });
  expect(ask.mock.calls).toEqual([
    [{ match_case: true }],
    [{ whole: true }],
    [{ in_values: true }],
  ]);
  expect(screen.getByRole("status")).toHaveTextContent("3 de 12 celdas");
});

it("se lleva por el título sin salir de la ventana", () => {
  openBox("find");
  const box = screen.getByRole("dialog", { name: "Buscar y reemplazar" });
  const title = screen.getByRole("heading");
  const place = { left: 500, top: 100, right: 900, bottom: 130 };
  vi.spyOn(title, "getBoundingClientRect").mockReturnValue(place as DOMRect);
  const drag = (type: "pointerDown" | "pointerMove" | "pointerUp", x: number, y: number) =>
    fireEvent(
      title,
      new MouseEvent(type.toLowerCase(), { bubbles: true, clientX: x, clientY: y, button: 0 }),
    );
  drag("pointerMove", 300, 300);
  expect(box.style.transform).toBe("translate(0px)");
  drag("pointerDown", 600, 110);
  drag("pointerMove", 580, 150);
  expect(box.style.transform).toBe("translate(-20px, 40px)");
  drag("pointerMove", -900, -900);
  expect(box.style.transform).toBe("translate(-500px, -100px)");
  drag("pointerUp", 580, 150);
  drag("pointerMove", 600, 200);
  expect(box.style.transform).toBe("translate(-500px, -100px)");
});

it("un clic fuera de los campos no se lleva el teclado", () => {
  openBox("replace");
  // fireEvent da false si se frenó lo que haría el navegador.
  expect(fireEvent.mouseDown(screen.getByRole("heading"))).toBe(false);
  expect(fireEvent.mouseDown(button("Reemplazar"))).toBe(false);
  expect(fireEvent.mouseDown(field("Reemplazar con:"))).toBe(true);
});

it("qué pestaña abre cada tecla", () => {
  expect(["b", "F", "L", "h", "n"].map(tabOf)).toEqual([
    ...["find", "find", "replace", "replace"],
    undefined,
  ]);
});
