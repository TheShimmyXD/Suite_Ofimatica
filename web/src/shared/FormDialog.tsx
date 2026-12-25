import { useEffect, useRef, type FormEvent, type KeyboardEvent, type ReactNode } from "react";
import "../features/validation/validation.css";
import "./formDialog.css";

interface Props {
  title: string;
  canAccept: boolean;
  /** Lo que dice el botón que acepta. */
  action?: string;
  onAccept: () => void;
  onClose: () => void;
  children: ReactNode;
}

/** Un cuadro con Aceptar y Cancelar. Mientras está, nada más atiende. */
export function FormDialog({ title, canAccept, action, onAccept, onClose, children }: Props) {
  const form = useRef<HTMLFormElement>(null);

  // Al cerrarse, el teclado vuelve a la hoja.
  useEffect(() => {
    const before = document.activeElement;
    form.current?.querySelector<HTMLElement>("[data-first]")?.focus();
    return () => {
      if (before instanceof HTMLElement) {
        before.focus({ preventScroll: true });
      }
    };
  }, []);

  const accept = (event: FormEvent | KeyboardEvent) => {
    event.preventDefault();
    if (canAccept) {
      onAccept();
    }
  };
  const onKeyDown = (event: KeyboardEvent) => {
    // Ninguna tecla llega a la hoja ni a los atajos.
    event.stopPropagation();
    const { key, target } = event;
    // Enter en un botón que no es el de aceptar es pulsarlo.
    const isOther = target instanceof HTMLButtonElement && target.type === "button";
    if (key === "Escape") {
      event.preventDefault();
      onClose();
    } else if (key === "Enter" && !isOther) {
      accept(event);
    }
  };

  return (
    <div className="alert-veil">
      <form
        className="alert-box form-box"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={form}
        onSubmit={accept}
        onKeyDown={onKeyDown}
      >
        <h2>{title}</h2>
        {children}
        <div className="alert-buttons">
          <button type="submit" disabled={!canAccept}>
            {action ?? "Aceptar"}
          </button>
          <button type="button" onClick={onClose}>
            Cancelar
          </button>
        </div>
      </form>
    </div>
  );
}
