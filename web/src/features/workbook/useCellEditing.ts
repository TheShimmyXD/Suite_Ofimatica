import { useEffect, useState } from "react";
import { RefusedEntry, workbookApi } from "../../api/client";
import type { ApiSession, CellEntry, Edited } from "../../api/types";
import { validationApi, type AlertView } from "../../api/validation";
import { canSelect, steppedBy, steppedCell, tabbedCell, whyLocked } from "../protection/freeCells";
import type { Alerts } from "../validation/useAlert";
import {
  caretMoved,
  draftAt,
  pointingFrom,
  pointsAt,
  refixed,
  rewritten,
  stretched,
  toggled,
  travelling,
  typed,
  withPicked,
  withReference,
  type Draft,
  type Place,
  type Span,
} from "./drafting";
import { actionOf, type Action, type Keystroke } from "./keys";
import type { Hit } from "./panes";
import {
  activeCell,
  areaSelection,
  isWhole,
  movedBy,
  pointed,
  rangeOf,
  reached,
  selectionAt,
  same,
  widened,
  within,
  type Cell,
  type Movement,
} from "./selection";
import { useFormulaHelps } from "./useFormulaHelps";
import { useSelection } from "./useSelection";
import type { Workbook } from "./useWorkbook";

/** Lo elegido en la hoja y lo que se escribe en ella. alerts muestra por qué no se admite. */
export function useCellEditing(workbook: Workbook, alerts: Alerts) {
  const { book, sheet, revision, readEntry, change } = workbook;
  const tabs = book?.tabs;
  const [draft, setDraft] = useState<Draft | null>(null);
  const [entry, setEntry] = useState<(CellEntry & { of: string }) | null>(null);

  const index = sheet?.index ?? -1;
  // Lo que señala la fórmula, si es de esta hoja.
  const aimed = draft?.pointed?.sheet === index ? draft.pointed.selection : null;
  const chosen = useSelection(workbook, aimed);
  const { ground, selection, markOf, markNow, select, focusSheet, move } = chosen;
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

  // El cursor va donde lo dejó la última tecla. Corre después de que la hoja o la barra tomen el foco.
  const aim = draft?.aim;
  useEffect(() => {
    const field = document.activeElement;
    if (aim && field instanceof HTMLTextAreaElement) {
      field.setSelectionRange(aim.start, aim.end);
    }
  }, [aim]);

  const { helps, listOf } = useFormulaHelps(workbook, draft);

  /** Lo que se escribe, con el cursor donde está ahora mismo. */
  const typing = () => draft && withCaretSeen(draft);

  /** Si se estaba señalando en otra hoja, vuelve a la de la celda. */
  const comeBack = () => {
    if (draft !== null && draft.sheet !== index) {
      void workbook.choose(draft.sheet);
    }
  };

  const [writes, setWrites] = useState(0);

  /** Escribe en su celda: lo tecleado, lo mismo tras aceptar el aviso, o un elemento de su lista. */
  const write = async (from: Draft, how: "typed" | "accepted" | "picked"): Promise<boolean> => {
    const { sheet: on, cell, text } = from;
    setWrites((count) => count + 1);
    const refused: { alert: AlertView | null } = { alert: null };
    const edited = await change(async (api) => {
      try {
        return how === "picked"
          ? await validationApi.pick(api, on, cell.row, cell.column, text)
          : await workbookApi.edit(api, on, cell.row, cell.column, text, how === "accepted");
      } catch (reason) {
        if (!(reason instanceof RefusedEntry)) {
          throw reason;
        }
        refused.alert = reason.alert;
        return null;
      }
    });
    if (edited !== null) {
      return true;
    }
    // Vuelve a quedar en el editor, también mientras se responde el aviso.
    const reopen = (start: number) =>
      setDraft({ ...rewritten(from, text, { start, end: text.length }), mode: "edit" });
    const landed = markNow(on);
    const back = selectionAt(cell);
    select(back, on);
    reopen(text.length);
    const answer = refused.alert && (await alerts.ask(refused.alert));
    if (answer === "retry") {
      reopen(0);
    } else if (answer !== null) {
      setDraft(null);
      const isSame = markNow(on) === back;
      select(answer === "cancel" ? { ...back } : isSame ? landed : markNow(on), on);
    }
    return answer === "accept" && write(from, "accepted");
  };

  /**
   * Deja lo escrito en su celda, o lo elegido de su lista. false si no quedó: no se admitió, y
   * vuelve al editor salvo que se cancele.
   */
  const finish = async (picked?: string): Promise<boolean> => {
    if (draft === null) {
      return true;
    }
    setDraft(null);
    comeBack();
    if (draft.isHidden && draft.text === "" && picked === undefined) {
      return true;
    }
    return write(
      { ...draft, text: picked ?? draft.text },
      picked === undefined ? "typed" : "picked",
    );
  };

  const cancel = () => {
    setDraft(null);
    comeBack();
    workbook.clearError();
  };

  /** Si la celda está bloqueada: lo dice y devuelve el teclado a la hoja, como Excel con la primera tecla. */
  const isStopped = (): boolean => {
    const why = ground && whyLocked(ground, active);
    if (why !== null) {
      focusSheet();
      alerts.warn(why);
    }
    return why !== null;
  };

  /** Abre el editor con lo que tiene la celda; si ya estaba abierto en otro sitio, lo lleva. */
  const begin = async (place: Place) => {
    if (draft !== null) {
      if (draft.place !== place) {
        setDraft({ ...draft, place, mode: "edit", listAt: null, pointed: null });
      }
      return;
    }
    if (isStopped()) {
      return;
    }
    const found = entry?.of === wanted ? entry : await readEntry(index, active);
    if (found !== null) {
      const { text, is_hidden: isHidden = false } = found;
      const opened = { ...draftAt(index, active, { text, place, mode: "edit" }), isHidden };
      // Con un clic en la barra, el cursor queda donde cayó.
      setDraft(place === "bar" ? opened : { ...opened, aim: opened.caret });
    }
  };

  /** Lo que se teclea. Sin editor abierto, se escribe encima de lo que había. */
  const type = (text: string, place: Place, caret: Span) => {
    if (draft === null && isStopped()) {
      return;
    }
    setDraft(typed(draft ?? draftAt(index, active, { text, place, mode: "enter" }), text, caret));
  };

  /** Un clic en lo escrito es para corregirlo: las flechas ya no señalan ni se van. */
  const correct = () => {
    if (draft?.mode === "enter") {
      setDraft({ ...draft, mode: "edit" });
    }
  };

  /** El cursor se movió con el ratón o con las teclas del editor. */
  const followCaret = () => {
    // React avisa en la misma tecla que ya pudo cambiar o cerrar el borrador: vale el último.
    setDraft((last) => last && withCaretSeen(last));
  };

  /** Mete un salto donde está el cursor, que queda después de él y a la vista. */
  const breakLine = () => {
    const field = document.activeElement;
    if (draft === null || !(field instanceof HTMLTextAreaElement)) {
      return;
    }
    field.setRangeText("\n", field.selectionStart, field.selectionEnd, "end");
    type(field.value, draft.place, { start: field.selectionStart, end: field.selectionEnd });
    // La barra muestra una sola línea: la del cursor.
    const line = field.value.slice(0, field.selectionStart).split("\n").length - 1;
    field.scrollTop = line * field.clientHeight;
  };

  const advance = (down: number, right: number, picked?: string) => {
    // Desde otra hoja se avanza en la de la celda.
    const [on, land] = [draft?.sheet ?? index, draft?.home ?? ground];
    if (land === null) {
      return;
    }
    void finish(picked);
    const { tabStart } = on === index ? selection : markOf(on);
    const from = draft?.cell ?? active;
    if (right !== 0) {
      const next = selectionAt(tabbedCell(land, from, right));
      select({ ...next, tabStart: tabStart ?? from.column }, on);
    } else {
      const start = { row: from.row, column: tabStart ?? from.column };
      select(selectionAt(steppedCell(land, start, down, 0)), on);
    }
  };

  /** Deja lo escrito y se mueve desde su celda. */
  const leave = (by: Movement) => {
    if (draft === null) {
      return;
    }
    void finish();
    if (draft.sheet === index) {
      void move(by, selectionAt(draft.cell));
    } else if (by.do === "move" && draft.home !== null) {
      select(steppedBy(draft.home, selectionAt(draft.cell), by), draft.sheet);
    }
  };

  const here = { index, name: tabs?.find((tab) => tab.index === index)?.name ?? "" };

  /** Mueve lo que señala la fórmula, o empieza a señalar. */
  const pointBy = async (now: Draft, asked: Movement) => {
    if (ground === null) {
      return;
    }
    const isSame = now.pointed?.sheet === index;
    const extend = asked.extend || (isSame && now.pointed?.stretches === true);
    const by = { ...asked, extend };
    const from = pointingFrom(now, index, activeCell(merged, selection), extend);
    if (by.do !== "jump") {
      setDraft(withReference(now, ground, here, movedBy(ground, from, by), extend) ?? now);
      return;
    }
    const start = extend ? from.corner : activeCell(merged, from);
    const edge = await workbook.readEdge(index, start, by.down, by.right);
    if (edge !== null) {
      const next = reached(from, edge, extend);
      // Mientras llegaba el borde se pudo seguir escribiendo.
      setDraft((last) =>
        last?.text === now.text ? withReference(last, ground, here, next, extend) : last,
      );
    }
  };

  const widen = (now: Draft, byColumns: boolean) => {
    if (ground !== null && now.pointed !== null) {
      const next = widened(merged, now.pointed.selection, byColumns);
      setDraft(withReference(now, ground, here, next, true) ?? now);
    }
  };

  /** A otra hoja. Si la fórmula espera una referencia, va con ella; si no, queda escrita. */
  const choose = async (next: number) => {
    const now = typing();
    if (now !== null && ground !== null && pointsAt(now)) {
      setDraft(travelling(now, ground));
      await workbook.choose(next);
    } else if (await finish()) {
      await workbook.choose(next);
    }
  };

  const chooseBeside = (by: 1 | -1) => {
    const shown = (tabs ?? []).filter((tab) => tab.has_cells).map((tab) => tab.index);
    const next = shown[shown.indexOf(index) + by];
    if (next !== undefined) {
      void choose(next);
    }
  };

  /** Alt+=: propone una suma, o la escribe si se eligieron varias celdas. */
  const sum = async () => {
    const range = rangeOf(merged, selection);
    const found = await workbook.autoSum(index, range, active);
    if (found === null) {
      return;
    }
    if (!same(found.selection, range)) {
      select(areaSelection(found.selection));
    }
    if (found.draft !== null) {
      const { row: on, column: at, text, start, end, pointed: area } = found.draft;
      const opened = draftAt(
        index,
        { row: on, column: at },
        { text, place: "cell", mode: "enter" },
      );
      const caret = { start, end };
      const extra = { sheet: index, fixed: 0, stretches: false };
      setDraft({
        ...rewritten(opened, text, caret),
        pointed: area && { ...caret, ...extra, selection: areaSelection(area) },
      });
    }
  };

  /** Mete en la fórmula lo marcado en la lista. */
  const insert = (now = typing(), picked = now?.picked ?? 0) => {
    const list = now && listOf(now);
    if (list) {
      setDraft(withPicked(now, list, picked));
    }
  };

  /** Lo que solo pasa mientras se escribe. */
  const pressTyping = (now: Draft, action: Action) => {
    switch (action.do) {
      case "point":
        void pointBy(now, action.by);
        break;
      case "leave":
        leave(action.by);
        break;
      case "pick": {
        const last = (listOf(now)?.choices.length ?? 1) - 1;
        setDraft({ ...now, picked: Math.min(Math.max(now.picked + action.by, 0), last) });
        break;
      }
      case "insert":
        insert(now);
        break;
      case "unlist":
        setDraft({ ...now, listAt: null });
        break;
      case "edit":
        setDraft(toggled(now));
        break;
      case "fix":
        setDraft(refixed(now));
        break;
      case "stretch":
        if (ground !== null) {
          setDraft(stretched(now, ground, here.name));
        }
        break;
      case "widen":
        widen(now, action.byColumns);
        break;
      case "break":
        breakLine();
        break;
      case "sum":
      case "stay":
        void finish();
        break;
      case "cancel":
        cancel();
    }
  };

  /** Devuelve si la tecla era de la hoja. page son las filas que caben en la vista. */
  const press = (stroke: Keystroke, page: number): boolean => {
    const now = typing();
    const isPointing = now !== null && now.pointed !== null;
    const state = now && {
      mode: now.mode,
      isListing: listOf(now) !== null,
      canPoint: pointsAt(now),
      isPointing,
    };
    const action = actionOf(stroke, state, page);
    if (action === null) {
      if (isPointing && stroke.key === "Delete") {
        // Al final no borra nada, pero deja de señalar.
        setDraft({ ...now, pointed: null });
      }
      return false;
    }
    if (action.do === "advance") {
      advance(action.down, action.right);
    } else if (action.do === "sheet") {
      chooseBeside(action.by);
    } else if (now !== null) {
      pressTyping(now, action);
    } else {
      pressSheet(action);
    }
    return true;
  };

  /** Lo que hacen las teclas con el editor cerrado. */
  const pressSheet = (action: Action) => {
    switch (action.do) {
      case "move":
      case "jump":
      case "home":
        void move(action);
        break;
      case "edit":
        void begin("cell");
        break;
      case "rewrite":
        type("", "cell", { start: 0, end: 0 });
        break;
      case "erase":
        setWrites((count) => count + 1);
        void change((api) => workbookApi.clear(api, index, rangeOf(merged, selection)));
        break;
      case "sum":
        void sum();
    }
  };

  /** Un clic en la hoja, o hasta dónde se arrastra. false si la hoja no deja elegir eso. */
  const point = (hit: Hit, extend: boolean): boolean => {
    if (ground === null) {
      return false;
    }
    const now = typing();
    if (now === null || !pointsAt(now)) {
      void finish();
      // En otra hoja, el clic solo deja la fórmula y vuelve a la suya.
      const next = pointed(ground, selection, hit, extend);
      const isAllowed = canSelect(ground, next);
      if (isAllowed && (now === null || now.sheet === index)) {
        select(next);
      }
      return isAllowed;
    }
    const before = now.pointed?.sheet === index ? now.pointed.selection : null;
    const next = pointed(ground, before ?? selection, hit, extend && before !== null);
    setDraft(withReference(now, ground, here, next, extend) ?? now);
    return true;
  };

  /** Cambia el libro y lleva la vista a lo que cambió, aunque esté en otra hoja. */
  const travel = async (order: (api: ApiSession) => Promise<Edited | null>): Promise<boolean> => {
    const edited = await change(order);
    if (edited === null || edited.sheet === null || edited.area === null) {
      return edited !== null;
    }
    // Si el libro es otro, su hoja ya está a la vista.
    if (edited.sheet !== index && edited.book === null) {
      await workbook.choose(edited.sheet);
    }
    select({ ...areaSelection(edited.area), whole: isWhole(edited.area) }, edited.sheet);
    return true;
  };

  /** Lleva a lo escrito en el cuadro de nombres. false si no lleva a nada. */
  const goTo = async (text: string): Promise<boolean> => {
    const from = draft?.sheet ?? index;
    const place = (await finish()) ? await workbook.findPlace(from, text) : null;
    if (place === null) {
      return false;
    }
    if (place.sheet !== from) {
      await workbook.choose(place.sheet);
    }
    select({ ...areaSelection(place.area), whole: place.whole }, place.sheet);
    return true;
  };

  return {
    /** Lo que ofrece la hoja, con sus medidas al 100 %; null sin hoja. */
    ground,
    active,
    selection,
    range: rangeOf(merged, selection),
    /** Lo que señala la referencia recién metida en la fórmula. */
    referred: ground && aimed ? rangeOf(merged, within(ground, aimed)) : null,
    /** Hasta dónde llega lo señalado: tiene que verse. */
    aimed,
    draft,
    /** Lo que se escribe en una celda de esta hoja; null si es de otra o no se escribe. */
    written: draft?.sheet === index ? draft.text : null,
    /** Cuántas veces se escribió o se borró: como en Excel, eso suelta lo copiado. */
    writes,
    helps,
    insert: (picked: number) => insert(typing(), picked),
    pick: (picked: number) => draft && setDraft({ ...draft, picked }),
    followCaret,
    correct,
    text: draft?.text ?? entry?.text ?? "",
    /** El estilo de la celda activa. Mientras llega el nuevo sigue el anterior: así no parpadea. */
    style: entry?.style ?? 0,
    note: draft === null && entry?.of === wanted ? entry.note : null,
    /** La validación de la celda activa: la flecha de su lista y su mensaje. */
    rule: (entry?.of === wanted && entry.rule) || null,
    /** Escribe en la celda activa lo elegido de su lista, sin moverse. */
    put: (text: string) => {
      if (isStopped()) {
        return;
      }
      setDraft(null);
      void write(draftAt(index, active, { text, place: "cell", mode: "enter" }), "picked");
    },
    /** Lo mismo cuando ya se escribía, y se mueve como con Enter o Tab. */
    complete: advance,
    /** Cierra la lista que se abrió al escribir. */
    closeList: () => draft && setDraft({ ...draft, listAt: null }),
    begin,
    type,
    press,
    point,
    finish: () => finish(),
    goTo,
    select,
    focusSheet,
    undo: async () => draft === null && (await travel(workbookApi.undo)),
    redo: async () => draft === null && (await travel(workbookApi.redo)),
    /** Un cambio del libro entero, con lo que se escribía ya en su celda. false si no se pudo. */
    restructure: async (order: (api: ApiSession) => Promise<Edited | null>) =>
      (await finish()) && (await travel(order)),
    /** false si lo escrito no se admitió o no se pudo guardar. */
    save: async () => (await finish()) && (await workbook.save()),
    choose,
  };
}

/** El borrador con el cursor que tiene el campo donde se escribe, si ya muestra su texto. */
function withCaretSeen(draft: Draft): Draft {
  const field = document.activeElement;
  return field instanceof HTMLTextAreaElement && field.value === draft.text
    ? caretMoved(draft, { start: field.selectionStart, end: field.selectionEnd })
    : draft;
}

export type CellEditing = ReturnType<typeof useCellEditing>;
