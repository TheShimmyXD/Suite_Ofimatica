import { useEffect, useLayoutEffect, useMemo, useState } from "react";
import { workbookApi } from "../../api/client";
import type { ApiSession, CellEntry, Edited } from "../../api/types";
import { axesOf } from "./axis";
import { actionOf, type Keystroke } from "./keys";
import type { Hit } from "./panes";
import { placeReference, referenceTo, takesReference } from "./pointing";
import {
  activeCell,
  moved,
  pointed,
  rangeOf,
  reaching,
  selectionAt,
  within,
  type Cell,
  type Ground,
  type Selection,
} from "./selection";
import type { Workbook } from "./useWorkbook";

/** Dónde está el cursor: sobre la celda o en la barra de fórmulas. */
export type Place = "cell" | "bar";

/** Lo que se está escribiendo, y dónde quedará. */
export interface Draft {
  text: string;
  place: Place;
  /** enter: se escribe encima de lo que había. edit: se corrige, y las flechas mueven el cursor. */
  mode: "enter" | "edit";
  sheet: number;
  cell: Cell;
  /** La referencia que se acaba de meter con el ratón: otro clic o el arrastre la cambian. */
  pointed?: Pointed;
}

interface Pointed {
  start: number;
  end: number;
  selection: Selection;
}

const START = selectionAt({ row: 1, column: 1 });

/** Lo elegido en la hoja y lo que se escribe en ella. */
export function useCellEditing(workbook: Workbook) {
  const { book, sheet, revision, readEntry, change } = workbook;
  // Lo elegido en cada hoja, por su clave: sigue siendo de ella aunque cambie de posición.
  const [marks, setMarks] = useState<Record<string, Selection>>({});
  const [draft, setDraft] = useState<Draft | null>(null);
  const [entry, setEntry] = useState<(CellEntry & { of: string }) | null>(null);

  const index = sheet?.index ?? -1;
  const layout = sheet?.layout;
  const usual = useMemo<Ground | null>(
    () => (layout ? { ...axesOf(layout), merged: layout.merged } : null),
    [layout],
  );
  const chosen = marks[sheet?.key ?? ""] ?? START;
  const wide = usual && reaching(usual, chosen);
  // Mientras ofrezca lo mismo es la misma: así la hoja no se pinta entera a cada paso.
  const [lastRow, lastColumn] = [wide?.rows.count, wide?.columns.count];
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const ground = useMemo(() => wide, [usual, lastRow, lastColumn]);
  const selection = useMemo(() => (ground ? within(ground, chosen) : chosen), [ground, chosen]);
  const merged = ground?.merged ?? [];
  // Con el editor abierto manda su celda: es donde quedará lo escrito.
  const { row, column } = draft?.sheet === index ? draft.cell : activeCell(merged, selection);
  const active: Cell = { row, column };

  // Lo que muestra la barra es de esta celda y de esta versión del libro.
  const wanted = `${revision}:${index}:${row}:${column}`;
  useEffect(() => {
    if (index < 0) {
      return;
    }
    let left = false;
    void readEntry(index, { row, column }).then((found) => {
      if (found !== null && !left) {
        setEntry({ ...found, of: wanted });
      }
    });
    return () => {
      left = true;
    };
  }, [readEntry, book, index, row, column, wanted]);

  // Tras meter una referencia, el cursor queda justo después de ella.
  const caret = draft?.pointed?.end;
  useLayoutEffect(() => {
    const field = document.activeElement;
    if (caret !== undefined && field instanceof HTMLTextAreaElement) {
      field.setSelectionRange(caret, caret);
    }
  }, [caret, draft?.text]);

  const mark = (on: number, next: (old: Selection) => Selection) => {
    const key = workbook.keyOf(on);
    setMarks((now) => ({ ...now, [key]: next(now[key] ?? START) }));
  };
  const select = (next: Selection, on = index) => mark(on, () => next);
  /** Lo mismo, elegido otra vez: así el teclado vuelve a la hoja. */
  const focusSheet = () => mark(index, (old) => ({ ...old }));

  /** Deja lo escrito en su celda. false si no se admitió: vuelve a quedar en el editor. */
  const finish = async (): Promise<boolean> => {
    if (draft === null) {
      return true;
    }
    const { sheet: on, cell, text } = draft;
    setDraft(null);
    const edited = await change((api) => workbookApi.edit(api, on, cell.row, cell.column, text));
    if (edited === null) {
      select(selectionAt(cell), on);
      setDraft({ ...draft, mode: "edit", pointed: undefined });
    }
    return edited !== null;
  };

  const cancel = () => {
    setDraft(null);
    workbook.clearError();
  };

  /** Abre el editor con lo que tiene la celda; si ya estaba abierto, lleva el cursor. */
  const begin = async (place: Place) => {
    if (draft !== null) {
      setDraft({ ...draft, place, mode: "edit" });
      return;
    }
    const found = entry?.of === wanted ? entry : await readEntry(index, active);
    if (found !== null) {
      setDraft({ text: found.text, place, mode: "edit", sheet: index, cell: active });
    }
  };

  /** Lo que se teclea. Sin editor abierto, se escribe encima de lo que había. */
  const type = (text: string, place: Place) =>
    setDraft(
      draft
        ? { ...draft, text, pointed: undefined }
        : { text, place, mode: "enter", sheet: index, cell: active },
    );

  /** Mete un salto donde está el cursor, que queda después de él y a la vista. */
  const breakLine = () => {
    const field = document.activeElement;
    if (draft === null || !(field instanceof HTMLTextAreaElement)) {
      return;
    }
    field.setRangeText("\n", field.selectionStart, field.selectionEnd, "end");
    type(field.value, draft.place);
    // La barra muestra una sola línea: la del cursor.
    const line = field.value.slice(0, field.selectionStart).split("\n").length - 1;
    field.scrollTop = line * field.clientHeight;
  };

  const advance = (down: number, right: number) => {
    if (ground === null) {
      return;
    }
    void finish();
    if (right !== 0) {
      const tabStart = selection.tabStart ?? column;
      select({ ...selectionAt(moved(ground, active, 0, right)), tabStart });
    } else {
      select(selectionAt(moved(ground, { row, column: selection.tabStart ?? column }, down, 0)));
    }
  };

  const move = (down: number, right: number, extend: boolean) => {
    if (ground === null) {
      return;
    }
    select(
      extend
        ? { anchor: selection.anchor, corner: moved(ground, selection.corner, down, right) }
        : selectionAt(moved(ground, active, down, right)),
    );
  };

  const jump = async (down: number, right: number, extend: boolean) => {
    const from = extend ? selection.corner : active;
    const edge = await workbook.readEdge(index, from, down, right);
    if (edge === null || ground === null) {
      return;
    }
    // La ventana ofrece pocas filas y columnas después de lo usado, no las de toda la hoja.
    const corner = {
      row: Math.min(edge.row, ground.rows.count),
      column: Math.min(edge.column, ground.columns.count),
    };
    select(extend ? { anchor: selection.anchor, corner } : selectionAt(corner));
  };

  /** Devuelve si la tecla era de la hoja. page son las filas que caben en la vista. */
  const press = (stroke: Keystroke, page: number): boolean => {
    const action = actionOf(stroke, draft, page);
    switch (action?.do) {
      case undefined:
        return false;
      case "move":
        move(action.down, action.right, action.extend);
        break;
      case "jump":
        void jump(action.down, action.right, action.extend);
        break;
      case "advance":
        advance(action.down, action.right);
        break;
      case "home": {
        const start = { row: action.toTop ? 1 : row, column: 1 };
        select(action.extend ? { anchor: selection.anchor, corner: start } : selectionAt(start));
        break;
      }
      case "edit":
        void begin(draft?.place ?? "cell");
        break;
      case "rewrite":
        type("", "cell");
        break;
      case "erase":
        void change((api) => workbookApi.clear(api, index, rangeOf(merged, selection)));
        break;
      case "break":
        breakLine();
        break;
      case "cancel":
        cancel();
    }
    return true;
  };

  /** Mete en la fórmula lo que se señala. false si ahí no cabe una referencia. */
  const refer = (ground: Ground, hit: Hit, extend: boolean): boolean => {
    const field = document.activeElement;
    if (draft === null || !(field instanceof HTMLTextAreaElement)) {
      return false;
    }
    const { text, pointed: before } = draft;
    const start = before?.start ?? field.selectionStart;
    if (before === undefined && !takesReference(text, start)) {
      return false;
    }
    const next = pointed(ground, before?.selection ?? selection, hit, extend && !!before);
    const name = referenceTo(ground, next);
    const written = placeReference(text, start, before?.end ?? field.selectionEnd, name);
    setDraft({ ...draft, ...written, pointed: { start, end: written.end, selection: next } });
    return true;
  };

  /** Un clic en la hoja, o hasta dónde se arrastra. */
  const point = (hit: Hit, extend: boolean) => {
    if (ground !== null && !refer(ground, hit, extend)) {
      void finish();
      select(pointed(ground, selection, hit, extend));
    }
  };

  /** Cambia el libro y lleva la vista a lo que cambió, aunque esté en otra hoja. */
  const travel = async (order: (api: ApiSession) => Promise<Edited>) => {
    const edited = await change(order);
    if (edited === null || edited.sheet === null || edited.area === null) {
      return;
    }
    // Si el libro es otro, su hoja ya está a la vista.
    const isRebuilt = edited.book !== null;
    if (edited.sheet !== index && !isRebuilt) {
      await workbook.choose(edited.sheet);
    }
    const { top, left, bottom, right } = edited.area;
    const [anchor, corner] = [
      { row: top, column: left },
      { row: bottom, column: right },
    ];
    select({ anchor, corner, whole: isRebuilt }, edited.sheet);
  };

  /** Lleva a lo escrito en el cuadro de nombres. false si no lleva a nada. */
  const goTo = async (text: string): Promise<boolean> => {
    const place = (await finish()) ? await workbook.findPlace(index, text) : null;
    if (place === null) {
      return false;
    }
    if (place.sheet !== index) {
      await workbook.choose(place.sheet);
    }
    const { top, left, bottom, right } = place.area;
    const [anchor, corner] = [
      { row: top, column: left },
      { row: bottom, column: right },
    ];
    select({ anchor, corner, whole: place.whole }, place.sheet);
    return true;
  };

  return {
    /** Lo que ofrece la hoja, con sus medidas al 100 %; null sin hoja. */
    ground,
    active,
    selection,
    range: rangeOf(merged, selection),
    /** Lo que señala la referencia recién metida en la fórmula. */
    referred: draft?.pointed ? rangeOf(merged, draft.pointed.selection) : null,
    draft,
    text: draft?.text ?? entry?.text ?? "",
    /** El estilo de la celda activa. Mientras llega el nuevo sigue el anterior: así no parpadea. */
    style: entry?.style ?? 0,
    note: draft === null && entry?.of === wanted ? entry.note : null,
    begin,
    type,
    press,
    point,
    finish,
    goTo,
    focusSheet,
    undo: async () => draft === null && (await travel(workbookApi.undo)),
    redo: async () => draft === null && (await travel(workbookApi.redo)),
    /** Inserta o borra filas, columnas u hojas, con lo que se escribía ya en su celda. */
    restructure: async (order: (api: ApiSession) => Promise<Edited>) => {
      if (await finish()) {
        await travel(order);
      }
    },
    /** false si lo escrito no se admitió o no se pudo guardar. */
    save: async () => (await finish()) && (await workbook.save()),
    choose: async (next: number) => {
      if (await finish()) {
        await workbook.choose(next);
      }
    },
  };
}

export type CellEditing = ReturnType<typeof useCellEditing>;
