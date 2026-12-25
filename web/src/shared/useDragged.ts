import { useRef, useState, type PointerEvent } from "react";

/** Cuánto se corrió de su sitio, en píxeles. */
export interface Shift {
  x: number;
  y: number;
}

/** Un cuadro que se lleva por su título. handle va en el título y shift, en el cuadro. */
export function useDragged() {
  const [shift, setShift] = useState<Shift>({ x: 0, y: 0 });
  // Desde dónde se tomó, y hasta dónde puede ir sin que el título salga de la ventana.
  const grip = useRef<{ from: Shift; least: Shift; most: Shift } | null>(null);
  const letGo = () => {
    grip.current = null;
  };
  return {
    shift,
    handle: {
      onPointerDown: (event: PointerEvent<HTMLElement>) => {
        if (event.button !== 0) {
          return;
        }
        const { left, top, right, bottom } = event.currentTarget.getBoundingClientRect();
        grip.current = {
          from: { x: event.clientX - shift.x, y: event.clientY - shift.y },
          least: { x: shift.x - left, y: shift.y - top },
          most: {
            x: shift.x + window.innerWidth - right,
            y: shift.y + window.innerHeight - bottom,
          },
        };
        event.currentTarget.setPointerCapture?.(event.pointerId);
      },
      onPointerMove: (event: PointerEvent<HTMLElement>) => {
        if (grip.current !== null) {
          const { from, least, most } = grip.current;
          setShift({
            x: Math.max(least.x, Math.min(event.clientX - from.x, most.x)),
            y: Math.max(least.y, Math.min(event.clientY - from.y, most.y)),
          });
        }
      },
      onPointerUp: letGo,
      onPointerCancel: letGo,
    },
  };
}
