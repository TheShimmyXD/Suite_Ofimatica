import { useEffect, useRef } from "react";
import { NameBox } from "./NameBox";
import type { CellEditing } from "./useCellEditing";

/** El nombre de la celda activa y lo que tiene escrito, que aquí también se edita. */
export function FormulaBar({ editing }: { editing: CellEditing }) {
  const field = useRef<HTMLTextAreaElement>(null);
  const { draft, text, note } = editing;

  // El cursor vuelve aquí si lo escrito no se admitió, o si la fórmula sigue en otra hoja.
  const inBar = draft?.place === "bar";
  useEffect(() => {
    if (inBar) {
      field.current?.focus();
    }
  }, [inBar]);

  return (
    <div className="formula-bar">
      <NameBox editing={editing} />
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
        onChange={({ target: { value, selectionStart: start, selectionEnd: end } }) =>
          editing.type(value, "bar", { start, end })
        }
        onSelect={editing.followCaret}
        onPointerDown={editing.correct}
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
