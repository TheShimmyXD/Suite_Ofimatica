// Qué hace cada tecla, como en Excel.
import type { Draft } from "./drafting";
import type { Movement } from "./selection";

export interface Keystroke {
  key: string;
  shiftKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
}

/** Lo que hay que saber de lo que se escribe para entender una tecla. */
export interface Typing {
  mode: Draft["mode"];
  /** Hay una lista abierta. */
  isListing: boolean;
  /** Ahí cabe una referencia. */
  canPoint: boolean;
  /** Se acaba de meter una referencia. */
  isPointing: boolean;
}

export type Action =
  | Movement
  /** Mueve lo que señala la fórmula. */
  | { do: "point"; by: Movement }
  /** Deja lo escrito y después se mueve. */
  | { do: "leave"; by: Movement }
  /** Enter y Tab: mueven, y si se estaba escribiendo, dejan lo escrito. */
  | { do: "advance"; down: number; right: number }
  /** Sube o baja por la lista. */
  | { do: "pick"; by: number }
  /** A la hoja siguiente o a la anterior. */
  | { do: "sheet"; by: 1 | -1 }
  /** Toda la columna o toda la fila de lo señalado. */
  | { do: "widen"; byColumns: boolean }
  /**
   * break: un salto de línea dentro de lo que se escribe. insert: lo marcado en la lista.
   * unlist: cierra la lista. fix: los $. stretch: de una celda señalada a un rango.
   * stay: deja lo escrito sin moverse.
   */
  | { do: "edit" | "erase" | "rewrite" | "cancel" | "break" | "nothing" }
  | { do: "insert" | "unlist" | "fix" | "stretch" | "sum" | "stay" };

// Lo que baja AvPág en la lista: se ven 12.
const LIST_PAGE = 11;

/** null si la tecla no es de la hoja: escribe, o la atiende otro. */
export function actionOf(stroke: Keystroke, typing: Typing | null, page: number): Action | null {
  const { key, ctrlKey, altKey, metaKey } = stroke;
  if (metaKey) {
    return null;
  }
  if (key === "Enter" || key === "Tab") {
    return entering(stroke, typing);
  }
  if (altKey) {
    // En el teclado español el = va con Mayús.
    return key === "=" && !ctrlKey ? { do: "sum" } : null;
  }
  if (ctrlKey && (key === "PageDown" || key === "PageUp")) {
    return { do: "sheet", by: key === "PageDown" ? 1 : -1 };
  }
  const movement = movementOf(stroke, page);
  if (typing !== null) {
    return whileTyping(stroke, typing, movement);
  }
  if (movement !== null || ctrlKey) {
    return movement;
  }
  switch (key) {
    case "F2":
      return { do: "edit" };
    case "Delete":
      return { do: "erase" };
    case "Backspace":
      return { do: "rewrite" };
    default:
      return null;
  }
}

function entering({ key, shiftKey, ctrlKey, altKey }: Keystroke, typing: Typing | null): Action {
  if (key === "Enter" && typing !== null && altKey !== ctrlKey) {
    return { do: altKey ? "break" : "stay" };
  }
  if (ctrlKey || altKey) {
    return { do: "nothing" };
  }
  const by = shiftKey ? -1 : 1;
  if (key === "Enter") {
    return { do: "advance", down: by, right: 0 };
  }
  return typing?.isListing && !shiftKey ? { do: "insert" } : { do: "advance", down: 0, right: by };
}

function whileTyping(stroke: Keystroke, typing: Typing, movement: Movement | null): Action | null {
  const { key, shiftKey, ctrlKey } = stroke;
  const { mode, isListing, canPoint, isPointing } = typing;
  if (isListing && !shiftKey && !ctrlKey) {
    const by = LIST_STEPS[key];
    if (by !== undefined) {
      return { do: "pick", by };
    }
    if (key === "Escape") {
      return { do: "unlist" };
    }
  }
  if (movement !== null) {
    if (isPointing || (mode === "enter" && canPoint)) {
      return { do: "point", by: movement };
    }
    return mode === "enter" ? { do: "leave", by: movement } : null;
  }
  if (isPointing && key === " " && ctrlKey !== shiftKey) {
    return { do: "widen", byColumns: ctrlKey };
  }
  if (ctrlKey) {
    return null;
  }
  switch (key) {
    case "F2":
      return { do: "edit" };
    case "F4":
      return { do: "fix" };
    case "Escape":
      return { do: "cancel" };
    case ":":
      return isPointing ? { do: "stretch" } : null;
    default:
      return null;
  }
}

function movementOf({ key, shiftKey, ctrlKey }: Keystroke, page: number): Movement | null {
  if (key === "Home") {
    return { do: "home", extend: shiftKey, toTop: ctrlKey };
  }
  const step = STEPS[key];
  if (step !== undefined) {
    return { do: ctrlKey ? "jump" : "move", down: step[0], right: step[1], extend: shiftKey };
  }
  if (key === "PageDown" || key === "PageUp") {
    return { do: "move", down: key === "PageDown" ? page : -page, right: 0, extend: shiftKey };
  }
  return null;
}

const STEPS: Record<string, [down: number, right: number] | undefined> = {
  ArrowDown: [1, 0],
  ArrowUp: [-1, 0],
  ArrowRight: [0, 1],
  ArrowLeft: [0, -1],
};
const LIST_STEPS: Record<string, number | undefined> = {
  ArrowDown: 1,
  ArrowUp: -1,
  PageDown: LIST_PAGE,
  PageUp: -LIST_PAGE,
};
