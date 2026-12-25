import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ListView } from "../../api/lists";
import { SortDialog, SortDoubt } from "./SortDialogs";

const AREA = { top: 1, left: 2, bottom: 9, right: 4 };
const LIST: ListView = {
  ...{ area: AREA, has_heading: true },
  headings: ["Fruta", "", "Precio"],
  kinds: ["text", "date", "number"],
};

const select = (name: string) => screen.getByRole<HTMLSelectElement>("combobox", { name });
const choose = (name: string, value: string) =>
  fireEvent.change(select(name), { target: { value } });
const button = (name: string) => screen.getByRole("button", { name });
const pick = (name: string) => fireEvent.click(button(name));
const check = (name: string) => fireEvent.click(screen.getByRole("checkbox", { name }));
/** La columna y el sentido de cada nivel. */
const shown = () =>
  screen
    .queryAllByRole("listitem")
    .map((row) => [...row.querySelectorAll("select")].map(({ value }) => value));

function openSort(list = LIST) {
  const [onSort, onClose] = [vi.fn(), vi.fn()];
  render(<SortDialog list={list} onSort={onSort} onClose={onClose} />);
  return { onSort, onClose };
}

describe("el cuadro de ordenar", () => {
  it("empieza con un nivel sin columna, y hasta elegirla no se acepta", () => {
    const { onSort } = openSort();
    expect(shown()).toEqual([["", "up"]]);
    expect(select("Columna del nivel 1")).toHaveFocus();
    expect(button("Aceptar")).toBeDisabled();
    fireEvent.keyDown(select("Columna del nivel 1"), { key: "Enter" });
    expect(onSort).not.toHaveBeenCalled();
    choose("Columna del nivel 1", "4");
    choose("Orden del nivel 1", "down");
    pick("Aceptar");
    expect(onSort.mock.calls).toEqual([
      [{ area: AREA, has_heading: true }, [{ column: 4, descends: true }], false],
    ]);
  });

  it("el orden se llama según de qué sea la columna, como en Excel", () => {
    openSort();
    const orders = () => [...select("Orden del nivel 1").options].map(({ text }) => text);
    expect(orders()).toEqual(["A a Z", "Z a A"]);
    choose("Columna del nivel 1", "2");
    expect(orders()).toEqual(["A a Z", "Z a A"]);
    choose("Columna del nivel 1", "3");
    expect(orders()).toEqual([
      "De más antiguos a más recientes",
      "De más recientes a más antiguos",
    ]);
    choose("Columna del nivel 1", "4");
    expect(orders()).toEqual(["De menor a mayor", "De mayor a menor"]);
  });

  it("las columnas se llaman por su encabezado o, sin él, por su letra", () => {
    openSort();
    const names = () => [...select("Columna del nivel 1").options].map(({ text }) => text);
    expect(names()).toEqual(["", "Fruta", "(Columna C)", "Precio"]);
    check("Mis datos tienen encabezados");
    expect(names()).toEqual(["", "Columna B", "Columna C", "Columna D"]);
  });

  it("los niveles se agregan, se copian, se mueven y se quitan, y manda el primero", () => {
    const { onSort } = openSort();
    choose("Columna del nivel 1", "2");
    pick("Agregar nivel");
    expect(screen.getByText("Luego por")).toBeInTheDocument();
    expect(button("Aceptar")).toBeDisabled();
    choose("Columna del nivel 2", "4");
    choose("Orden del nivel 2", "down");
    pick("Copiar nivel");
    expect(shown()).toEqual([
      ["2", "up"],
      ["4", "down"],
      ["4", "down"],
    ]);
    expect(button("Bajar")).toBeDisabled();
    pick("Eliminar nivel");
    pick("Subir");
    expect(button("Subir")).toBeDisabled();
    expect(shown()).toEqual([
      ["4", "down"],
      ["2", "up"],
    ]);
    pick("Bajar");
    pick("Subir");
    check("Distinguir mayúsculas de minúsculas");
    check("Mis datos tienen encabezados");
    pick("Aceptar");
    expect(onSort.mock.calls).toEqual([
      [
        { area: AREA, has_heading: false },
        [
          { column: 4, descends: true },
          { column: 2, descends: false },
        ],
        true,
      ],
    ]);
  });

  it("sin niveles no se acepta, y se puede volver a agregar uno", () => {
    openSort();
    pick("Eliminar nivel");
    expect(shown()).toEqual([]);
    expect(button("Aceptar")).toBeDisabled();
    expect(button("Copiar nivel")).toBeDisabled();
    pick("Agregar nivel");
    expect(shown()).toEqual([["", "up"]]);
  });

  it("los botones actúan sobre el nivel donde se está", () => {
    openSort();
    choose("Columna del nivel 1", "2");
    pick("Agregar nivel");
    choose("Columna del nivel 2", "3");
    fireEvent.focus(select("Orden del nivel 1"));
    pick("Eliminar nivel");
    expect(shown()).toEqual([["3", "up"]]);
  });

  it("Enter en un botón lo pulsa y no acepta; Escape cierra", () => {
    const { onSort, onClose } = openSort();
    choose("Columna del nivel 1", "2");
    fireEvent.keyDown(button("Agregar nivel"), { key: "Enter" });
    fireEvent.keyDown(button("Cancelar"), { key: "Enter" });
    expect(onSort).not.toHaveBeenCalled();
    fireEvent.keyDown(button("Agregar nivel"), { key: "Escape" });
    expect(onClose).toHaveBeenCalledOnce();
  });
});

describe("el aviso antes de ordenar", () => {
  it("propone ampliar, y Enter lo acepta", () => {
    const onAnswer = vi.fn();
    render(<SortDoubt onAnswer={onAnswer} onClose={vi.fn()} />);
    const widens = screen.getByRole("radio", { name: "Ampliar la selección" });
    expect(widens).toBeChecked();
    expect(widens).toHaveFocus();
    fireEvent.keyDown(widens, { key: "Enter" });
    fireEvent.click(screen.getByRole("radio", { name: "Continuar con la selección actual" }));
    pick("Ordenar");
    expect(onAnswer.mock.calls).toEqual([[true], [false]]);
  });
});
