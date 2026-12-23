// Las notas y los enlaces de una hoja: cuál tiene cada celda y dónde va su caja. Sin React.
import type { Area, Drawing, LinkView, NoteView, SheetAnnotations } from "../../api/types";
import type { Cell } from "../workbook/selection";

/** Lo que Excel separa la caja de su celda: a la derecha, a la izquierda y hacia arriba. */
const GAP = 15;
const RISE = 10;
/** Lo que queda libre hasta el borde de la hoja cuando la caja se corre para caber. */
const MARGIN = 4;
const INK = "#000000";
/** El margen del texto en la caja, como el de una forma del libro. */
export const NOTE_PADDING = 4;

export const NO_ANNOTATIONS: SheetAnnotations = { notes: [], links: [], author: "", locked: null };

export const noteText = ({ runs }: NoteView): string => runs.map((run) => run.text).join("");

/** cell es la celda o su combinada: la nota está en la primera. */
export const noteAt = (notes: NoteView[], cell: Area): NoteView | null =>
  notes.find(({ row, column }) => row === cell.top && column === cell.left) ?? null;

const contains = ({ top, left, bottom, right }: Area, { row, column }: Cell): boolean =>
  top <= row && row <= bottom && left <= column && column <= right;

/** Si dos enlaces cubren la celda manda el último, como en el Python. */
export const linkAt = (links: LinkView[], cell: Cell): LinkView | null =>
  links.filter((link) => contains(link.area, cell)).at(-1) ?? null;

export const notesIn = (notes: NoteView[], area: Area): NoteView[] =>
  notes.filter((note) => contains(area, note));

/** Una nota que siempre se ve se pinta como una forma más de la hoja. */
export function pinnedDrawings(notes: NoteView[]): Drawing[] {
  return notes.flatMap((note) => {
    const { start, end, size, fill, runs } = note;
    if (!note.always_shown) {
      return [];
    }
    const corner = start ?? { row: note.row, column: note.column + 1, down: 0, right: GAP };
    return {
      start: corner,
      end: start === null ? null : end,
      size,
      shapes: [
        {
          kind: "rect",
          frame: { left: 0, top: 0, width: 1, height: 1 },
          radius: 0,
          degrees: 0,
          flip_across: false,
          flip_down: false,
          fill,
          gradient: null,
          outline: { width: 1, color: INK },
          picture: null,
          text: {
            paragraphs: paragraphsOf(runs),
            anchor: "t",
            margins: [NOTE_PADDING, NOTE_PADDING, NOTE_PADDING, NOTE_PADDING],
            wrap: true,
            clips: [true, true],
          },
        },
      ],
    };
  });
}

function paragraphsOf(runs: NoteView["runs"]) {
  const pieces = runs.map((run) => ({
    ...run,
    underline: run.underline !== null,
    color: run.color ?? INK,
  }));
  return [{ runs: splitLines(pieces), align: "l", size: runs[0]?.size ?? 12 }];
}

/** En una forma, cada salto de línea es un tramo aparte. */
const splitLines = <T extends { text: string }>(runs: T[]): T[] =>
  runs.flatMap((run) =>
    run.text
      .split(/(\n)/)
      .filter((text) => text !== "")
      .map((text) => ({ ...run, text })),
  );

export interface Place {
  left: number;
  top: number;
  width: number;
  height: number;
}

/**
 * Dónde se muestra la caja al pasar el ratón: junto a su celda y sin salirse de lo que se ve.
 * Todo va en píxeles de la pantalla; scale es el zoom.
 */
export function placeBeside(
  cell: Place,
  size: [number, number],
  room: Place,
  scale: number,
): Place {
  const [width, height] = size;
  const fit = (start: number, length: number, from: number, whole: number) =>
    Math.max(Math.min(start, from + whole - length - MARGIN), from + MARGIN);
  const right = cell.left + cell.width + GAP * scale;
  const isIn = right + width + MARGIN <= room.left + room.width;
  const left = isIn ? right : cell.left - GAP * scale - width;
  return {
    left: fit(left, width, room.left, room.width),
    top: fit(cell.top - RISE * scale, height, room.top, room.height),
    width,
    height,
  };
}
