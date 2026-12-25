import { useState } from "react";
import type { ListView, SortKey } from "../../api/lists";
import { FormDialog } from "../../shared/FormDialog";
import "./sorting.css";
import {
  columnNames,
  keysOf,
  movedLevel,
  newLevel,
  orderNames,
  withLevel,
  withoutLevel,
  type Level,
} from "./sortLevels";
import type { Lists } from "./useLists";

/** Lo que se pregunta para ordenar, si hay algo que preguntar. */
export function SortQuestions({ lists }: { lists: Lists }) {
  const { doubt, sorting, answer, sort, close } = lists;
  if (doubt !== null) {
    return <SortDoubt onAnswer={(widens) => answer(doubt, widens)} onClose={close} />;
  }
  return sorting && <SortDialog list={sorting} onSort={sort} onClose={close} />;
}

interface DoubtProps {
  onAnswer: (widens: boolean) => void;
  onClose: () => void;
}

/** Se eligió una columna de una lista más ancha: si se ordena entera o solo lo elegido. */
export function SortDoubt({ onAnswer, onClose }: DoubtProps) {
  const [widens, setWidens] = useState(true);
  return (
    <FormDialog
      title="Advertencia antes de ordenar"
      canAccept
      action="Ordenar"
      onAccept={() => onAnswer(widens)}
      onClose={onClose}
    >
      <p>
        Hay datos junto a su selección. Estos datos no se ordenarán, ya que no se han seleccionado.
      </p>
      <fieldset className="sort-doubt">
        <legend>¿Qué desea hacer?</legend>
        {[true, false].map((option) => (
          <label key={String(option)}>
            <input
              type="radio"
              name="widens"
              data-first={option || undefined}
              checked={widens === option}
              onChange={() => setWidens(option)}
            />
            {option ? "Ampliar la selección" : "Continuar con la selección actual"}
          </label>
        ))}
      </fieldset>
    </FormDialog>
  );
}

interface SortProps {
  list: ListView;
  onSort: (list: Pick<ListView, "area" | "has_heading">, keys: SortKey[], exact: boolean) => void;
  onClose: () => void;
}

/** Ordenar por varias columnas. */
export function SortDialog({ list, onSort, onClose }: SortProps) {
  const [levels, setLevels] = useState<Level[]>(() => [newLevel([])]);
  const [aimed, setAimed] = useState(0);
  const [hasHeading, setHasHeading] = useState(list.has_heading);
  const [exact, setExact] = useState(false);
  const keys = keysOf(levels);
  const names = columnNames(list, hasHeading);

  /** Deja esos niveles, con uno de ellos elegido. */
  const put = (next: Level[], at: number) => {
    setLevels(next);
    setAimed(Math.max(Math.min(at, next.length - 1), 0));
  };
  const change = (at: number, next: Partial<Level>) =>
    put(
      levels.map((level, place) => (place === at ? { ...level, ...next } : level)),
      at,
    );
  const move = (by: 1 | -1) => put(movedLevel(levels, aimed, by), aimed + by);
  const isEmpty = levels.length === 0;

  return (
    <FormDialog
      title="Ordenar"
      canAccept={keys !== null}
      onAccept={() => keys && onSort({ area: list.area, has_heading: hasHeading }, keys, exact)}
      onClose={onClose}
    >
      <div className="sort-tools">
        <button
          type="button"
          onClick={() => put(withLevel(levels, aimed, newLevel([])), aimed + 1)}
        >
          Agregar nivel
        </button>
        <button
          type="button"
          disabled={isEmpty}
          onClick={() => put(withoutLevel(levels, aimed), aimed)}
        >
          Eliminar nivel
        </button>
        <button
          type="button"
          disabled={isEmpty}
          onClick={() => put(withLevel(levels, aimed, levels[aimed]), aimed + 1)}
        >
          Copiar nivel
        </button>
        <button type="button" disabled={aimed === 0} aria-label="Subir" onClick={() => move(-1)}>
          <span className="sort-up" />
        </button>
        <button
          type="button"
          disabled={aimed >= levels.length - 1}
          aria-label="Bajar"
          onClick={() => move(1)}
        >
          <span className="sort-down" />
        </button>
      </div>
      <div className="sort-levels" role="list" aria-label="Niveles">
        {levels.map(({ id, column, descends }, at) => {
          const [up, down] = orderNames(list, column);
          return (
            <div
              key={id}
              className="sort-level"
              role="listitem"
              aria-current={at === aimed}
              onFocus={() => setAimed(at)}
              onMouseDown={() => setAimed(at)}
            >
              <span>{at === 0 ? "Ordenar por" : "Luego por"}</span>
              <select
                aria-label={`Columna del nivel ${at + 1}`}
                data-first={at === 0 || undefined}
                value={column ?? ""}
                onChange={({ target }) => change(at, { column: Number(target.value) })}
              >
                <option value="" disabled />
                {names.map(({ column: index, name }) => (
                  <option key={index} value={index}>
                    {name}
                  </option>
                ))}
              </select>
              <select
                aria-label={`Orden del nivel ${at + 1}`}
                value={descends ? "down" : "up"}
                onChange={({ target }) => change(at, { descends: target.value === "down" })}
              >
                <option value="up">{up}</option>
                <option value="down">{down}</option>
              </select>
            </div>
          );
        })}
      </div>
      <div className="sort-options">
        <label>
          <input
            type="checkbox"
            checked={hasHeading}
            onChange={({ target }) => setHasHeading(target.checked)}
          />
          Mis datos tienen encabezados
        </label>
        <label>
          <input
            type="checkbox"
            checked={exact}
            onChange={({ target }) => setExact(target.checked)}
          />
          Distinguir mayúsculas de minúsculas
        </label>
      </div>
    </FormDialog>
  );
}
