import { useEffect, useRef, type KeyboardEvent } from "react";
import type { FoundCell } from "../../api/finding";
import type { Spot } from "../../api/types";
import { columnLetters } from "../../shared/references";

interface Props {
  cells: FoundCell[];
  active: Spot;
  onGo: (cell: Spot) => void;
}

/** Todas las encontradas. Un clic o las flechas llevan a cada una. */
export function FoundList({ cells, active, onGo }: Props) {
  const list = useRef<HTMLDivElement>(null);
  const at = cells.findIndex(({ row, column }) => row === active.row && column === active.column);

  // Al salir la lista, las flechas ya son de ella.
  useEffect(() => list.current?.focus(), [cells]);
  useEffect(() => {
    list.current?.children[at]?.scrollIntoView?.({ block: "nearest" });
  }, [at, cells]);

  const onKeyDown = (event: KeyboardEvent) => {
    const last = cells.length - 1;
    const next = {
      ArrowDown: Math.min(at + 1, last),
      ArrowUp: Math.max(at - 1, 0),
      Home: 0,
      End: last,
    }[event.key];
    if (next !== undefined) {
      event.preventDefault();
      onGo(cells[next]);
    }
  };

  return (
    <div className="found">
      <div className="found-row found-heads" aria-hidden>
        <span>Nombre</span>
        <span>Celda</span>
        <span>Valor</span>
        <span>Fórmula</span>
      </div>
      <div
        className="found-cells"
        role="listbox"
        aria-label="Celdas encontradas"
        tabIndex={0}
        ref={list}
        onKeyDown={onKeyDown}
      >
        {cells.map((cell, place) => (
          <div
            key={`${cell.row}:${cell.column}`}
            className="found-row"
            role="option"
            aria-selected={place === at}
            onClick={() => {
              list.current?.focus();
              onGo(cell);
            }}
          >
            <span>{cell.name}</span>
            <span>{`$${columnLetters(cell.column)}$${cell.row}`}</span>
            <span title={cell.value}>{cell.value}</span>
            <span title={cell.formula ?? undefined}>{cell.formula}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
