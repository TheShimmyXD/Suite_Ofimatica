import { useEffect, useLayoutEffect, useRef, type CSSProperties } from "react";
import "./formulaHelper.css";
import type { Hint } from "./argumentHint";
import type { Choice } from "./suggesting";
import type { CellEditing } from "./useCellEditing";

const GAP = 4;
const KINDS: Record<Choice["kind"], { mark: string; name: string }> = {
  function: { mark: "fx", name: "Función" },
  name: { mark: "N", name: "Nombre" },
  table: { mark: "T", name: "Tabla" },
  column: { mark: "C", name: "Columna" },
  part: { mark: "#", name: "Parte de la tabla" },
};

/** Lo que ayuda a escribir una fórmula, junto a donde se escribe: los argumentos y la lista. */
export function FormulaHelper({ editing }: { editing: CellEditing }) {
  const { list, hint } = editing.helps;
  return list === null && hint === null ? null : <Panel editing={editing} />;
}

function Panel({ editing }: { editing: CellEditing }) {
  const box = useRef<HTMLDivElement>(null);
  const { list, hint } = editing.helps;
  const picked = editing.draft?.picked ?? 0;

  // El editor se mueve con la hoja, sin avisar a React: se sigue en cada cuadro.
  useLayoutEffect(() => {
    let pending = 0;
    const follow = () => {
      if (box.current !== null) {
        placeBeside(box.current, document.activeElement);
      }
      pending = requestAnimationFrame(follow);
    };
    follow();
    return () => cancelAnimationFrame(pending);
  }, []);

  return (
    <div className="helper" ref={box} onMouseDown={(event) => event.preventDefault()}>
      {hint && <Arguments hint={hint} />}
      {list && (
        <ChoiceList
          choices={list.choices}
          picked={picked}
          onPick={editing.pick}
          onInsert={editing.insert}
        />
      )}
    </div>
  );
}

/** Debajo de donde se escribe; si no cabe, encima. */
function placeBeside(box: HTMLElement, field: Element | null): void {
  if (!(field instanceof HTMLTextAreaElement)) {
    return;
  }
  const { left, top, bottom } = field.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = box;
  const below = bottom + GAP;
  const above = top - GAP - height;
  const next: CSSProperties = {
    left: `${Math.max(Math.min(left, window.innerWidth - width - GAP), 0)}px`,
    top: `${below + height > window.innerHeight && above >= 0 ? above : below}px`,
  };
  if (box.style.left !== next.left || box.style.top !== next.top) {
    Object.assign(box.style, next);
  }
}

function Arguments({ hint: { name, forms } }: { hint: Hint }) {
  return (
    <div className="helper-hint" role="tooltip">
      {forms.map(({ parts, at }, row) => (
        <div key={row}>
          {name}(
          {parts.map((part, i) => (
            <span key={i}>
              {i > 0 && "; "}
              {i === at ? <b>{part}</b> : part}
            </span>
          ))}
          )
        </div>
      ))}
    </div>
  );
}

interface ListProps {
  choices: Choice[];
  picked: number;
  onPick: (index: number) => void;
  onInsert: (index: number) => void;
}

/** Como en Excel, un clic marca y el doble clic escribe. */
function ChoiceList({ choices, picked, onPick, onInsert }: ListProps) {
  const chosen = useRef<HTMLDivElement>(null);
  useEffect(() => chosen.current?.scrollIntoView?.({ block: "nearest" }), [picked, choices]);
  return (
    <div className="helper-list" role="listbox" aria-label="Lo que se puede escribir">
      {choices.map(({ label, kind, uncalculated }, i) => (
        <div
          key={`${kind}:${label}`}
          ref={i === picked ? chosen : undefined}
          role="option"
          aria-label={label}
          aria-selected={i === picked}
          title={KINDS[kind].name}
          onClick={() => onPick(i)}
          onDoubleClick={() => onInsert(i)}
        >
          <span className="helper-kind" aria-hidden="true">
            {KINDS[kind].mark}
          </span>
          <span>{label}</span>
          {uncalculated && <span className="helper-aside">la calcula Excel</span>}
        </div>
      ))}
    </div>
  );
}
