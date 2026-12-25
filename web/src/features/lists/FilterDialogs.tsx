import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from "react";
import type { FilterRule, TopItems } from "../../api/lists";
import "../validation/validation.css";
import { KIND_NAMES, KINDS } from "./conditions";
import { ruleOf, type Draft, type DraftLine } from "./filterOptions";

interface Answers {
  onFilter: (rule: FilterRule) => void;
  onClose: () => void;
}

interface FrameProps {
  title: string;
  canAccept: boolean;
  onAccept: () => void;
  onClose: () => void;
  children: ReactNode;
}

/** Un cuadro con Aceptar y Cancelar. Mientras está, nada más atiende. */
function Frame({ title, canAccept, onAccept, onClose, children }: FrameProps) {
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
    const isCancel = event.target instanceof HTMLButtonElement && event.target.type === "button";
    if (event.key === "Escape" || (event.key === "Enter" && isCancel)) {
      event.preventDefault();
      onClose();
    } else if (event.key === "Enter") {
      accept(event);
    }
  };

  return (
    <div className="alert-veil">
      <form
        className="alert-box filter-box"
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
            Aceptar
          </button>
          <button type="button" onClick={onClose}>
            Cancelar
          </button>
        </div>
      </form>
    </div>
  );
}

/** Una o dos condiciones. draft es con lo que se abre. */
export function ConditionsDialog({
  heading,
  draft,
  onFilter,
  onClose,
}: Answers & { heading: string; draft: Draft }) {
  const [now, setNow] = useState(draft);
  const rule = ruleOf(now);
  const change = (place: number, next: Partial<DraftLine>) => {
    const [first, second] = now.lines.map((line, i) => (i === place ? { ...line, ...next } : line));
    setNow({ ...now, lines: [first, second] });
  };
  return (
    <Frame
      title="Autofiltro personalizado"
      canAccept={rule !== null}
      onAccept={() => rule && onFilter(rule)}
      onClose={onClose}
    >
      <p>Mostrar las filas en las cuales:</p>
      <fieldset>
        <legend>{heading}</legend>
        {now.lines.map(({ kind, text }, place) => (
          <div className="filter-line" key={place}>
            <select
              aria-label={`Condición ${place + 1}`}
              value={kind}
              onChange={({ target }) => change(place, { kind: target.value as DraftLine["kind"] })}
            >
              <option value="" />
              {KIND_NAMES.map((name) => (
                <option key={name} value={name}>
                  {KINDS[name].label}
                </option>
              ))}
            </select>
            <input
              type="text"
              aria-label={`Valor ${place + 1}`}
              data-first={place === 0 || undefined}
              spellCheck={false}
              value={text}
              onChange={({ target }) => change(place, { text: target.value })}
            />
            {place === 0 && (
              <div className="filter-join">
                {[true, false].map((needsAll) => (
                  <label key={String(needsAll)}>
                    <input
                      type="radio"
                      name="join"
                      checked={now.needsAll === needsAll}
                      onChange={() => setNow({ ...now, needsAll })}
                    />
                    {needsAll ? "Y" : "O"}
                  </label>
                ))}
              </div>
            )}
          </div>
        ))}
      </fieldset>
      <p className="filter-note">
        Use ? para representar cualquier carácter individual
        <br />
        Use * para representar cualquier serie de caracteres
      </p>
    </Frame>
  );
}

const MOST = 500;
const TEN: TopItems = { count: 10, is_top: true, is_percent: false };

/** Los primeros o los últimos de una columna, por cuántos son o por qué parte del total. */
export function TopDialog({ top, onFilter, onClose }: Answers & { top: TopItems | null }) {
  const [now, setNow] = useState(top ?? TEN);
  const [typed, setTyped] = useState(String(now.count));
  const count = Number(typed);
  const isGood = Number.isInteger(count) && count >= 1 && count <= MOST;
  return (
    <Frame
      title="Autofiltro de las diez mejores"
      canAccept={isGood}
      onAccept={() => onFilter({ top: { ...now, count } })}
      onClose={onClose}
    >
      <fieldset className="filter-top">
        <legend>Mostrar</legend>
        <select
          aria-label="Cuáles"
          value={now.is_top ? "top" : "bottom"}
          onChange={({ target }) => setNow({ ...now, is_top: target.value === "top" })}
        >
          <option value="top">superiores</option>
          <option value="bottom">inferiores</option>
        </select>
        <input
          type="number"
          aria-label="Cuántos"
          data-first
          min={1}
          max={MOST}
          value={typed}
          onChange={({ target }) => setTyped(target.value)}
        />
        <select
          aria-label="De qué"
          value={now.is_percent ? "percent" : "items"}
          onChange={({ target }) => setNow({ ...now, is_percent: target.value === "percent" })}
        >
          <option value="items">Elementos</option>
          <option value="percent">Por ciento</option>
        </select>
      </fieldset>
    </Frame>
  );
}
