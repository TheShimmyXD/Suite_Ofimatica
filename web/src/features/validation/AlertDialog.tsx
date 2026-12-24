import { useEffect, useRef, type KeyboardEvent } from "react";
import type { AlertView } from "../../api/validation";
import { BUTTONS, pressIn, type Answer } from "./answers";
import "./validation.css";

interface Props {
  alert: AlertView;
  onAnswer: (answer: Answer) => void;
}

/** El aviso de un valor que no cumple la regla de su celda. Hasta responder, nada más atiende. */
export function AlertDialog({ alert, onAnswer }: Props) {
  const row = useRef<HTMLDivElement>(null);
  const { list, first } = BUTTONS[alert.severity];
  const buttons = () => [...(row.current?.querySelectorAll("button") ?? [])];

  // Al cerrarse, el teclado vuelve a donde se escribía.
  useEffect(() => {
    const before = document.activeElement;
    buttons()[first]?.focus();
    return () => {
      if (before instanceof HTMLElement) {
        before.focus({ preventScroll: true });
      }
    };
  }, [first]);

  const onKeyDown = (event: KeyboardEvent) => {
    // Ninguna tecla llega a la hoja ni a los atajos.
    event.stopPropagation();
    const at = buttons().findIndex((button) => button === document.activeElement);
    const done = pressIn(list, at, event);
    if (done === null) {
      return;
    }
    event.preventDefault();
    if ("answer" in done) {
      onAnswer(done.answer);
    } else {
      buttons()[done.focus]?.focus();
    }
  };

  return (
    // Un clic afuera no quita el teclado a los botones.
    <div className="alert-veil" onMouseDown={(event) => event.preventDefault()}>
      <div
        className={`alert-box ${alert.severity}`}
        role="alertdialog"
        aria-modal="true"
        aria-label={alert.title}
        onKeyDown={onKeyDown}
      >
        <h2>{alert.title}</h2>
        <p>{alert.text}</p>
        <div className="alert-buttons" ref={row}>
          {list.map(({ label, answer }) => (
            <button key={label} type="button" onClick={() => onAnswer(answer)}>
              {label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
