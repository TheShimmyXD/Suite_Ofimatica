import { useCallback, useState } from "react";
import type { AlertView } from "../../api/validation";
import type { Answer } from "./answers";

interface Asked {
  alert: AlertView;
  answer: (answer: Answer) => void;
}

/** El aviso a la vista, y cómo mostrar uno y esperar lo que se responde. */
export function useAlert() {
  const [asked, setAsked] = useState<Asked | null>(null);
  const ask = useCallback(
    (alert: AlertView) =>
      new Promise<Answer>((resolve) => {
        const answer = (given: Answer) => {
          setAsked(null);
          resolve(given);
        };
        setAsked({ alert, answer });
      }),
    [],
  );
  return { asked, ask };
}
