// Lo que se escribe en una celda y cómo cambia con cada tecla. Sin React.
// Medido en Excel: "elegir", "flechas", "hojas" y "teclas" de tests/fixtures/excel_helps.json.
import { sheetPrefix } from "../../shared/references";
import { cycleFixed, fixedAt } from "./fixing";
import { placeReference, referenceTo, takesReference } from "./pointing";
import { selectionAt, type Cell, type Ground, type Selection } from "./selection";
import { withChoice, type Suggestion } from "./suggesting";

/** Dónde está el cursor: sobre la celda o en la barra de fórmulas. */
export type Place = "cell" | "bar";

/** Lo elegido en el editor; si empieza donde termina, es solo el cursor. */
export interface Span {
  start: number;
  end: number;
}

/** La referencia que se acaba de meter: otro clic, el arrastre o las flechas la cambian. */
export interface Pointed extends Span {
  sheet: number;
  selection: Selection;
  /** Cuántas veces se oprimió F4 desde la referencia suelta. */
  fixed: number;
  /** Después de dos puntos, las flechas estiran el rango. */
  stretches: boolean;
}

/** Lo que se está escribiendo, y dónde quedará. */
export interface Draft {
  text: string;
  place: Place;
  /** enter: se escribe encima de lo que había. edit: se corrige, y las flechas mueven el cursor. */
  mode: "enter" | "edit";
  sheet: number;
  cell: Cell;
  caret: Span;
  /** A dónde hay que llevar el cursor. Es otro objeto cada vez que hay que llevarlo. */
  aim: Span | null;
  /** Dónde estaba el cursor al abrirse la lista; si se mueve, se cierra. */
  listAt: number | null;
  /** Cuál de la lista está marcado. */
  picked: number;
  pointed: Pointed | null;
  /** La hoja donde quedará, si ya se fue a otra: desde ahí toda referencia lleva el nombre de la suya. */
  home: Ground | null;
  /** Se abrió una celda que no muestra su contenido: sin escribir nada, se queda como está. */
  isHidden: boolean;
}

/** El editor recién abierto, con el cursor al final. */
export function draftAt(
  sheet: number,
  cell: Cell,
  { text, place, mode }: Pick<Draft, "text" | "place" | "mode">,
): Draft {
  const caret = { start: text.length, end: text.length };
  const closed = {
    ...{ aim: null, listAt: null, picked: 0, pointed: null, home: null },
    isHidden: false,
  };
  return { text, place, mode, sheet, cell, caret, ...closed };
}

/** Tras teclear: si hay qué ofrecer, la lista se abre. */
export const typed = (draft: Draft, text: string, caret: Span): Draft => ({
  ...draft,
  text,
  caret,
  listAt: caret.start === caret.end ? caret.end : null,
  picked: 0,
  pointed: null,
});

/** Lo escrito cambió sin teclear: hay que llevar el cursor a su sitio. */
export const rewritten = (draft: Draft, text: string, caret: Span): Draft => ({
  ...typed(draft, text, caret),
  aim: caret,
  listAt: null,
});

/** El cursor se movió solo. Si sigue donde estaba, el mismo borrador. */
export function caretMoved(draft: Draft, caret: Span): Draft {
  const { caret: old, pointed, listAt } = draft;
  if (old.start === caret.start && old.end === caret.end) {
    return draft;
  }
  const stays = pointed !== null && pointed.end === caret.end;
  const isListed = listAt === caret.start && listAt === caret.end;
  return { ...draft, caret, pointed: stays ? pointed : null, listAt: isListed ? listAt : null };
}

/** Si ahí cabe una referencia, o se está cambiando la que se acaba de meter. */
export const pointsAt = ({ text, caret, pointed }: Draft): boolean =>
  pointed !== null || takesReference(text, caret.start);

/** Desde dónde se señala en una hoja. own es la celda activa de ella. */
export function pointingFrom(draft: Draft, sheet: number, own: Cell, extend: boolean): Selection {
  const { pointed, cell } = draft;
  if (pointed?.sheet === sheet) {
    return pointed.selection;
  }
  // Con Mayús se estira siempre desde la celda que se escribe, también en otra hoja.
  return selectionAt(extend || sheet === draft.sheet ? cell : own);
}

/** Mete lo señalado en la fórmula. null si ahí no cabe. keeps conserva los $ que tenía. */
export function withReference(
  draft: Draft,
  ground: Ground,
  sheet: { index: number; name: string },
  selection: Selection,
  keeps = false,
): Draft | null {
  if (!pointsAt(draft)) {
    return null;
  }
  const before = draft.pointed;
  const { start, end } = before ?? draft.caret;
  const isSame = before?.sheet === sheet.index;
  const fixed = isSame && keeps ? before.fixed : 0;
  const stretches = isSame && before.stretches;
  const prefix = draft.home === null ? "" : sheetPrefix(sheet.name);
  const name = prefix + fixedAt(referenceTo(ground, selection, stretches), fixed);
  const written = placeReference(draft.text, start, end, name);
  const pointed = { start, end: written.end, sheet: sheet.index, selection, fixed, stretches };
  const caret = { start: written.end, end: written.end };
  return { ...rewritten(draft, written.text, caret), pointed };
}

/** Dos puntos tras señalar: C9 pasa a C9:C9, y las flechas mueven su segunda esquina. */
export function stretched(draft: Draft, ground: Ground, name: string): Draft {
  const { pointed } = draft;
  if (pointed === null) {
    return draft;
  }
  const from = { ...draft, pointed: { ...pointed, stretches: true } };
  return withReference(from, ground, { index: pointed.sheet, name }, pointed.selection) ?? draft;
}

/** F4: cambia los $ de lo que se acaba de señalar o de la referencia donde está el cursor. */
export function refixed(draft: Draft): Draft {
  const { text, caret, pointed } = draft;
  if (pointed === null) {
    const found = cycleFixed(text, caret.start, caret.end);
    return found === null ? { ...draft, listAt: null } : rewritten(draft, found.text, found);
  }
  const { start, end } = pointed;
  const fixed = (pointed.fixed + 1) % 4;
  const written = placeReference(text, start, end, fixedAt(text.slice(start, end), fixed));
  const next = rewritten(draft, written.text, { start: written.end, end: written.end });
  return { ...next, pointed: { ...pointed, end: written.end, fixed } };
}

/** F2: de escribir encima a corregir, y al revés. */
export const toggled = (draft: Draft): Draft => ({
  ...draft,
  mode: draft.mode === "enter" ? "edit" : "enter",
  listAt: null,
  pointed: null,
});

/** Lleva la fórmula a medias a otra hoja: se sigue escribiendo en la barra. */
export const travelling = (draft: Draft, ground: Ground): Draft => ({
  ...draft,
  place: "bar",
  aim: { ...draft.caret },
  listAt: null,
  home: draft.home ?? ground,
});

/** Lo elegido de la lista, ya escrito. */
export function withPicked(draft: Draft, list: Suggestion, index: number): Draft {
  const choice = list.choices[index];
  const { text, caret } = withChoice(draft.text, list, choice);
  const next = rewritten(draft, text, { start: caret, end: caret });
  // Tras la arroba siguen las columnas.
  return choice.insert === "@" ? { ...next, listAt: caret } : next;
}
