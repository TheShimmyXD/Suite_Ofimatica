import { useState, type MouseEvent, type PointerEvent } from "react";
import type { LineResize } from "../../api/types";
import { HEAD_HEIGHT, HEAD_WIDTH, type View } from "./panes";
import { edgeAt, linesOf, resizedBy, type Edge } from "./resizing";
import type { Ground, Selection } from "./selection";

/** Un borde que se arrastra. */
interface Pull extends Edge {
  /** Dónde se oprimió, y dónde estaba el borde, en píxeles de la cuadrícula. */
  from: number;
  at: number;
  /** Cuánto se ha movido, con el zoom de la vista. */
  by: number;
}

/** La línea que muestra dónde quedaría el borde. */
export interface ResizeGuide {
  of_rows: boolean;
  at: number;
  label: string;
}

interface Sheet {
  ground: Ground;
  selection: Selection;
  /** El zoom: 1 es el 100 %. */
  scale: number;
  /** Mientras se escribe, los bordes no se toman. */
  isTyping: boolean;
  viewNow: () => View | null;
  onResize: (change: LineResize) => void;
}

type Press = MouseEvent<HTMLDivElement>;

/** Arrastrar el borde de un encabezado, y el doble clic que lo autoajusta. */
export function useResizing({ ground, selection, scale, isTyping, viewNow, onResize }: Sheet) {
  const [over, setOver] = useState<Edge | null>(null);
  const [pull, setPull] = useState<Pull | null>(null);

  const pointOf = (event: Press) => {
    const corner = event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - corner.left, y: event.clientY - corner.top };
  };
  const edgeOf = (event: Press): Edge | null => {
    const view = isTyping ? null : viewNow();
    const { x, y } = pointOf(event);
    return view && edgeAt(view, x, y);
  };
  const axisOf = ({ of_rows }: Edge) => (of_rows ? ground.rows : ground.columns);
  const placeOf = (event: Press, { of_rows }: Edge) => {
    const { x, y } = pointOf(event);
    return of_rows ? y : x;
  };

  /** true si se tomó un borde: el clic no elige nada. */
  const press = (event: PointerEvent<HTMLDivElement>): boolean => {
    const edge = event.button === 0 ? edgeOf(event) : null;
    const view = edge && viewNow();
    if (!edge || !view) {
      return false;
    }
    const from = placeOf(event, edge);
    const axis = edge.of_rows ? view.rows : view.columns;
    const frozen = edge.of_rows ? view.layout.frozen_rows : view.layout.frozen_columns;
    const scroll = edge.of_rows ? view.scrollTop : view.scrollLeft;
    const head = edge.of_rows ? HEAD_HEIGHT : HEAD_WIDTH;
    const end = axis.start(edge.line) + axis.size(edge.line);
    const at = head + end - (edge.line > frozen ? scroll : 0);
    event.currentTarget.setPointerCapture?.(event.pointerId);
    setPull({ ...edge, from, at, by: 0 });
    return true;
  };

  /** true si se está arrastrando un borde. Sin arrastrar, dice si el puntero está sobre uno. */
  const move = (event: PointerEvent<HTMLDivElement>): boolean => {
    if (pull !== null) {
      const by = placeOf(event, pull) - pull.from;
      setPull((now) => now && { ...now, by });
      return true;
    }
    const next = edgeOf(event);
    setOver((now) => (now?.line === next?.line && now?.of_rows === next?.of_rows ? now : next));
    return false;
  };

  const release = (event: PointerEvent<HTMLDivElement>): boolean => {
    if (pull === null) {
      return false;
    }
    setPull(null);
    const by = Math.round((placeOf(event, pull) - pull.from) / scale);
    const chosen = linesOf(ground, selection, pull);
    const change = resizedBy(axisOf(pull), pull.line, chosen, by);
    if (change !== null) {
      onResize({ ...change, of_rows: pull.of_rows });
    }
    return true;
  };

  /** Doble clic: autoajusta. true si fue sobre un borde. */
  const fit = (event: Press): boolean => {
    const edge = edgeOf(event);
    if (edge !== null) {
      const { first, last } = linesOf(ground, selection, edge);
      onResize({ first, last, of_rows: edge.of_rows, fits: true });
    }
    return edge !== null;
  };

  const guideOf = (now: Pull): ResizeGuide => {
    const pixels = Math.max(axisOf(now).size(now.line) + Math.round(now.by / scale), 0);
    const head = now.of_rows ? HEAD_HEIGHT : HEAD_WIDTH;
    return {
      of_rows: now.of_rows,
      at: Math.max(now.at + now.by, head),
      label: `${now.of_rows ? "Alto" : "Ancho"}: ${pixels} píxeles`,
    };
  };

  const edge = pull ?? over;
  return {
    /** Lo que dice el puntero: sobre qué borde está, o null. */
    side: edge === null ? null : edge.of_rows ? ("row" as const) : ("column" as const),
    guide: pull && guideOf(pull),
    press,
    move,
    release,
    fit,
    cancel: () => setPull(null),
  };
}
