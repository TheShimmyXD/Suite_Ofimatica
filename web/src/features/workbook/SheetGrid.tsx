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
import type { Area, Lines, SheetLayout, StyleView } from "../../api/types";
import { ContextMenu, type MenuPlace } from "../../shared/ContextMenu";
import type { Theme } from "../../shared/theme/useTheme";
import "../annotations/annotations.css";
import { LinkTip, NoteCard, NoteEditor } from "../annotations/NoteCard";
import { linkAt, noteAt, notesIn, pinnedDrawings } from "../annotations/notes";
import type { SheetNotes } from "../annotations/useAnnotations";
import { useNoteLayer } from "../annotations/useNoteLayer";
import { clipboardOptions } from "../clipboard/clipboardMenu";
import type { Clipboard } from "../clipboard/useClipboard";
import type { CellStore } from "./cellStore";
import { HEAD_HEIGHT, HEAD_WIDTH, hitAt, scrollAfterZoom, scrollToShow, type Hit } from "./panes";
import type { PictureStore } from "./pictureStore";
import { areaAt, linesAt, overlaps, type Cell, type Ground } from "./selection";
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
  notes: SheetNotes;
  clipboard: Clipboard;
  onZoom: (zoom: number) => void;
  onLines: (lines: Lines, deletes: boolean) => void;
}

/** Dónde se abrió el menú: sobre unas filas o columnas, o sobre una celda. */
interface MenuSpot extends MenuPlace {
  on: Lines | Area;
}

interface Menu {
  name: string;
  options: { label: string; pick: () => void }[];
  /** Por qué falta algo en el menú. */
  hint?: string | null;
}

/** Lo que dice un menú: "Insertar fila", "Eliminar 3 columnas". */
function lineLabel(verb: string, { count, by_columns }: Lines): string {
  const name = by_columns ? "columna" : "fila";
  return count === 1 ? `${verb} ${name}` : `${verb} ${count} ${name}s`;
}

/** La hoja: un área que se desplaza, un canvas que pinta lo que se ve y, encima, el editor. */
export function SheetGrid(props: Props) {
  const { layout, ground, zoom, styles, store, pictures, theme, editing, notes } = props;
  const { clipboard, onZoom, onLines } = props;
  const box = useRef<HTMLDivElement>(null);
  const paper = useRef<HTMLCanvasElement>(null);
  const marks = useRef<HTMLCanvasElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  // Hasta dónde va el arrastre; null si el botón no está oprimido.
  const drag = useRef<Hit | null>(null);
  const [menu, setMenu] = useState<MenuSpot | null>(null);
  // Lo que se pinta va ya multiplicado por el zoom.
  const scale = zoom / 100;
  const rows = useMemo(() => ground.rows.scaled(scale), [ground.rows, scale]);
  const columns = useMemo(() => ground.columns.scaled(scale), [ground.columns, scale]);
  const seen = useMemo(() => {
    const drawings = [...layout.drawings, ...pinnedDrawings(notes.notes)];
    return { ...layout, drawings: scaledDrawings(drawings, scale) };
  }, [layout, notes.notes, scale]);
  const looks = useMemo(() => scaledStyles(styles, scale), [styles, scale]);
  const { draft, written, aimed, range, referred, active, selection } = editing;

  useSheetPainter(
    { box, paper, marks, editor },
    {
      ...{ rows, columns, layout: seen, styles: looks },
      ...{ store, pictures, noted: notes.notes, theme, scale },
    },
    {
      ...{ range, referred, copied: clipboard.marked },
      ...{ active: areaAt(layout.merged, active), text: written },
    },
  );

  // Lo elegido o lo señalado, siempre a la vista. Con filas o columnas enteras no se mueve.
  const { corner, whole } = aimed ?? selection;
  const isOpen = written !== null && aimed === null;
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

  const viewNow = () => {
    const scroller = box.current;
    if (scroller === null) {
      return null;
    }
    const { clientWidth: width, clientHeight: height, scrollTop, scrollLeft } = scroller;
    return { rows, columns, layout, scrollTop, scrollLeft, width, height };
  };
  const layer = useNoteLayer(notes, viewNow, scale);
  const { shown, written: noting } = layer;

  /** La celda de ese punto, o su combinada; null en un encabezado. */
  const cellOf = (hit: Hit | null): Area | null =>
    hit === null || hit.row === null || hit.column === null
      ? null
      : areaAt(layout.merged, { row: hit.row, column: hit.column });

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
    // El clic en la hoja no quita el teclado: la nota que se escribe se termina aquí.
    layer.leave();
    layer.hide();
    if (hit !== null) {
      const cell = event.ctrlKey && draft === null ? cellOf(hit) : null;
      const spot = cell && { row: cell.top, column: cell.left };
      const link = spot && linkAt(notes.links, spot);
      if (link) {
        void notes.follow(link, spot);
        return;
      }
      drag.current = hit;
      event.currentTarget.setPointerCapture?.(event.pointerId);
      editing.point(hit, event.shiftKey);
    }
  };

  const dragTo = (event: PointerEvent<HTMLDivElement>) => {
    const start = drag.current;
    if (start === null) {
      // Con una fórmula a medias o un menú abierto, la caja estorbaría.
      layer.hover(draft === null && menu === null ? cellOf(hitOf(event, true)) : null);
    }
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

  /** Clic derecho: qué hacer con las filas o columnas de un encabezado, o con una celda. */
  const openMenu = (event: MouseEvent<HTMLDivElement>) => {
    const hit = hitOf(event, true);
    const lines = hit && linesAt(ground, selection, hit);
    const cell = cellOf(hit);
    if (!hit || (!lines && !cell)) {
      return;
    }
    event.preventDefault();
    if (draft !== null) {
      // Con una fórmula a medias, el clic metería una referencia.
      return;
    }
    layer.leave();
    layer.hide();
    const isChosen = lines ? lines.count > 1 : cell && overlaps(range, cell);
    if (!isChosen) {
      editing.point(hit, false);
    }
    const on = lines ?? cell;
    if (on) {
      // Al elegir, el teclado vuelve aquí: el pegado le llega a quien lo tenga.
      editor.current?.focus({ preventScroll: true });
      setMenu({ x: event.clientX, y: event.clientY, on });
    }
  };

  /** Se arma al pintarlo: abrirlo pudo cambiar lo elegido. */
  const menuFor = (on: Lines | Area): Menu =>
    "count" in on
      ? {
          name: on.by_columns ? "Columnas" : "Filas",
          options: [
            ...clipboardOptions(clipboard),
            { label: lineLabel("Insertar", on), pick: () => onLines(on, false) },
            { label: lineLabel("Eliminar", on), pick: () => onLines(on, true) },
          ],
        }
      : { name: "Celda", ...cellMenu(on, overlaps(range, on) ? range : on) };

  /** Lo que se puede hacer con la celda del clic y, al borrar, con todo lo elegido. */
  const cellMenu = (cell: Area, chosen: Area): Pick<Menu, "options" | "hint"> => {
    const spot: Cell = { row: cell.top, column: cell.left };
    const link = linkAt(notes.links, spot);
    const options: Menu["options"] = clipboardOptions(clipboard);
    if (notes.locked === null) {
      const verb = noteAt(notes.notes, cell) === null ? "Nueva" : "Editar";
      options.push({ label: `${verb} nota`, pick: () => layer.edit(cell) });
      const count = notesIn(notes.notes, chosen).length;
      if (count > 0) {
        const label = count === 1 ? "Eliminar nota" : `Eliminar ${count} notas`;
        options.push({ label, pick: () => notes.remove(chosen) });
      }
    }
    if (link !== null) {
      options.push({ label: "Abrir enlace", pick: () => void notes.follow(link, spot) });
    }
    return { options, hint: notes.locked };
  };

  const opened = menu && menuFor(menu.on);

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    // Mientras se compone una letra con tilde, las teclas son del editor.
    if (event.nativeEvent.isComposing) {
      return;
    }
    if (event.key === "F2" && event.shiftKey && draft === null) {
      event.preventDefault();
      if (notes.locked === null) {
        layer.edit(areaAt(layout.merged, active));
      }
      return;
    }
    if (draft === null && clipboard.press(event)) {
      event.preventDefault();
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
        className={shown?.link ? "grid over-link" : "grid"}
        ref={box}
        data-testid="grid"
        onScroll={({ currentTarget: { scrollTop: top, scrollLeft: left } }) => {
          scrolled.current = { top, left };
          // La caja va sobre su celda, que ya se corrió.
          layer.hide();
          layer.leave();
        }}
        onPointerDown={press}
        onPointerMove={dragTo}
        onPointerUp={release}
        onPointerCancel={release}
        onPointerLeave={layer.hide}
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
        value={written ?? ""}
        onChange={({ target: { value, selectionStart: start, selectionEnd: end } }) =>
          editing.type(value, "cell", { start, end })
        }
        onSelect={editing.followCaret}
        onPointerDown={editing.correct}
        onKeyDown={onKeyDown}
        onFocus={() => inBar && void editing.begin("cell")}
        onPaste={(event) => {
          if (draft === null) {
            // En la hoja se pega en celdas, no dentro de lo que se escribe.
            event.preventDefault();
            clipboard.receive(event.clipboardData.getData("text/plain"));
          }
        }}
      />
      {shown?.note && !shown.note.always_shown && (
        <NoteCard note={shown.note} place={shown.notePlace} scale={scale} />
      )}
      {shown?.link && <LinkTip link={shown.link} place={shown.linkPlace} />}
      {noting && (
        <NoteEditor
          note={noting.note}
          author={notes.author}
          place={noting.notePlace}
          scale={scale}
          field={layer.field}
          onDone={(text) => {
            layer.close();
            notes.write({ row: noting.cell.top, column: noting.cell.left }, text);
            editing.focusSheet();
          }}
        />
      )}
      {menu && opened && (
        <ContextMenu
          name={opened.name}
          place={menu}
          options={opened.options}
          onClose={() => setMenu(null)}
        >
          {opened.hint && <p className="menu-hint">{opened.hint}</p>}
        </ContextMenu>
      )}
    </div>
  );
}
