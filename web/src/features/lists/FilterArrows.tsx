import { useEffectEvent, useLayoutEffect, useRef, useState } from "react";
import type { FilterRule } from "../../api/lists";
import { columnLetters } from "../../shared/references";
import type { View } from "../workbook/panes";
import { arrowsIn, type ArrowSpot } from "./arrowPlaces";
import { ConditionsDialog, TopDialog } from "./FilterDialogs";
import { FilterMenu } from "./FilterMenu";
import type { Pick } from "./filterOptions";
import "./lists.css";
import type { Lists } from "./useLists";

interface Props {
  lists: Lists;
  /** Lo que se ve de la hoja ahora mismo. */
  viewNow: () => View | null;
  /** Lo que se lee en una celda. */
  textAt: (row: number, column: number) => string;
}

const keyOf = ({ area, column }: Place) => `${area.top},${area.left},${column}`;
type Place = { area: ArrowSpot["area"]; column: number };

/** Las flechas de los filtros de la hoja y lo que despliega la que se abrió. */
export function FilterArrows({ lists, viewNow, textAt }: Props) {
  const { filters, arrow: opened } = lists;
  const [spots, setSpots] = useState<ArrowSpot[]>([]);
  const buttons = useRef(new Map<string, HTMLButtonElement>());

  // La hoja se desplaza sin avisar a React: se miran en cada cuadro y se pintan si cambiaron.
  const last = useRef("");
  const settle = useEffectEvent(() => {
    const view = viewNow();
    const next = view === null ? [] : arrowsIn(view, filters);
    const now = JSON.stringify(next);
    if (now !== last.current) {
      last.current = now;
      setSpots(next);
    }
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

  const headingOf = ({ area, column }: Place) =>
    textAt(area.top, column) || `(Columna ${columnLetters(column)})`;
  return (
    <>
      {spots.map((spot) => {
        const key = keyOf(spot);
        const { isFiltering, left, top, size } = spot;
        const heading = headingOf(spot);
        const isOpen = opened !== null && keyOf(opened) === key;
        return (
          <button
            key={key}
            className={isFiltering ? "filter-arrow filtering" : "filter-arrow"}
            type="button"
            tabIndex={-1}
            aria-label={`Filtro de ${heading}`}
            aria-haspopup="dialog"
            aria-expanded={isOpen}
            // Desplegada no lo lleva: taparía el menú.
            title={
              isOpen ? undefined : `${heading}: ${isFiltering ? "con filtro" : "(Mostrar todo)"}`
            }
            style={{ left, top, width: size, height: size }}
            ref={(button) => {
              if (button !== null) {
                buttons.current.set(key, button);
              }
              return () => void buttons.current.delete(key);
            }}
            // El teclado se queda en la hoja.
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => void lists.toggleArrow(spot.area, spot.column)}
          >
            <svg viewBox="0 0 12 12" aria-hidden="true">
              <path
                d={isFiltering ? "M1.500 2h9L7 6.500V10l-2 1V6.500z" : "M2.500 4.500h7L6 8.500z"}
              />
            </svg>
          </button>
        );
      })}
      {opened && (
        <OpenedArrow
          // Otra flecha empieza de cero.
          key={keyOf(opened)}
          lists={lists}
          opened={opened}
          heading={headingOf(opened)}
          arrowNow={() => buttons.current.get(keyOf(opened))?.getBoundingClientRect() ?? null}
        />
      )}
    </>
  );
}

interface OpenedProps {
  lists: Lists;
  opened: NonNullable<Lists["arrow"]>;
  heading: string;
  arrowNow: () => DOMRect | null;
}

/** El menú de una flecha y, después, el cuadro de la opción que se eligió. */
function OpenedArrow({ lists, opened, heading, arrowNow }: OpenedProps) {
  const [asked, setAsked] = useState<Pick | null>(null);
  const { view } = opened;
  const answers = {
    onFilter: (rule: FilterRule) => lists.filterBy(opened, rule),
    onClose: lists.close,
  };
  if (asked !== null && "ask" in asked) {
    return asked.ask === "top" ? (
      <TopDialog {...answers} top={view.rule?.top ?? null} />
    ) : (
      <ConditionsDialog {...answers} heading={heading} draft={asked.draft} />
    );
  }
  return (
    <FilterMenu
      {...answers}
      view={view}
      heading={heading}
      arrowNow={arrowNow}
      onSort={(descends) => lists.sortArrow(opened, descends)}
      onAsk={setAsked}
    />
  );
}
