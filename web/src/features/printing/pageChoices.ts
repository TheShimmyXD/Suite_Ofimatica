// Lo que ofrecen los menús de la página, con los nombres y las medidas de Excel en español.
import type { Margins, PageSettings } from "../../api/printing";

export interface Choice<T> {
  id: string;
  label: string;
  value: T;
}

/** Ya ocupa otro nombre, o no está entre los que se ofrecen. */
export const CUSTOM = "custom";
/** La opción que abre el cuadro para escribir las medidas. */
export const ASK = "ask";

const CM_PER_INCH = 2.54;

const PAPER_NAMES: [number, string][] = [
  [1, "Carta, 21,6 x 27,9 cm"],
  [5, "Oficio, 21,6 x 35,6 cm"],
  [14, "Folio, 21,6 x 33 cm"],
  [3, "Tabloide, 27,9 x 43,2 cm"],
  [6, "Estamento, 14 x 21,6 cm"],
  [7, "Ejecutivo, 18,4 x 26,7 cm"],
  [8, "A3, 29,7 x 42 cm"],
  [9, "A4, 21 x 29,7 cm"],
  [11, "A5, 14,8 x 21 cm"],
  [12, "B4 (JIS), 25 x 35,4 cm"],
  [13, "B5 (JIS), 18,2 x 25,7 cm"],
];
export const PAPERS: Choice<number>[] = PAPER_NAMES.map(([value, label]) => ({
  ...{ id: String(value), label, value },
}));

export const MARGINS: Choice<Margins>[] = [
  {
    id: "normal",
    label: "Normales",
    value: { left: 0.7, right: 0.7, top: 0.75, bottom: 0.75, header: 0.3, footer: 0.3 },
  },
  {
    id: "wide",
    label: "Anchos",
    value: { left: 1, right: 1, top: 1, bottom: 1, header: 0.5, footer: 0.5 },
  },
  {
    id: "narrow",
    label: "Estrechos",
    value: { left: 0.25, right: 0.25, top: 0.75, bottom: 0.75, header: 0.3, footer: 0.3 },
  },
];

export type Scaling = Pick<PageSettings, "scale" | "fit">;
export const SCALES: Choice<Scaling>[] = [
  { id: "none", label: "Sin escalado", value: { scale: 100, fit: null } },
  { id: "page", label: "Ajustar hoja en una página", value: { scale: 100, fit: [1, 1] } },
  {
    id: "columns",
    label: "Ajustar todas las columnas en una página",
    value: { scale: 100, fit: [1, 0] },
  },
  {
    id: "rows",
    label: "Ajustar todas las filas en una página",
    value: { scale: 100, fit: [0, 1] },
  },
];

/** Dos medidas del archivo son la misma si se ven iguales en centímetros. */
const isSame = (one: number, other: number) => Math.abs(one - other) < 0.005 / CM_PER_INCH;

export const marginsId = (now: Margins): string =>
  MARGINS.find(({ value }) =>
    (Object.keys(value) as (keyof Margins)[]).every((side) => isSame(value[side], now[side])),
  )?.id ?? CUSTOM;

export const scalingId = ({ scale, fit }: Scaling): string =>
  SCALES.find(({ value }) =>
    fit === null || value.fit === null
      ? fit === value.fit && scale === value.scale
      : fit[0] === value.fit[0] && fit[1] === value.fit[1],
  )?.id ?? CUSTOM;

/** Los papeles que se ofrecen, con el de la hoja aunque no sea de los conocidos. */
export const papersWith = (paper: number): Choice<number>[] =>
  PAPERS.some(({ value }) => value === paper)
    ? PAPERS
    : [...PAPERS, { id: String(paper), label: "El que trae el libro", value: paper }];

/** Cómo se dice una escala que no está en el menú. */
export function scalingText({ scale, fit }: Scaling): string {
  if (fit === null) {
    return `Escala al ${scale} %`;
  }
  const [wide, tall] = fit.map((pages) => (pages === 0 ? "las que haga falta" : String(pages)));
  return `Ajustar a ${wide} de ancho por ${tall} de alto`;
}

/** Pulgadas a centímetros, como se escriben aquí. */
export const inCentimeters = (inches: number): string =>
  String(Math.round(inches * CM_PER_INCH * 100) / 100).replace(".", ",");

/** Lo escrito, en pulgadas; null si no es una medida. */
export function fromCentimeters(text: string): number | null {
  const clean = text.trim().replace(",", ".");
  return /^\d+(\.\d*)?$|^\.\d+$/.test(clean) ? Number(clean) / CM_PER_INCH : null;
}

/** Un número entero escrito, entre esos dos; null si no lo es. */
export function wholeNumber(text: string, least: number, most: number): number | null {
  const value = /^\s*\d+\s*$/.test(text) ? Number(text) : NaN;
  return value >= least && value <= most ? value : null;
}
