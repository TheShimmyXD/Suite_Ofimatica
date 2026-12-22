import { useEffect, useMemo, useRef } from "react";
import type { SheetLayout } from "../../api/types";
import type { Theme } from "../../shared/theme/useTheme";
import { Axis } from "./axis";
import type { CellStore } from "./cellStore";
import { HEAD_HEIGHT, HEAD_WIDTH, paintSheet, visibleArea, type Scene } from "./paintSheet";

// Filas y columnas vacías que se ofrecen después de lo usado, y las de una hoja en blanco.
const SPARE = 20;
const MIN_ROWS = 100;
const MIN_COLUMNS = 26;

interface Props {
  layout: SheetLayout;
  store: CellStore;
  theme: Theme;
}

/** La hoja: un área que se desplaza y un canvas fijo encima que pinta solo lo que se ve. */
export function SheetGrid({ layout, store, theme }: Props) {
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
      const scene: Scene = {
        rows,
        columns,
        store,
        scrollTop: scroller.scrollTop,
        scrollLeft: scroller.scrollLeft,
        width: scroller.clientWidth,
        height: scroller.clientHeight,
      };
      const area = visibleArea(scene);
      paintSheet(canvas, scene, area);
      store.request(area);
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
    return () => {
      cancelAnimationFrame(pending);
      unsubscribe();
      observer.disconnect();
      scroller.removeEventListener("scroll", schedule);
    };
    // El tema no se usa aquí, pero al cambiar hay que repintar los encabezados.
  }, [rows, columns, store, theme]);

  return (
    <div className="grid" ref={box} data-testid="grid">
      <div style={{ width: HEAD_WIDTH + columns.total, height: HEAD_HEIGHT + rows.total }}>
        <canvas ref={paper} />
      </div>
    </div>
  );
}
