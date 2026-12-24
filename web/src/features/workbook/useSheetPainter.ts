import { useEffect, useRef, type RefObject } from "react";
import type { Area, SheetLayout, Spot } from "../../api/types";
import type { Theme } from "../../shared/theme/useTheme";
import type { Axis } from "./axis";
import { BLOCK_COLUMNS, BLOCK_ROWS, type CellStore } from "./cellStore";
import { paintSelection } from "./paintSelection";
import { isInSight, paintSheet, type Scene } from "./paintSheet";
import { areaOf, type Pane } from "./panes";
import type { PictureStore } from "./pictureStore";
import { handleAt } from "../clipboard/filling";
import { placeEditor } from "./placeEditor";
import type { SheetStyle } from "./zoom";

export interface Surfaces {
  box: RefObject<HTMLDivElement | null>;
  paper: RefObject<HTMLCanvasElement | null>;
  marks: RefObject<HTMLCanvasElement | null>;
  editor: RefObject<HTMLTextAreaElement | null>;
}

export interface Drawing {
  rows: Axis;
  columns: Axis;
  layout: SheetLayout;
  styles: SheetStyle[];
  store: CellStore;
  pictures: PictureStore;
  /** Las celdas con nota, para su marca. */
  noted: Spot[];
  theme: Theme;
  /** El zoom: 1 es el 100 %. */
  scale: number;
}

/** Lo que va encima de la hoja: lo elegido, y el editor si está abierto. */
export interface Overlay {
  range: Area;
  /** Lo que señala la referencia que se acaba de meter en la fórmula. */
  referred: Area | null;
  /** Lo copiado, si es de esta hoja. */
  copied: Area | null;
  /** Hasta dónde se arrastra el controlador de relleno. */
  pulled: Area | null;
  /** Lo que borraría soltarlo ahí. */
  cleared: Area | null;
  hasHandle: boolean;
  active: Area;
  /** Lo que se escribe; null si el editor está cerrado. */
  text: string | null;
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

/** El estilo con que se escribe en una celda, tenga o no algo guardado. */
function styleOf(
  { store, layout, styles }: Pick<Drawing, "store" | "layout" | "styles">,
  { top, left }: Area,
): SheetStyle | undefined {
  const bandAt = (bands: SheetLayout["row_styles"], index: number) =>
    bands.find(({ first, last }) => first <= index && index <= last)?.style;
  const index =
    store.get(top, left)?.style ??
    bandAt(layout.row_styles, top) ??
    bandAt(layout.column_styles, left) ??
    0;
  return styles[index];
}

/** Pinta la hoja y lo de encima, una vez por cuadro y solo cuando algo cambió. */
export function useSheetPainter(surfaces: Surfaces, drawing: Drawing, overlay: Overlay): void {
  const { box, paper, marks, editor } = surfaces;
  const { rows, columns, layout, styles, store, pictures, noted, theme, scale } = drawing;
  const { text, referred, copied, pulled, cleared, hasHandle } = overlay;
  const { top, left, bottom, right } = overlay.range;
  const { top: row, left: column, bottom: lastRow, right: lastColumn } = overlay.active;
  // Lo de encima cambia mucho más que la hoja: no la obliga a pintarse entera.
  const above = useRef(overlay);
  const askDraw = useRef<() => void>(() => {});

  useEffect(() => {
    above.current = {
      range: { top, left, bottom, right },
      active: { top: row, left: column, bottom: lastRow, right: lastColumn },
      text,
      referred,
      copied,
      pulled,
      cleared,
      hasHandle,
    };
    askDraw.current();
  }, [
    top,
    left,
    bottom,
    right,
    row,
    column,
    lastRow,
    lastColumn,
    text,
    referred,
    copied,
    pulled,
    cleared,
    hasHandle,
  ]);

  useEffect(() => {
    const scroller = box.current;
    const canvas = paper.current;
    if (scroller === null || canvas === null) {
      return;
    }
    let pending = 0;
    // Lo que está pintado; null si ya no sirve y hay que pintar todo.
    let painted: Scene | null = null;
    let panes: Pane[] = [];
    const draw = () => {
      pending = 0;
      const scene = {
        rows,
        columns,
        layout,
        styles,
        store,
        pictures,
        noted,
        scale,
        scrollTop: Math.round(scroller.scrollTop),
        scrollLeft: Math.round(scroller.scrollLeft),
        width: scroller.clientWidth,
        height: scroller.clientHeight,
      };
      panes = paintSheet(canvas, scene, painted);
      painted = scene;
      const { range, active, text: written, ...rest } = above.current;
      if (marks.current !== null) {
        const dashed = [rest.referred, rest.copied, rest.pulled];
        const handle = rest.hasHandle ? handleAt(scene, range, panes) : null;
        paintSelection(marks.current, scene, panes, {
          range,
          active,
          dashed,
          cleared: rest.cleared,
          handle,
        });
      }
      if (editor.current !== null) {
        const style = styleOf({ layout, styles, store }, active);
        placeEditor(editor.current, scene, panes, active, style, written !== null);
      }
      requestCells(store, layout, panes);
    };
    // Varios avisos en el mismo cuadro se pintan una sola vez.
    const schedule = () => {
      pending ||= requestAnimationFrame(draw);
    };
    const repaint = () => {
      painted = null;
      schedule();
    };
    askDraw.current = schedule;
    const unsubscribe = store.subscribe((block) => {
      if (block === null) {
        // Cambió el libro: se pide lo que se ve, y se pinta cuando llegue.
        schedule();
      } else if (isInSight(block, layout, panes)) {
        repaint();
      }
    });
    const forgetPictures = pictures.subscribe(repaint);
    const observer = new ResizeObserver(schedule);
    observer.observe(scroller);
    scroller.addEventListener("scroll", schedule, { passive: true });
    schedule();
    // El canvas no espera a que cargue la letra: se pinta otra vez cuando llegue.
    void loadFonts().then(repaint);
    return () => {
      cancelAnimationFrame(pending);
      askDraw.current = () => {};
      unsubscribe();
      forgetPictures();
      observer.disconnect();
      scroller.removeEventListener("scroll", schedule);
    };
    // Al cambiar el tema hay que repintar los encabezados.
  }, [
    box,
    paper,
    marks,
    editor,
    rows,
    columns,
    layout,
    styles,
    store,
    pictures,
    noted,
    theme,
    scale,
  ]);
}
