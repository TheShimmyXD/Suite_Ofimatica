import { useEffect, useRef } from "react";
import type { MenuPlace } from "../../shared/ContextMenu";
import { lineSizeFrom } from "./resizing";
import type { ResizeGuide } from "./useResizing";

// Lo que ocupa el cuadro, para que quepa entero en la ventana.
const [WIDTH, HEIGHT] = [220, 60];

interface Props {
  of_rows: boolean;
  /** Lo que mide ahora, en caracteres o en puntos. */
  size: number;
  place: MenuPlace;
  /** null si se dejó como estaba. */
  onDone: (size: number | null) => void;
}

/** El cuadro donde se escribe el ancho o el alto. Enter lo acepta; Escape o un clic afuera, no. */
export function SizeEditor({ of_rows, size, place, onDone }: Props) {
  const field = useRef<HTMLInputElement>(null);
  const isDone = useRef(false);

  useEffect(() => {
    field.current?.focus({ preventScroll: true });
    field.current?.select();
  }, []);

  const finish = (wanted: number | null) => {
    if (!isDone.current) {
      isDone.current = true;
      onDone(wanted === size ? null : wanted);
    }
  };
  const left = Math.max(Math.min(place.x, window.innerWidth - WIDTH), 0);
  const top = Math.max(Math.min(place.y, window.innerHeight - HEIGHT), 0);
  return (
    <label className="size-editor" style={{ left, top }}>
      {of_rows ? "Alto de fila (puntos)" : "Ancho de columna (caracteres)"}
      <input
        ref={field}
        defaultValue={String(size).replace(".", ",")}
        onBlur={() => finish(null)}
        onKeyDown={(event) => {
          // Lo que se teclea es del cuadro: nada llega a la hoja.
          event.stopPropagation();
          if (event.key === "Enter" || event.key === "Escape") {
            // El teclado vuelve a la hoja en esta misma tecla: sin esto, el Enter se escribiría allá.
            event.preventDefault();
            finish(event.key === "Enter" ? lineSizeFrom(event.currentTarget.value) : null);
          }
        }}
      />
    </label>
  );
}

/** La línea que se arrastra, con la medida que quedaría. */
export function ResizeLine({ guide }: { guide: ResizeGuide }) {
  const { of_rows, at, label } = guide;
  return (
    <div
      className={of_rows ? "resize-line of-rows" : "resize-line"}
      style={of_rows ? { top: at } : { left: at }}
    >
      <span>{label}</span>
    </div>
  );
}
