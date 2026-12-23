import { useRef, useState, type PointerEvent } from "react";
import { isMove, LEAST_DRAG, placeAt, type TabEdge } from "./tabDrag";

// Cerca de un extremo, las pestañas que no caben se van corriendo.
const SCROLL_ZONE = 24;
const SCROLL_STEP = 12;

/** Arrastrar una pestaña. onDrop recibe la hoja y antes de cuál queda. */
export function useTabDrag(onDrop: (index: number, before: number) => void) {
  const strip = useRef<HTMLDivElement>(null);
  const start = useRef<{ index: number; x: number } | null>(null);
  // El clic que llega al soltar no elige la pestaña.
  const hasDragged = useRef(false);
  const [drag, setDrag] = useState<{ index: number; before: number } | null>(null);

  const edges = (): TabEdge[] =>
    [...(strip.current?.querySelectorAll<HTMLElement>("[data-sheet]") ?? [])].map((tab) => {
      const { left, right } = tab.getBoundingClientRect();
      return { index: Number(tab.dataset.sheet), left, right };
    });

  const scroll = (x: number) => {
    const box = strip.current;
    if (box !== null) {
      const { left, right } = box.getBoundingClientRect();
      box.scrollLeft +=
        x < left + SCROLL_ZONE ? -SCROLL_STEP : x > right - SCROLL_ZONE ? SCROLL_STEP : 0;
    }
  };

  const stop = () => {
    start.current = null;
    setDrag(null);
  };

  return {
    strip,
    /** Lo que se está arrastrando y antes de qué hoja quedaría; null si nada. */
    drag,
    hasDragged,
    handlers: (index: number) => ({
      onPointerDown: (event: PointerEvent<HTMLElement>) => {
        hasDragged.current = false;
        start.current = event.button === 0 ? { index, x: event.clientX } : null;
      },
      onPointerMove: (event: PointerEvent<HTMLElement>) => {
        const from = start.current;
        if (from === null || (drag === null && Math.abs(event.clientX - from.x) < LEAST_DRAG)) {
          return;
        }
        if (drag === null) {
          // Fuera de la pestaña también se sigue oyendo.
          event.currentTarget.setPointerCapture?.(event.pointerId);
          hasDragged.current = true;
        }
        scroll(event.clientX);
        setDrag({ index: from.index, before: placeAt(edges(), event.clientX) });
      },
      onPointerUp: () => {
        stop();
        if (drag !== null && isMove(drag.index, drag.before)) {
          onDrop(drag.index, drag.before);
        }
      },
      onPointerCancel: stop,
    }),
  };
}
