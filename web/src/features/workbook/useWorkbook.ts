import { useCallback, useEffect, useRef, useState } from "react";
import { ProtectedSheet, workbookApi } from "../../api/client";
import { waitForSession } from "../../api/session";
import type {
  ApiSession,
  Area,
  BookView,
  CellEntry,
  Edited,
  EditState,
  FormatChoices,
  Place,
  SheetAnnotations,
  SheetLayout,
  StyleView,
  SummaryView,
} from "../../api/types";
import { NO_ANNOTATIONS } from "../annotations/notes";
import { CellStore } from "./cellStore";
import { PictureStore } from "./pictureStore";
import type { Cell } from "./selection";
import { keysAfter, type SheetKeys } from "./sheetKeys";

export interface OpenSheet {
  index: number;
  /** La misma aunque la hoja cambie de posición o de nombre, y distinta en cada libro que se abre. */
  key: string;
  layout: SheetLayout;
  annotations: SheetAnnotations;
  store: CellStore;
  /** Las mismas para todas las hojas del libro. */
  pictures: PictureStore;
}

type Order<T> = (api: ApiSession) => Promise<T>;

const UNTOUCHED: EditState = { unsaved: false, can_undo: false, can_redo: false };
const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** Los nombres de todas las hojas, también las ocultas. */
const namesOf = (book: BookView | null) =>
  book === null ? [] : [...book.tabs, ...book.hidden].map((tab) => tab.name);

const picturesOf = (api: ApiSession) =>
  new PictureStore(async (part) => createImageBitmap(await workbookApi.image(api, part)));

/** Unas notas dañadas no impiden ver la hoja: no se muestran ni se cambian, y se dice por qué. */
const annotationsOf = (api: ApiSession, index: number): Promise<SheetAnnotations> =>
  workbookApi
    .annotations(api, index)
    .catch((reason: unknown) => ({ ...NO_ANNOTATIONS, locked: messageOf(reason) }));

/** El libro abierto, su hoja elegida y las órdenes de la pantalla. warn dice lo que no deja hacer una hoja protegida. */
export function useWorkbook(warn: (why: string) => void) {
  const [session, setSession] = useState<ApiSession | null>(null);
  const [book, setBook] = useState<BookView | null>(null);
  const [sheet, setSheet] = useState<OpenSheet | null>(null);
  const [styles, setStyles] = useState<StyleView[]>([]);
  const [choices, setChoices] = useState<FormatChoices | null>(null);
  const [state, setState] = useState(UNTOUCHED);
  // Sube con cada cambio del libro: lo que muestra la barra se vuelve a pedir.
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState<string | null>(null);
  // Lo último mostrado, para las órdenes que esperaron su turno: la pantalla pudo cambiar.
  const shown = useRef({
    sheet: null as OpenSheet | null,
    book: null as BookView | null,
    keys: new Map() as SheetKeys,
    styles: 0,
    state: UNTOUCHED,
  });
  // Cuántas claves de hoja se han hecho.
  const made = useRef(0);
  const turn = useRef<Promise<unknown>>(Promise.resolve());

  const fail = useCallback(
    (reason: unknown) =>
      reason instanceof ProtectedSheet ? warn(reason.message) : setError(messageOf(reason)),
    [warn],
  );
  const clearError = useCallback(() => setError(null), []);

  const showSheet = useCallback((next: OpenSheet | null) => {
    shown.current.sheet = next;
    setSheet(next);
  }, []);
  const showState = useCallback((next: EditState) => {
    shown.current.state = next;
    setState(next);
  }, []);
  const showBook = useCallback((next: BookView, keys: SheetKeys) => {
    shown.current.book = next;
    shown.current.keys = keys;
    setBook(next);
  }, []);
  const showStyles = useCallback((next: StyleView[]) => {
    shown.current.styles = next.length;
    setStyles(next);
  }, []);

  /** Las órdenes van en fila: lo que se teclea rápido llega en orden. null si falló. */
  const inTurn = useCallback(
    <T>(api: ApiSession, order: Order<T>): Promise<T | null> => {
      const done = turn.current
        .then(() => order(api))
        .catch((reason: unknown) => {
          fail(reason);
          return null;
        });
      turn.current = done;
      return done;
    },
    [fail],
  );

  /** La clave de una hoja por su posición de ahora. */
  const keyOf = useCallback(
    (index: number, book = shown.current.book, keys = shown.current.keys): string => {
      const name = book?.tabs.find((tab) => tab.index === index)?.name;
      return keys.get(name ?? "") ?? String(index);
    },
    [],
  );
  /** Las claves de las hojas de ese libro, que viene de before: null si es otro. */
  const keysFor = useCallback(
    (found: BookView, before: BookView | null): SheetKeys =>
      keysAfter(before ? shown.current.keys : new Map(), namesOf(before), namesOf(found), () => {
        made.current += 1;
        return `sheet${made.current}`;
      }),
    [],
  );

  const loadSheet = useCallback(
    async (
      api: ApiSession,
      index: number,
      pictures: PictureStore,
      key = keyOf(index),
    ): Promise<OpenSheet> => {
      const [layout, annotations] = await Promise.all([
        workbookApi.layout(api, index),
        annotationsOf(api, index),
      ]);
      const store: CellStore = new CellStore(
        (area) => workbookApi.cells(api, index, area),
        // La hoja que ya no se ve pudo quitarse mientras llegaban sus celdas.
        (reason) => shown.current.sheet?.store === store && fail(reason),
      );
      return { index, key, layout, annotations, store, pictures };
    },
    [fail, keyOf],
  );

  const show = useCallback(
    async (api: ApiSession, found: BookView) => {
      const first = found.tabs.find((tab) => tab.has_cells);
      const pictures = picturesOf(api);
      const keys = keysFor(found, null);
      const [next, looks, offered] = await Promise.all([
        first ? loadSheet(api, first.index, pictures, keyOf(first.index, found, keys)) : null,
        workbookApi.styles(api),
        workbookApi.formatChoices(api),
      ]);
      showBook(found, keys);
      setChoices(offered);
      showState(found.state);
      showStyles(looks);
      showSheet(next);
      clearError();
      // Las fórmulas que dependen del día se ponen al día con la hoja ya a la vista.
      const changed = await workbookApi.recalculate(api);
      if (changed.length > 0) {
        shown.current.sheet?.store.refresh();
      }
    },
    [loadSheet, keyOf, keysFor, showBook, showSheet, showState, showStyles, clearError],
  );

  useEffect(() => {
    let left = false;
    const start = async () => {
      const api = await waitForSession();
      if (left) {
        return;
      }
      setSession(api);
      const { book: current, requested } = await workbookApi.current(api);
      const found = requested === null ? current : await workbookApi.open(api, requested);
      if (found !== null && !left) {
        await inTurn(api, () => show(api, found));
      }
    };
    start().catch(fail);
    return () => {
      left = true;
    };
  }, [show, inTurn, fail]);

  /** Una orden del autor. Si sale bien, el error de la anterior ya no se muestra. */
  const command = useCallback(
    async <T>(order: Order<T>): Promise<T | null> =>
      session === null
        ? null
        : inTurn(session, async (api) => {
            const done = await order(api);
            clearError();
            return done;
          }),
    [session, inTurn, clearError],
  );

  /** Una pregunta que nadie hizo a mano: si sale bien, no quita el error que esté a la vista. */
  const ask = useCallback(
    async <T>(order: Order<T>): Promise<T | null> => session && inTurn(session, order),
    [session, inTurn],
  );

  /** Pone en la pantalla el libro que abre esa orden. */
  const load = useCallback(
    (order: Order<BookView>) => command(async (api) => show(api, await order(api))),
    [command, show],
  );
  const open = useCallback((path: string) => load((api) => workbookApi.open(api, path)), [load]);
  /** El mismo libro, que ahora se guarda en otro archivo. */
  const rename = useCallback(
    (found: BookView) => {
      showBook(found, shown.current.keys);
      showState(found.state);
    },
    [showBook, showState],
  );

  const choose = useCallback(
    (index: number) =>
      command(async (api) => {
        const pictures = shown.current.sheet?.pictures ?? picturesOf(api);
        showSheet(await loadSheet(api, index, pictures));
      }),
    [command, loadSheet, showSheet],
  );

  /** Pide otra vez solo lo que el cambio dejó viejo. */
  const refresh = useCallback(
    async (api: ApiSession, edited: Edited) => {
      if (edited.styles !== shown.current.styles) {
        showStyles(await workbookApi.styles(api));
      }
      const open = shown.current.sheet;
      if (edited.annotated && open !== null && edited.sheet === open.index) {
        showSheet({ ...open, annotations: await annotationsOf(api, open.index) });
      }
      const now = shown.current.sheet;
      if (now === null || !edited.sheets.includes(now.index)) {
        return;
      }
      const { area } = edited;
      const { rows, columns } = now.layout;
      if (
        edited.sheet === now.index &&
        area !== null &&
        (edited.resized || area.bottom > rows || area.right > columns)
      ) {
        showSheet({ ...now, layout: await workbookApi.layout(api, now.index) });
      }
      now.store.refresh();
    },
    [showSheet, showStyles],
  );

  /** Entraron o salieron filas, columnas u hojas: se vuelve a pedir todo y se muestra a la vez. */
  const rebuild = useCallback(
    async (api: ApiSession, found: BookView, index: number) => {
      const pictures = shown.current.sheet?.pictures ?? picturesOf(api);
      const keys = keysFor(found, shown.current.book);
      const [next, looks] = await Promise.all([
        loadSheet(api, index, pictures, keyOf(index, found, keys)),
        workbookApi.styles(api),
      ]);
      showBook(found, keys);
      showStyles(looks);
      showSheet(next);
    },
    [loadSheet, keyOf, keysFor, showBook, showSheet, showStyles],
  );

  /** Pone la pantalla al día con lo que cambió. */
  const showEdited = useCallback(
    async (api: ApiSession, edited: Edited) => {
      if (edited.book !== null && edited.sheet !== null) {
        await rebuild(api, edited.book, edited.sheet);
        showState(edited.state);
        setRevision((now) => now + 1);
        return;
      }
      showState(edited.state);
      setRevision((now) => now + 1);
      await refresh(api, edited);
    },
    [rebuild, refresh, showState],
  );

  /** Cambia el libro y pone la pantalla al día. null si no se pudo: el motivo queda a la vista. */
  const change = useCallback(
    (order: Order<Edited | null>) =>
      command(async (api) => {
        const edited = await order(api);
        if (edited !== null) {
          await showEdited(api, edited);
        }
        return edited;
      }),
    [command, showEdited],
  );

  /** Alt+=: propone una suma o la escribe. null si no se pudo. */
  const autoSum = useCallback(
    (index: number, area: Area, active: Cell) =>
      command(async (api) => {
        const found = await workbookApi.autoSum(api, index, area, active);
        if (found.edited !== null) {
          await showEdited(api, found.edited);
        }
        return found;
      }),
    [command, showEdited],
  );

  const save = useCallback(
    async () =>
      (await command(async (api) => {
        showState(await workbookApi.save(api, shown.current.sheet?.index ?? 0));
        return true;
      })) ?? false,
    [command, showState],
  );

  /** Lo que se pregunta de una hoja puede llegar a su turno cuando ella ya no está. */
  const isShown = useCallback((index: number) => shown.current.sheet?.index === index, []);

  /** Lo que se pregunta de una hoja: null si, al llegar el turno, ya no es la que se ve. */
  const askSheet = useCallback(
    <T>(index: number, order: Order<T>): Promise<T | null> =>
      ask(async (api) => (isShown(index) ? order(api) : null)),
    [ask, isShown],
  );

  const readEntry = useCallback(
    (index: number, { row, column }: Cell): Promise<CellEntry | null> =>
      askSheet(index, (api) => workbookApi.entry(api, index, row, column)),
    [askSheet],
  );

  const readEdge = useCallback(
    async (index: number, from: Cell, down: number, right: number): Promise<Cell | null> =>
      session && inTurn(session, (api) => workbookApi.edge(api, index, from, down, right)),
    [session, inTurn],
  );

  const readSummary = useCallback(
    (index: number, area: Area, active: Cell): Promise<SummaryView | null> =>
      askSheet(index, (api) => workbookApi.summary(api, index, area, active)),
    [askSheet],
  );

  /** null si lo escrito no lleva a nada: el motivo queda a la vista. */
  const findPlace = useCallback(
    (index: number, text: string): Promise<Place | null> =>
      command((api) => workbookApi.find(api, index, text)),
    [command],
  );

  /** Lo que hay ahora, aunque la pantalla no se haya vuelto a pintar. */
  const hasUnsaved = useCallback(() => shown.current.state.unsaved, []);

  return {
    ready: session !== null && session.port !== null,
    book,
    sheet,
    styles,
    choices,
    state,
    revision,
    error,
    command,
    ask,
    load,
    open,
    rename,
    choose,
    change,
    autoSum,
    save,
    askSheet,
    readEntry,
    readEdge,
    readSummary,
    findPlace,
    hasUnsaved,
    keyOf,
    clearError,
  };
}

export type Workbook = ReturnType<typeof useWorkbook>;
