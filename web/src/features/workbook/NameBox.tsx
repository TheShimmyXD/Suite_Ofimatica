import { useRef, useState } from "react";
import { cellName } from "../../shared/references";
import type { CellEditing } from "./useCellEditing";

/** La celda activa. Al escribir otra, un rango o un nombre, Enter lleva hasta allá. */
export function NameBox({ editing }: { editing: CellEditing }) {
  const { active, goTo, focusSheet } = editing;
  // Lo que se escribe; null si solo muestra dónde se está.
  const [typed, setTyped] = useState<string | null>(null);
  const field = useRef<HTMLInputElement>(null);

  const go = async () => {
    // Si no lleva a nada, queda lo escrito para corregirlo.
    if (typed === null || typed.trim() === "" || (await goTo(typed))) {
      setTyped(null);
      focusSheet();
    } else {
      field.current?.select();
    }
  };

  return (
    <input
      ref={field}
      className="cell-name"
      aria-label="Cuadro de nombres"
      title="Escribe una celda, un rango o un nombre y oprime Enter"
      spellCheck={false}
      value={typed ?? cellName(active.row, active.column)}
      onFocus={(event) => event.currentTarget.select()}
      // El primer clic elige todo: sin esto, al soltar el botón queda solo el cursor.
      onMouseDown={(event) => {
        if (document.activeElement !== event.currentTarget) {
          event.preventDefault();
          event.currentTarget.focus();
        }
      }}
      onBlur={() => setTyped(null)}
      onChange={(event) => setTyped(event.target.value)}
      onKeyDown={(event) => {
        if (event.ctrlKey && event.key.toLowerCase() === "s") {
          return;
        }
        // Lo demás es de lo que se escribe aquí: Ctrl+Z no deshace en la hoja.
        event.stopPropagation();
        if (event.key === "Enter") {
          event.preventDefault();
          void go();
        } else if (event.key === "Escape") {
          setTyped(null);
          focusSheet();
        }
      }}
    />
  );
}
