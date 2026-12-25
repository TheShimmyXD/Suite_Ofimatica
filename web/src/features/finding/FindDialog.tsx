import { useEffect, useRef, type KeyboardEvent, type MouseEvent } from "react";
import { KEEPS_FOCUS } from "../../shared/focus";
import { useDragged } from "../../shared/useDragged";
import "./finding.css";
import { FoundList } from "./FoundList";
import { tabOf, type Tab } from "./findTabs";
import type { Finding } from "./useFinding";

const TABS: [Tab, string, string][] = [
  ["find", "Buscar", "Ctrl+B"],
  ["replace", "Reemplazar", "Ctrl+L"],
];

/** Un clic fuera de los campos, también al arrastrar, no se lleva el teclado del cuadro. */
const keepField = (event: MouseEvent) => {
  if (!(event.target as HTMLElement).matches("input[type=text], select, option")) {
    event.preventDefault();
  }
};

/** Buscar y reemplazar. No tapa la hoja con un velo: se puede seguir trabajando en ella. */
export function FindDialog({ finding, tab }: { finding: Finding; tab: Tab }) {
  const { asked, report, active, cells, open, close, ask } = finding;
  const { findNext, listAll, goTo, replaceOne, replaceAll } = finding;
  const { shift, handle } = useDragged();
  const what = useRef<HTMLInputElement>(null);
  const isBlank = asked.what === "";

  useEffect(() => {
    what.current?.focus();
    what.current?.select();
  }, [tab]);

  const onKeyDown = (event: KeyboardEvent) => {
    // Ninguna tecla llega a la hoja ni a los atajos del libro.
    event.stopPropagation();
    const { key, ctrlKey, altKey, shiftKey, target } = event;
    const next = ctrlKey && !altKey && !shiftKey ? tabOf(key) : undefined;
    if (next !== undefined) {
      event.preventDefault();
      if (next === tab) {
        what.current?.focus();
        what.current?.select();
      } else {
        void open(next);
      }
    } else if (key === "Escape") {
      event.preventDefault();
      close();
    } else if (key === "Enter" && !(target instanceof HTMLButtonElement)) {
      event.preventDefault();
      if (!isBlank) {
        void findNext(shiftKey);
      }
    }
  };

  const check = (name: "whole" | "match_case", text: string) => (
    <label>
      <input
        type="checkbox"
        checked={asked[name]}
        onChange={({ target }) => ask({ [name]: target.checked })}
      />
      {text}
    </label>
  );

  return (
    <div
      className="alert-box find-box"
      role="dialog"
      aria-label="Buscar y reemplazar"
      style={{ transform: `translate(${shift.x}px, ${shift.y}px)` }}
      onKeyDown={onKeyDown}
      onMouseDown={keepField}
      {...KEEPS_FOCUS}
    >
      <h2 {...handle}>Buscar y reemplazar</h2>
      <div className="find-tabs" role="tablist">
        {TABS.map(([name, text, keys]) => (
          <button
            key={name}
            type="button"
            role="tab"
            aria-selected={tab === name}
            title={`${text} (${keys})`}
            onClick={() => void open(name)}
          >
            {text}
          </button>
        ))}
      </div>
      <div className="find-fields">
        <label>
          Buscar:
          <input
            type="text"
            ref={what}
            value={asked.what}
            onChange={({ target }) => ask({ what: target.value })}
          />
        </label>
        {tab === "replace" && (
          <label>
            Reemplazar con:
            <input
              type="text"
              value={asked.text}
              onChange={({ target }) => ask({ text: target.value })}
            />
          </label>
        )}
        {tab === "find" && (
          <label>
            Buscar en:
            <select
              value={asked.in_values ? "values" : "formulas"}
              onChange={({ target }) => ask({ in_values: target.value === "values" })}
            >
              <option value="formulas">Fórmulas</option>
              <option value="values">Valores</option>
            </select>
          </label>
        )}
      </div>
      <div className="find-options">
        {check("match_case", "Coincidir mayúsculas y minúsculas")}
        {check("whole", "Coincidir con el contenido de toda la celda")}
      </div>
      <p className="find-report" role="status">
        {report}
      </p>
      <div className="alert-buttons">
        {tab === "replace" && (
          <>
            <button type="button" disabled={isBlank} onClick={() => void replaceAll()}>
              Reemplazar todos
            </button>
            <button type="button" disabled={isBlank} onClick={() => void replaceOne()}>
              Reemplazar
            </button>
          </>
        )}
        <button type="button" disabled={isBlank} onClick={() => void listAll()}>
          Buscar todos
        </button>
        <button
          type="button"
          className="find-next"
          disabled={isBlank}
          title="Enter; con Mayús, el anterior"
          onClick={({ shiftKey }: MouseEvent) => void findNext(shiftKey)}
        >
          Buscar siguiente
        </button>
        <button type="button" onClick={close}>
          Cerrar
        </button>
      </div>
      {cells && <FoundList cells={cells} active={active} onGo={goTo} />}
    </div>
  );
}
