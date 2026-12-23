import {
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
} from "react";
import type { Lines, SheetLayout, StyleView } from "../../api/types";
import { ContextMenu, type MenuPlace } from "../../shared/ContextMenu";
import type { Theme } from "../../shared/theme/useTheme";
import type { CellStore } from "./cellStore";
import { HEAD_HEIGHT, HEAD_WIDTH, hitAt, scrollAfterZoom, scrollToShow, type Hit } from "./panes";
import type { PictureStore } from "./pictureStore";
import { areaAt, linesAt, type Ground } from "./selection";
import type { CellEditing } from "./useCellEditing";
import { useSheetPainter } from "./useSheetPainter";
import { scaledDrawings, scaledStyles, steppedZoom } from "./zoom";

interface Props {
  layout: SheetLayout;
  /** Sus filas y columnas, con las medidas al 100 %. */
  ground: Ground;
  /** En porcentaje. */
  zoom: number;
  styles: StyleView[];
  store: CellStore;
  pictures: PictureStore;
  theme: Theme;
  editing: CellEditing;
  onZoom: (zoom: number) => void;
  onLines: (lines: Lines, deletes: boolean) => void;
}

/** Lo que dice un menú: "Insertar fila", "Eliminar 3 columnas". */
function lineLabel(verb: string, { count, by_columns }: Lines): string {
  const name = by_columns ? "columna" : "fila";
  return count === 1 ? `${verb} ${name}` : `${verb} ${count} ${name}s`;
}

/** La hoja: un área que se desplaza, un canvas que pinta lo que se ve y, encima, el editor. */
export function SheetGrid(props: Props) {
  const { layout, ground, zoom, styles, store, pictures, theme, editing, onZoom, onLines } = props;
  const box = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLCanvasElement>(null);
  const marks = useRef<HTMLCanvasElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  // Hasta dónde va el arrastre; null si el botón no está oprimido.
  const drag = useRef<Hit | null>(null);
  const [menu, setMenu] = useState<(MenuPlace & { lines: Lines }) | null>(null);
  // Lo que se pinta va ya multiplicado por el zoom.
  const scale = zoom / 100;
  const rows = useMemo(() => ground.rows.scaled(scale), [ground.rows, scale]);
  const columns = useMemo(() => ground.columns.scaled(scale), [ground.columns, scale]);
  const seen = useMemo(
    () => ({ ...layout, drawings: scaledDrawings(layout.drawings, scale) }),
    [layout, scale],
  );
  const looks = useMemo(() => scaledStyles(styles, scale), [styles, scale]);
  const { draft, range, referred, active, selection } = editing;

  useSheetPainter(
    { box, paper, marks, editor },
    { rows, columns, layout: seen, styles: looks, store, pictures, theme, scale },
    { range, referred, active: areaAt(layout.merged, active), text: draft?.text ?? null },
  );

  // Lo elegido siempre a la vista. Con filas o columnas enteras la hoja no se mueve.
  const { corner, whole } = selection;
  const isOpen = draft !== null;
  const target = isOpen ? active : corner;
  const [row, column] = [target.row, target.column];
  const reveal = useEffectEvent(() => {
    const scroller = box.current;
    if (scroller === null || (whole && !isOpen)) {
      return;
    }
    const { frozen_rows: fixedRows, frozen_columns: fixedColumns } = layout;
    const { scrollTop, scrollLeft, clientWidth, clientHeight } = scroller;
    const [width, height] = [clientWidth - HEAD_WIDTH, clientHeight - HEAD_HEIGHT];
    scroller.scrollTop = scrollToShow(rows, fixedRows, row, scrollTop, height);
    scroller.scrollLeft = scrollToShow(columns, fixedColumns, column, scrollLeft, width);
  });
  useEffect(() => reveal(), [layout, row, column, whole, isOpen]);

  // El zoom no mueve la hoja: arriba a la izquierda queda la misma celda. Al llegar aquí el
  // navegador ya pudo recortar el desplazamiento: se parte del último que se vio.
  const scrolled = useRef({ top: 0, left: 0 });
  const before = useRef({ rows, columns, scale });
  useLayoutEffect(() => {
    const old = before.current;
    before.current = { rows, columns, scale };
    const scroller = box.current;
    if (scroller === null || old.scale === scale) {
      return;
    }
    const { top, left } = scrolled.current;
    const { frozen_rows: fixedRows, frozen_columns: fixedColumns } = layout;
    const width = scroller.clientWidth - HEAD_WIDTH;
    const height = scroller.clientHeight - HEAD_HEIGHT;
    scroller.scrollTop = scrollAfterZoom(old.rows, rows, fixedRows, row, top, height);
    scroller.scrollLeft = scrollAfterZoom(old.columns, columns, fixedColumns, column, left, width);
    scrolled.current = { top: scroller.scrollTop, left: scroller.scrollLeft };
  }, [rows, columns, scale, layout, row, column]);

  // React no deja frenar la rueda: con Ctrl, el navegador también desplazaría la hoja.
  const turnWheel = useEffectEvent((event: WheelEvent) => {
    if (event.ctrlKey && event.deltaY !== 0) {
      event.preventDefault();
      onZoom(steppedZoom(zoom, event.deltaY < 0 ? 1 : -1));
    }
  });
  useEffect(() => {
    const scroller = box.current;
    const listen = (event: WheelEvent) => turnWheel(event);
    scroller?.addEventListener("wheel", listen, { passive: false });
    return () => scroller?.removeEventListener("wheel", listen);
  }, []);

  // Las teclas llegan siempre al editor, salvo cuando se escribe en la barra.
  const inBar = draft?.place === "bar";
  useEffect(() => {
    if (!inBar) {
      editor.current?.focus({ preventScroll: true });
    }
  }, [inBar, selection]);

  // Al corregir, el cursor empieza al final.
  const corrects = draft?.place === "cell" && draft.mode === "edit";
  useEffect(() => {
    const field = editor.current;
    if (corrects && field !== null) {
      field.setSelectionRange(field.value.length, field.value.length);
    }
  }, [corrects]);

  /** null si el punto cae en una barra de desplazamiento. */
  const hitOf = (event: MouseEvent<HTMLDivElement>, inside: boolean): Hit | null => {
    const scroller = event.currentTarget;
    const { clientWidth: width, clientHeight: height, scrollTop, scrollLeft } = scroller;
    const corner = scroller.getBoundingClientRect();
    const [x, y] = [event.clientX - corner.left, event.clientY - corner.top];
    if (inside && (x >= width || y >= height)) {
      return null;
    }
    return hitAt({ rows, columns, layout, scrollTop, scrollLeft, width, height }, x, y);
  };

  const press = (event: PointerEvent<HTMLDivElement>) => {
    const hit = event.button === 0 ? hitOf(event, true) : null;
    if (hit !== null) {
      drag.current = hit;
      event.currentTarget.setPointerCapture?.(event.pointerId);
      editing.point(hit, event.shiftKey);
    }
  };

  const dragTo = (event: PointerEvent<HTMLDivElement>) => {
    const start = drag.current;
    const hit = start && hitOf(event, false);
    if (!start || !hit) {
      return;
    }
    // Lo que empezó en un encabezado sigue siendo de filas o columnas enteras.
    const next = {
      row: start.row === null ? null : (hit.row ?? 1),
      column: start.column === null ? null : (hit.column ?? 1),
    };
    if (next.row !== start.row || next.column !== start.column) {
      drag.current = next;
      editing.point(next, true);
    }
  };

  const release = () => {
    drag.current = null;
  };

  /** Clic derecho en un encabezado: qué hacer con sus filas o columnas. */
  const openMenu = (event: MouseEvent<HTMLDivElement>) => {
    const hit = hitOf(event, true);
    const lines = hit && linesAt(ground, selection, hit);
    if (!hit || !lines) {
      return;
    }
    event.preventDefault();
    if (draft !== null) {
      // Con una fórmula a medias, el clic metería una referencia.
      return;
    }
    if (lines.count === 1) {
      editing.point(hit, false);
    }
    setMenu({ x: event.clientX, y: event.clientY, lines });
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Mientras se compone una letra con tilde, las teclas son del editor.
    if (event.nativeEvent.isComposing) {
      return;
    }
    const height = (box.current?.clientHeight ?? 0) - HEAD_HEIGHT;
    const page = Math.max(Math.floor(height / ((layout.row_size || 20) * scale)) - 1, 1);
    if (editing.press(event, page)) {
      event.preventDefault();
    }
  };

  return (
    <div className="sheet">
      <div
        className="grid"
        ref={box}
        data-testid="grid"
        onScroll={({ currentTarget: { scrollTop: top, scrollLeft: left } }) => {
          scrolled.current = { top, left };
        }}
        onPointerDown={press}
        onPointerMove={dragTo}
        onPointerUp={release}
        onPointerCancel={release}
        onContextMenu={openMenu}
        onDoubleClick={() => draft === null && void editing.begin("cell")}
        // El editor no pierde el teclado al hacer clic en la hoja.
        onMouseDown={(event) => event.preventDefault()}
      >
        <div style={{ width: HEAD_WIDTH + columns.total, height: HEAD_HEIGHT + rows.total }}>
          <canvas ref={paper} />
        </div>
      </div>
      <canvas className="marks" ref={marks} />
      <textarea
        className="editor"
        ref={editor}
        aria-label="Celda"
        rows={1}
        spellCheck={false}
        value={draft?.text ?? ""}
        onChange={(event) => editing.type(event.target.value, "cell")}
        onKeyDown={onKeyDown}
        onFocus={() => inBar && void editing.begin("cell")}
        // Todavía no se pega en la hoja, solo dentro de lo que se escribe.
        onPaste={(event) => draft === null && event.preventDefault()}
      />
      {menu && (
        <ContextMenu
          name={menu.lines.by_columns ? "Columnas" : "Filas"}
          place={menu}
          options={[
            { label: lineLabel("Insertar", menu.lines), pick: () => onLines(menu.lines, false) },
            { label: lineLabel("Eliminar", menu.lines), pick: () => onLines(menu.lines, true) },
          ]}
          onClose={() => setMenu(null)}
        />
      )}
    </div>
  );
}
