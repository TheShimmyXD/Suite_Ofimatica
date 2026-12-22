// Qué hace cada tecla, como en Excel.
import type { Draft } from "./useCellEditing";

export interface Keystroke {
  key: string;
  shiftKey: boolean;
  ctrlKey: boolean;
  altKey: boolean;
  metaKey: boolean;
}

export type Action =
  /** extend lleva el rango en vez de mover la celda activa. */
  | { do: "move"; down: number; right: number; extend: boolean }
  /** Ctrl con una flecha: hasta el borde de los datos. */
  | { do: "jump"; down: number; right: number; extend: boolean }
  /** Enter y Tab: mueven, y si se estaba escribiendo, dejan lo escrito. */
  | { do: "advance"; down: number; right: number }
  | { do: "home"; extend: boolean; toTop: boolean }
  /** break: un salto de línea dentro de lo que se escribe. */
  | { do: "edit" | "erase" | "rewrite" | "cancel" | "break" | "nothing" };

/** null si la tecla no es de la hoja: escribe, o la atiende otro. */
export function actionOf(stroke: Keystroke, draft: Draft | null, page: number): Action | null {
  const { key, shiftKey, ctrlKey, altKey, metaKey } = stroke;
  if (metaKey) {
    return null;
  }
  if (key === "Enter" || key === "Tab") {
    if (key === "Enter" && altKey && !ctrlKey && draft !== null) {
      return { do: "break" };
    }
    if (ctrlKey || altKey) {
      return { do: "nothing" };
    }
    const by = shiftKey ? -1 : 1;
    return key === "Enter"
      ? { do: "advance", down: by, right: 0 }
      : { do: "advance", down: 0, right: by };
  }
  if (altKey) {
    return null;
  }
  if (key === "Home" && draft === null) {
    return { do: "home", extend: shiftKey, toTop: ctrlKey };
  }
  const step = STEPS[key];
  if (ctrlKey) {
    return step && draft === null
      ? { do: "jump", down: step[0], right: step[1], extend: shiftKey }
      : null;
  }
  if (key === "F2") {
    return { do: "edit" };
  }
  if (draft !== null) {
    if (key === "Escape") {
      return { do: "cancel" };
    }
    // Al escribir encima, una flecha deja lo escrito y sigue; en una fórmula mueve el cursor.
    const leaves = draft.mode === "enter" && !draft.text.startsWith("=");
    return leaves && step ? { do: "advance", down: step[0], right: step[1] } : null;
  }
  if (step) {
    return { do: "move", down: step[0], right: step[1], extend: shiftKey };
  }
  switch (key) {
    case "PageDown":
      return { do: "move", down: page, right: 0, extend: shiftKey };
    case "PageUp":
      return { do: "move", down: -page, right: 0, extend: shiftKey };
    case "Delete":
      return { do: "erase" };
    case "Backspace":
      return { do: "rewrite" };
    default:
      return null;
  }
}

const STEPS: Record<string, [down: number, right: number] | undefined> = {
  ArrowDown: [1, 0],
  ArrowUp: [-1, 0],
  ArrowRight: [0, 1],
  ArrowLeft: [0, -1],
};
