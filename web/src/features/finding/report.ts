// Lo que dice el cuadro de buscar después de cada orden. Sin React.
import type { Found, Listed, Replaced } from "../../api/finding";
import { cellName } from "../../shared/references";

export const NOTHING = "No se encontró nada con esas opciones.";
export const NOT_HERE = "La celda activa no tiene lo que se busca. Ve antes a una que lo tenga.";

const counted = (count: number, one: string, many: string) =>
  `${count.toLocaleString("es-CO")} ${count === 1 ? one : many}`;

/** Cuál es, de cuántas. */
export const foundText = ({ count, position }: Found): string =>
  count === 0
    ? NOTHING
    : `${position.toLocaleString("es-CO")} de ${counted(count, "celda", "celdas")}`;

/** Cuántas hay y, si no caben todas en la lista, cuántas se ven. */
export function listedText({ count, cells }: Listed): string {
  if (count === 0) {
    return NOTHING;
  }
  const text = counted(count, "celda encontrada", "celdas encontradas");
  return cells.length === count
    ? text
    : `${text}. Se muestran las primeras ${cells.length.toLocaleString("es-CO")}.`;
}

/** Lo que no dejó reemplazar todo; null si nada lo impidió. */
export function obstacleText({ stopped_at: at, arrays }: Replaced): string | null {
  if (at !== null) {
    return `Se detuvo en ${cellName(at.row, at.column)}: su fórmula quedaría mal escrita.`;
  }
  return arrays === 0
    ? null
    : `${counted(arrays, "celda no se tocó por ser", "celdas no se tocaron por ser")} de una matriz.`;
}

export function replacedText(done: Replaced): string {
  const obstacle = obstacleText(done);
  if (done.count === 0) {
    return obstacle ?? NOTHING;
  }
  const text = `Se reemplazó en ${counted(done.count, "celda", "celdas")}.`;
  return obstacle === null ? text : `${text} ${obstacle}`;
}
