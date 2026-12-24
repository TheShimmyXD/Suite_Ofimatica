// Los casos medidos en Excel con teclas y con la lista: tests/fixtures/excel_validation.json.
import measured from "../../../tests/fixtures/excel_validation.json";
import type { AlertView } from "../api/validation";

/** Un aviso como lo leyó el juez, con sus botones y el que tenía el teclado. */
interface SeenAlert {
  title: string;
  parts: [kind: string, text: string][];
  focus: string;
}

interface SeenList {
  list: string[];
  chosen: number;
}

interface Left {
  cell: string;
  text: string;
  format: string;
  selection: string;
}

/** Hoja, celda, teclas de cada paso, lo que se vio tras cada uno y cómo quedó la celda. */
type Measured<T> = [string, string, string[], (T | null)[], Left | "escribiendo"];

export const TYPED = measured.teclas as unknown as Measured<SeenAlert>[];
export const LISTED = measured.listas as unknown as Measured<SeenList>[];

const plain = (label: string) => label.replace("&", "");

/** Los botones de un aviso, sin el de Ayuda, que la suite no tiene. */
export const buttonsOf = ({ parts }: SeenAlert): string[] =>
  parts
    .filter(([kind]) => kind === "Button")
    .map(([, text]) => plain(text))
    .filter((label) => label !== "Ayuda");

export const focusOf = ({ focus }: SeenAlert): string => plain(focus);

/** El aviso que manda el Python para lo que mostró Excel. */
export function alertOf(seen: SeenAlert): AlertView {
  const texts = seen.parts.filter(([kind, text]) => kind === "Static" && text !== "");
  const names = buttonsOf(seen);
  const severity = names.includes("Reintentar")
    ? "stop"
    : names.includes("Sí")
      ? "warning"
      : "information";
  return { severity, title: seen.title, text: texts[0][1].replaceAll("\r", "\n") };
}
