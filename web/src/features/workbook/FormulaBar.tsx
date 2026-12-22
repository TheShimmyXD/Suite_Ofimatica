import { useEffect, useRef } from "react";
import { cellName } from "../../shared/references";
import type { CellEditing } from "./useCellEditing";

/** El nombre de la celda activa y lo que tiene escrito, que aquí también se edita. */
export function FormulaBar({ editing }: { editing: CellEditing }) {
  const field = useRef<HTMLTextAreaElement>(null);
  const { active, draft, text, note } = editing;

  // Si lo escrito aquí no se admitió, el cursor vuelve aquí.
  const inBar = draft?.place === "bar";
  useEffect(() => {
    if (inBar) {
      field.current?.focus();
    }
  }, [inBar]);

  return (
    <div className="formula-bar">
      <output className="cell-name" aria-label="Celda activa">
        {cellName(active.row, active.column)}
      </output>
      <textarea
        ref={field}
        aria-label="Barra de fórmulas"
        rows={1}
        spellCheck={false}
        value={text}
        onFocus={() => void editing.begin("bar")}
        // Se ve una línea entera: al seguir el cursor, el navegador la deja a medias.
        onScroll={({ currentTarget: seen }) => {
          const height = seen.clientHeight || 1;
          seen.scrollTop = Math.round(seen.scrollTop / height) * height;
        }}
        onChange={(event) => editing.type(event.target.value, "bar")}
        onKeyDown={(event) => {
          if (!event.nativeEvent.isComposing && editing.press(event, 1)) {
            event.preventDefault();
          }
        }}
      />
      {note !== null && (
        <span className="note" title={note}>
          {note}
        </span>
      )}
    </div>
  );
}
