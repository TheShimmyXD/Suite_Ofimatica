// Los botones de cada aviso y lo que hace cada tecla en él, como en Excel. Sin React.
// Medido en Excel: "teclas" de tests/fixtures/excel_validation.json.
import type { AlertView } from "../../api/validation";

/** retry: seguir corrigiendo. accept: escribirlo igual. cancel: dejar lo que había. */
export type Answer = "retry" | "accept" | "cancel";

export interface AnswerButton {
  label: string;
  answer: Answer;
  /** La letra que lo oprime. */
  letter?: string;
}

interface Buttons {
  list: AnswerButton[];
  /** El que trae el teclado al abrirse. */
  first: number;
}

const CANCEL: AnswerButton = { label: "Cancelar", answer: "cancel" };

export const BUTTONS: Record<AlertView["severity"], Buttons> = {
  stop: { list: [{ label: "Reintentar", answer: "retry", letter: "r" }, CANCEL], first: 0 },
  warning: {
    list: [
      { label: "Sí", answer: "accept", letter: "s" },
      { label: "No", answer: "retry", letter: "n" },
      CANCEL,
    ],
    first: 1,
  },
  information: { list: [{ label: "Aceptar", answer: "accept" }, CANCEL], first: 0 },
  notice: { list: [{ label: "Aceptar", answer: "cancel" }], first: 0 },
};

const STEPS: Record<string, number | undefined> = {
  ArrowRight: 1,
  ArrowDown: 1,
  ArrowLeft: -1,
  ArrowUp: -1,
};

/** Lo que responde esa tecla, o a qué botón lleva desde at. null si no hace nada. */
export function pressIn(
  buttons: AnswerButton[],
  at: number,
  { key, shiftKey }: { key: string; shiftKey: boolean },
): { answer: Answer } | { focus: number } | null {
  if (key === "Escape") {
    return { answer: "cancel" };
  }
  if (key === "Enter") {
    // Si lo atendiera el navegador, el salto de línea caería en la celda, que recibe el teclado.
    return at < 0 ? null : { answer: buttons[at].answer };
  }
  const step = key === "Tab" ? (shiftKey ? -1 : 1) : STEPS[key];
  if (step !== undefined) {
    return { focus: (at + step + buttons.length) % buttons.length };
  }
  const pressed = buttons.find(({ letter }) => letter === key.toLowerCase());
  return pressed ? { answer: pressed.answer } : null;
}
