import { useState } from "react";
import type { LineResize, Lines } from "../../api/types";
import type { MenuPlace } from "../../shared/ContextMenu";
import { linesOf } from "./resizing";
import type { Ground, Selection } from "./selection";

/** Las filas o columnas a las que se les escribe la medida, y lo que mide la primera. */
interface Sizing extends MenuPlace {
  lines: Pick<LineResize, "first" | "last" | "of_rows">;
  size: number;
}

export interface SizeOrders {
  onResize: (change: LineResize) => void;
  /** El ancho en caracteres o el alto en puntos; null si no se pudo leer. */
  onReadSize: (line: number, of_rows: boolean) => Promise<number | null>;
}

/** Lo del clic derecho en un encabezado que cambia medidas: escribirla, ocultar y mostrar. */
export function useSizeMenu(ground: Ground, selection: Selection, orders: SizeOrders) {
  const { onResize, onReadSize } = orders;
  const [sizing, setSizing] = useState<Sizing | null>(null);

  const options = ({ first, by_columns }: Lines, { x, y }: MenuPlace) => {
    const of_rows = !by_columns;
    // Con toda la hoja elegida son todas, no solo la del clic.
    const lines = { ...linesOf(ground, selection, { line: first, of_rows }), of_rows };
    const write = async () => {
      const size = await onReadSize(first, of_rows);
      if (size !== null) {
        setSizing({ lines, size, x, y });
      }
    };
    return [
      { label: of_rows ? "Alto de fila..." : "Ancho de columna...", pick: () => void write() },
      { label: "Ocultar", pick: () => onResize({ ...lines, hidden: true }) },
      { label: "Mostrar", pick: () => onResize({ ...lines, hidden: false }) },
    ];
  };

  return {
    sizing,
    options,
    /** Cierra el cuadro; typed es null si se dejó como estaba. */
    finish: (typed: number | null) => {
      setSizing(null);
      if (sizing !== null && typed !== null) {
        onResize({ ...sizing.lines, typed });
      }
    },
  };
}
