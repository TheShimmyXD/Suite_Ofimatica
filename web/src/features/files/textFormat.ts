// Lo que se puede elegir de un CSV y cómo se llama en la pantalla.
import type { TextFormat } from "../../api/types";

interface Choice {
  value: string;
  label: string;
}

export const DELIMITERS: Choice[] = [
  { value: ";", label: "Punto y coma (;)" },
  { value: ",", label: "Coma (,)" },
  { value: "\t", label: "Tabulador" },
  { value: "|", label: "Barra (|)" },
];
export const DECIMALS: Choice[] = [
  { value: ",", label: "Coma (1.234,5)" },
  { value: ".", label: "Punto (1,234.5)" },
];
export const ENCODINGS: Choice[] = [
  { value: "utf-8-sig", label: "UTF-8 con marca (CSV UTF-8 de Excel)" },
  { value: "utf-8", label: "UTF-8" },
  { value: "cp1252", label: "Windows (CSV de Excel)" },
  { value: "utf-16", label: "UTF-16" },
];

/** El "CSV UTF-8" del Excel del autor. */
export const EXCEL_FORMAT: TextFormat = { delimiter: ";", decimal: ",", encoding: "utf-8-sig" };

/** Las opciones, y también lo que tiene el archivo si no es una de ellas. */
export const withCurrent = (choices: Choice[], value: string): Choice[] =>
  choices.some((choice) => choice.value === value)
    ? choices
    : [...choices, { value, label: value }];

const nameIn = (choices: Choice[], value: string) =>
  choices.find((choice) => choice.value === value)?.label.replace(/ \(.*/, "") ?? value;

/** Cómo está escrito, en una línea. */
export const describe = ({ delimiter, decimal, encoding }: TextFormat): string =>
  `separado por ${nameIn(DELIMITERS, delimiter).toLowerCase()}, ` +
  `decimales con ${nameIn(DECIMALS, decimal).toLowerCase()}, ${nameIn(ENCODINGS, encoding)}`;
