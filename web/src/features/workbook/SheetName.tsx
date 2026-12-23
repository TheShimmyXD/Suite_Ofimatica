import { useEffect, useRef, useState } from "react";

interface Props {
  name: string;
  /** false si no se admitió: sigue abierto para corregirlo. */
  onAccept: (name: string) => Promise<boolean>;
  onCancel: () => void;
}

// Medido en Excel, tecleando en la pestaña: lo que pasa de 31 y estos caracteres no entran.
const MOST_LETTERS = 31;
const REFUSED = /[:\\/?*[\]]/g;

/** El nombre de una hoja mientras se escribe en su pestaña. Enter, Tab y un clic afuera lo aceptan. */
export function SheetName({ name, onAccept, onCancel }: Props) {
  const [typed, setTyped] = useState(name);
  const field = useRef<HTMLInputElement>(null);
  // Al quitarse, el campo pierde el teclado: eso no es un clic afuera.
  const isDone = useRef(false);
  useEffect(() => {
    field.current?.focus();
    field.current?.select();
  }, []);

  const accept = async () => {
    if (isDone.current) {
      return;
    }
    isDone.current = true;
    if (!(await onAccept(typed))) {
      isDone.current = false;
      field.current?.focus();
      field.current?.select();
    }
  };

  return (
    <input
      ref={field}
      className="sheet-name"
      aria-label={`Nombre de la hoja ${name}`}
      maxLength={MOST_LETTERS}
      size={Math.max(typed.length, 3)}
      spellCheck={false}
      value={typed}
      onMouseDown={(event) => event.stopPropagation()}
      onBlur={() => void accept()}
      onChange={(event) => setTyped(event.target.value.replace(REFUSED, ""))}
      onKeyDown={(event) => {
        // Las teclas son del nombre: ni la hoja ni los atajos de la ventana las reciben.
        event.stopPropagation();
        if (event.key === "Enter" || event.key === "Tab") {
          event.preventDefault();
          void accept();
        } else if (event.key === "Escape") {
          isDone.current = true;
          onCancel();
        }
      }}
    />
  );
}
