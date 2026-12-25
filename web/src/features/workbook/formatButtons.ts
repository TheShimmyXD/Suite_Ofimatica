// Qué manda cada botón de formato. Como en Excel, solo mira la celda activa: así lo responden
// los casos "boton ..." de tests/fixtures/excel_formats.json.
import type { BorderChange, FormatChange, StyleView } from "../../api/types";
import type { IconName } from "../../shared/Icon";

export type Letter = "bold" | "italic" | "underline" | "strike";
export type Across = "left" | "center" | "right";
export type Down = "top" | "center" | "bottom";

export const isOn = (style: StyleView, letter: Letter): boolean => Boolean(style[letter]);

/** Una celda sin alineación vertical va abajo. */
export const downOf = (style: StyleView): string => style.vertical ?? "bottom";

export const pressLetter = (style: StyleView, letter: Letter): FormatChange => ({
  [letter]: !isOn(style, letter),
});

/** El lado que ya tiene se suelta: vuelve a general. */
export const pressAcross = (style: StyleView, side: Across): FormatChange => ({
  horizontal: style.horizontal === side ? "general" : side,
});

export const pressDown = (style: StyleView, side: Down): FormatChange => ({
  vertical: downOf(style) === side ? "bottom" : side,
});

export const pressWrap = (style: StyleView): FormatChange => ({ wrap: !style.wrap });

/** El tamaño escrito, con coma o punto. Excel admite de 1 a 409, de medio en medio. */
export function sizeFrom(text: string): number | null {
  const size = Number(text.trim().replace(",", "."));
  return size >= 1 && size <= 409 ? Math.round(size * 2) / 2 : null;
}

export const sizeText = (points: number): string => String(points).replace(".", ",");

/** De #rrggbb a como lo pide la API. */
export const colorCode = (css: string): string => css.replace("#", "").toUpperCase();

const LETTER_KEYS: Record<string, Letter> = {
  n: "bold",
  "2": "bold",
  k: "italic",
  i: "italic",
  "3": "italic",
  u: "underline",
  "4": "underline",
};

/** Lo que cambia Ctrl con esa tecla: las del Excel en español y las del inglés, salvo B, que busca. */
export const letterOf = (key: string): Letter | undefined => LETTER_KEYS[key.toLowerCase()];

export interface BorderChoice {
  name: string;
  icon: IconName;
  change: BorderChange;
}

const OUTSIDE: BorderChange["edges"] = ["left", "right", "top", "bottom"];
const ALL: BorderChange["edges"] = [...OUTSIDE, "inside_h", "inside_v"];

export const BORDERS: BorderChoice[] = [
  { name: "Todos los bordes", icon: "borders", change: { edges: ALL, line: "thin" } },
  { name: "Bordes externos", icon: "borderOutside", change: { edges: OUTSIDE, line: "thin" } },
  {
    name: "Bordes externos gruesos",
    icon: "borderThick",
    change: { edges: OUTSIDE, line: "medium" },
  },
  { name: "Borde inferior", icon: "borderBottom", change: { edges: ["bottom"], line: "thin" } },
  { name: "Borde superior", icon: "borderTop", change: { edges: ["top"], line: "thin" } },
  { name: "Borde izquierdo", icon: "borderLeft", change: { edges: ["left"], line: "thin" } },
  { name: "Borde derecho", icon: "borderRight", change: { edges: ["right"], line: "thin" } },
  {
    name: "Borde inferior doble",
    icon: "borderDouble",
    change: { edges: ["bottom"], line: "double" },
  },
  { name: "Sin borde", icon: "borderNone", change: { edges: ALL, line: null } },
];

export const FONTS = [
  "Aptos Narrow",
  "Arial",
  "Arial Narrow",
  "Calibri",
  "Cambria",
  "Century Gothic",
  "Comic Sans MS",
  "Consolas",
  "Courier New",
  "Garamond",
  "Georgia",
  "Segoe UI",
  "Tahoma",
  "Times New Roman",
  "Trebuchet MS",
  "Verdana",
];

export const SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 36, 48, 72];

/** Los colores estándar de Excel. */
export const STANDARD_COLORS = [
  "#c00000",
  "#ff0000",
  "#ffc000",
  "#ffff00",
  "#92d050",
  "#00b050",
  "#00b0f0",
  "#0070c0",
  "#002060",
  "#7030a0",
];
