import { useEffect, useEffectEvent, useLayoutEffect, useRef, type RefObject } from "react";
import type { CellRule } from "../../api/validation";
import { arrowPlace, boxPlace, type Around } from "./placing";
import type { SheetChoices } from "./useChoices";
import "./validation.css";

interface Props {
  rule: CellRule;
  choices: SheetChoices;
  /** Dónde está la celda ahora mismo; null si no se ve. */
  aroundNow: () => Around | null;
}

// Medido en Excel: el mensaje sale desde la mitad de la celda, 5 píxeles debajo.
const PROMPT_GAP = 5;

/** Lo que acompaña a la celda elegida: la flecha de su lista, la lista y su mensaje. */
export function CellRuleLayer({ rule, choices, aroundNow }: Props) {
  const arrow = useRef<HTMLButtonElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const prompt = useRef<HTMLDivElement>(null);
  const { hasList, items, picked, note } = choices;

  // La hoja se desplaza sin avisar a React: se sigue a la celda en cada cuadro.
  const settle = useEffectEvent(() => {
    const around = aroundNow();
    const width = around?.cell.width ?? 0;
    put(arrow, around && arrowPlace(around));
    if (list.current !== null) {
      list.current.style.minWidth = `${width}px`;
    }
    put(list, around && boxPlace(around, sizeOf(list), { shift: 0, gap: 0 }));
    put(prompt, around && boxPlace(around, sizeOf(prompt), { shift: width / 2, gap: PROMPT_GAP }));
  });
  useLayoutEffect(() => {
    let pending = 0;
    const follow = () => {
      settle();
      pending = requestAnimationFrame(follow);
    };
    follow();
    return () => cancelAnimationFrame(pending);
  }, []);

  const hasPrompt = rule.title !== "" || rule.text !== "";
  return (
    <>
      {hasPrompt && (
        <div className="cell-prompt" role="note" ref={prompt}>
          {rule.title && <b>{rule.title}</b>}
          {rule.text && <p>{rule.text}</p>}
        </div>
      )}
      {hasList && (
        <button
          className="cell-arrow"
          type="button"
          tabIndex={-1}
          aria-label="Elegir de la lista"
          ref={arrow}
          // El teclado se queda en la hoja.
          onMouseDown={(event) => event.preventDefault()}
          onClick={() => void choices.toggle()}
        >
          <svg viewBox="0 0 10 6" aria-hidden="true">
            <path d="M1 1l4 4 4-4" />
          </svg>
        </button>
      )}
      {(items.length > 0 || note !== null) && (
        <div className="cell-list" ref={list} onMouseDown={(event) => event.preventDefault()}>
          {note !== null && <p>{note}</p>}
          {items.length > 0 && <Items items={items} picked={picked} onChoose={choices.choose} />}
        </div>
      )}
    </>
  );
}

interface ItemsProps {
  items: string[];
  picked: number;
  onChoose: (item: string) => void;
}

function Items({ items, picked, onChoose }: ItemsProps) {
  const marked = useRef<HTMLDivElement>(null);
  useEffect(() => marked.current?.scrollIntoView?.({ block: "nearest" }), [picked, items]);
  return (
    <div role="listbox" aria-label="Lista de la celda">
      {items.map((item, i) => (
        <div
          key={item}
          ref={i === picked ? marked : undefined}
          role="option"
          aria-selected={i === picked}
          onClick={() => onChoose(item)}
        >
          {item}
        </div>
      ))}
    </div>
  );
}

const sizeOf = ({ current }: RefObject<HTMLElement | null>) => ({
  width: current?.offsetWidth ?? 0,
  height: current?.offsetHeight ?? 0,
});

/** place es null si la celda no se ve: entonces tampoco lo que la acompaña. */
function put(
  { current }: RefObject<HTMLElement | null>,
  place: { left: number; top: number; width?: number; height?: number } | null,
): void {
  if (current === null) {
    return;
  }
  current.style.visibility = place === null ? "hidden" : "visible";
  for (const [name, value] of Object.entries(place ?? {})) {
    const next = `${Math.round(value)}px`;
    if (current.style.getPropertyValue(name) !== next) {
      current.style.setProperty(name, next);
    }
  }
}
