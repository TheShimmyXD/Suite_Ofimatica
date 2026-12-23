import { useEffect, useRef, useState } from "react";
import type { Area, LinkView, NoteView } from "../../api/types";
import { areaOf, boxOf, HEAD_HEIGHT, HEAD_WIDTH, panesOf, type View } from "../workbook/panes";
import { placeOf } from "../workbook/paintDrawings";
import { scaledDrawings } from "../workbook/zoom";
import { linkAt, noteAt, placeBeside, type Place } from "./notes";
import type { SheetNotes } from "./useAnnotations";

/** Lo que espera el ratón quieto sobre una celda antes de mostrar su nota o su enlace. */
export const HOVER_MS = 250;
const NEW_SIZE: [number, number] = [144, 79];
/** Lo que baja el letrero de un enlace desde su celda. */
const TIP_GAP = 4;

interface Shown {
  cell: Area;
  note: NoteView | null;
  notePlace: Place;
  link: LinkView | null;
  linkPlace: Place;
}

/** La caja mide lo que hay entre sus esquinas, si el archivo las dice: crece con sus columnas. */
function sizeOf(note: NoteView | null, { rows, columns }: View, scale: number): [number, number] {
  const size = note?.size ?? NEW_SIZE;
  if (note?.start && note.end) {
    const { start, end } = note;
    const [box] = scaledDrawings([{ start, end, size, shapes: [] }], scale);
    const { width, height } = placeOf(box, rows, columns);
    if (width > 0 && height > 0) {
      return [width, height];
    }
  }
  return [size[0] * scale, size[1] * scale];
}

const sameCell = (one: Area | null, other: Area | null) =>
  one?.top === other?.top && one?.left === other?.left;

/** La caja que se ve sobre la hoja: la de la celda bajo el ratón, o la que se escribe. */
export function useNoteLayer(notes: SheetNotes, viewNow: () => View | null, scale: number) {
  const [shown, setShown] = useState<Shown | null>(null);
  const [written, setWritten] = useState<Shown | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const over = useRef<Area | null>(null);
  const timer = useRef(0);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  /** Lo que tiene una celda y dónde se muestra; null si no está a la vista. */
  const lookAt = (cell: Area): Shown | null => {
    const view = viewNow();
    const pane = view && panesOf(view).find((item) => covers(areaOf(item), cell));
    if (!view || !pane) {
      return null;
    }
    const box = boxOf(view, pane, cell);
    const room = {
      left: HEAD_WIDTH,
      top: HEAD_HEIGHT,
      width: view.width - HEAD_WIDTH,
      height: view.height - HEAD_HEIGHT,
    };
    const note = noteAt(notes.notes, cell);
    return {
      cell,
      note,
      notePlace: placeBeside(box, sizeOf(note, view, scale), room, scale),
      link: linkAt(notes.links, { row: cell.top, column: cell.left }),
      linkPlace: { ...box, top: box.top + box.height + TIP_GAP },
    };
  };

  const hide = () => {
    window.clearTimeout(timer.current);
    over.current = null;
    setShown(null);
  };

  return {
    shown: written === null ? shown : null,
    written,
    field,
    hide,
    /** El ratón pasó a esa celda; null si no está sobre ninguna. */
    hover: (cell: Area | null) => {
      if (sameCell(cell, over.current)) {
        return;
      }
      hide();
      over.current = cell;
      const found = cell && lookAt(cell);
      if (found && (found.note !== null || found.link !== null)) {
        timer.current = window.setTimeout(() => setShown(found), HOVER_MS);
      }
    },
    edit: (cell: Area) => {
      hide();
      setWritten(lookAt(cell));
    },
    /** Termina la nota que se escribe, si hay una: al perder el teclado queda escrita. */
    leave: () => field.current?.blur(),
    close: () => setWritten(null),
  };
}

const covers = (seen: Area, { top, left, bottom, right }: Area) =>
  top <= seen.bottom && bottom >= seen.top && left <= seen.right && right >= seen.left;
