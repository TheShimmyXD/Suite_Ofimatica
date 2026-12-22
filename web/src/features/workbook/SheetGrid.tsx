import { useEffect, useMemo, useRef } from "react";
import type { SheetLayout, StyleView } from "../../api/types";
import type { Theme } from "../../shared/theme/useTheme";
import { Axis } from "./axis";
import { BLOCK_COLUMNS, BLOCK_ROWS, type CellStore } from "./cellStore";
import { paintSheet } from "./paintSheet";
import { areaOf, HEAD_HEIGHT, HEAD_WIDTH, type Pane } from "./panes";

// Filas y columnas vacías que se ofrecen después de lo usado, y las de una hoja en blanco.
const SPARE = 20;
const MIN_ROWS = 100;
const MIN_COLUMNS = 26;

interface Props {
  layout: SheetLayout;
  styles: StyleView[];
  store: CellStore;
  theme: Theme;
}

/** Pide lo que se ve y después un bloque alrededor: al desplazarse ya está. */
function requestCells(store: CellStore, layout: SheetLayout, panes: Pane[]): void {
  const areas = panes.map(areaOf);
  areas.forEach((area) => store.request(area));
  for (const { top, left, bottom, right } of layout.merged) {
    // El contenido de una combinada está en su primera celda, que puede quedar fuera de la vista.
    if (
      areas.some((a) => top <= a.bottom && bottom >= a.top && left <= a.right && right >= a.left)
    ) {
      store.request({ top, left, bottom: top, right: left });
    }
  }
  for (const { top, left, bottom, right } of areas) {
    store.request({
      top: top - BLOCK_ROWS,
      left: left - BLOCK_COLUMNS,
      bottom: Math.min(bottom + BLOCK_ROWS, Math.max(layout.rows, bottom)),
      right: Math.min(right + BLOCK_COLUMNS, Math.max(layout.columns, right)),
    });
  }
}

/** Las cuatro formas de Carlito. En las pruebas no hay fuentes que cargar. */
function loadFonts(): Promise<unknown> {
  const looks = ["", "bold ", "italic ", "italic bold "];
  return Promise.all(looks.map((look) => document.fonts?.load(`${look}14px Carlito`)));
}

/** La hoja: un área que se desplaza y un canvas fijo encima que pinta solo lo que se ve. */
export function SheetGrid({ layout, styles, store, theme }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLCanvasElement>(null);
  const rows = useMemo(
    () => new Axis(Math.max(layout.rows + SPARE, MIN_ROWS), layout.row_size, layout.row_bands),
    [layout],
  );
  const columns = useMemo(() => {
    const count = Math.max(layout.columns + SPARE, MIN_COLUMNS);
    return new Axis(count, layout.column_size, layout.column_bands);
  }, [layout]);

  useEffect(() => {
    const scroller = box.current;
    const canvas = paper.current;
    if (scroller === null || canvas === null) {
      return;
    }
    let pending = 0;
    const draw = () => {
      pending = 0;
      const panes = paintSheet(canvas, {
        rows,
        columns,
        layout,
        styles,
        store,
        scrollTop: scroller.scrollTop,
        scrollLeft: scroller.scrollLeft,
        width: scroller.clientWidth,
        height: scroller.clientHeight,
      });
      requestCells(store, layout, panes);
    };
    // Varios avisos en el mismo cuadro se pintan una sola vez.
    const schedule = () => {
      pending ||= requestAnimationFrame(draw);
    };
    const unsubscribe = store.subscribe(schedule);
    const observer = new ResizeObserver(schedule);
    observer.observe(scroller);
    scroller.addEventListener("scroll", schedule, { passive: true });
    schedule();
    // El canvas no espera a que cargue la letra: se pinta otra vez cuando llegue.
    void loadFonts().then(schedule);
    return () => {
      cancelAnimationFrame(pending);
      unsubscribe();
      observer.disconnect();
      scroller.removeEventListener("scroll", schedule);
    };
    // El tema no se usa aquí, pero al cambiar hay que repintar los encabezados.
  }, [rows, columns, layout, styles, store, theme]);

  return (
    <div className="grid" ref={box} data-testid="grid">
      <div style={{ width: HEAD_WIDTH + columns.total, height: HEAD_HEIGHT + rows.total }}>
        <canvas ref={paper} />
      </div>
    </div>
  );
}
