import { useId, useRef, useState, type KeyboardEvent } from "react";
import type { ValueList } from "./useValueList";

interface Props {
  list: ValueList;
  /** Cuántos renglones se ven. */
  page: number;
}

// En píxeles, el de lists.css.
const ROW = 20;

const CHECKED = { all: true, some: "mixed", none: false } as const;

/** Los valores para marcar. Pueden ser 10 000: solo se pintan los renglones que se ven. */
export function ValueTree({ list, page }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const id = useId();
  const [top, setTop] = useState(0);
  const [aimed, setAimed] = useState(0);
  const { count } = list;
  // Al buscar o al cerrar un año quedan menos renglones.
  const active = Math.min(aimed, count - 1);
  const first = Math.max(Math.min(Math.floor(top / ROW), count - page), 0);
  const last = Math.min(first + page + 1, count);

  const aim = (index: number) => {
    const next = Math.max(Math.min(index, count - 1), 0);
    setAimed(next);
    if (box.current !== null) {
      const { scrollTop } = box.current;
      const lowest = (next + 1 - page) * ROW;
      box.current.scrollTop = Math.min(Math.max(scrollTop, lowest), next * ROW);
    }
  };

  /** Lo que hace una tecla; false si no es de la lista. */
  const press = (key: string): boolean => {
    const { isOpen, depth } = list.rowAt(active);
    const moves: Record<string, number> = {
      ArrowDown: active + 1,
      ArrowUp: active - 1,
      PageDown: active + page - 1,
      PageUp: active - page + 1,
      Home: 0,
      End: count - 1,
    };
    // Desde el primer renglón se vuelve al cuadro "Buscar".
    if (key in moves && !(key === "ArrowUp" && active === 0)) {
      aim(moves[key]);
    } else if (key === " ") {
      list.toggle(active);
    } else if (key === "ArrowRight" && isOpen !== null) {
      if (isOpen) {
        aim(active + 1);
      } else {
        list.unfold(active, true);
      }
    } else if (key === "ArrowLeft" && isOpen) {
      list.unfold(active, false);
    } else if (key === "ArrowLeft" && depth > 0) {
      aim(list.parentOf(active));
    } else {
      return false;
    }
    return true;
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (count > 0 && press(event.key)) {
      event.preventDefault();
      event.stopPropagation();
    }
  };

  const height = page * ROW;
  if (count === 0) {
    return (
      <p className="value-tree" style={{ height }}>
        Sin coincidencias
      </p>
    );
  }
  return (
    <div
      className="value-tree"
      style={{ height }}
      role="tree"
      aria-label="Valores"
      aria-activedescendant={`${id}${active}`}
      tabIndex={0}
      ref={box}
      onKeyDown={onKeyDown}
      onScroll={({ currentTarget }) => setTop(currentTarget.scrollTop)}
    >
      <div style={{ height: count * ROW }}>
        {Array.from({ length: last - first }, (_, i) => first + i).map((index) => {
          const { key, label, depth, mark, isOpen } = list.rowAt(index);
          return (
            <div
              key={key}
              id={`${id}${index}`}
              className={index === active ? "value-row active" : "value-row"}
              role="treeitem"
              aria-level={depth + 1}
              aria-checked={CHECKED[mark]}
              aria-expanded={isOpen ?? undefined}
              style={{ top: index * ROW, paddingLeft: 4 + depth * 16 }}
              onClick={() => {
                setAimed(index);
                list.toggle(index);
              }}
            >
              <span
                className={
                  isOpen === null ? "value-fold" : `value-fold ${isOpen ? "open" : "shut"}`
                }
                onClick={(event) => {
                  if (isOpen !== null) {
                    event.stopPropagation();
                    setAimed(index);
                    list.unfold(index, !isOpen);
                  }
                }}
              />
              <span className={`value-mark ${mark}`} />
              <span className="value-text">{label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
