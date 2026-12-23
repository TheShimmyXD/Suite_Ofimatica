import { useCallback, useEffect, useRef, useState } from "react";
import { workbookApi } from "../../api/client";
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
  SheetLayout,
  StyleView,
  SummaryView,
} from "../../api/types";
import { CellStore } from "./cellStore";
import { PictureStore } from "./pictureStore";
import type { Cell } from "./selection";

export interface OpenSheet {
  index: number;
  layout: SheetLayout;
  store: CellStore;
  /** Las mismas para todas las hojas del libro. */
  pictures: PictureStore;
}

type Order<T> = (api: ApiSession) => Promise<T>;

const UNTOUCHED: EditState = { unsaved: false, can_undo: false, can_redo: false };
const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error));

const picturesOf = (api: ApiSession) =>
  new PictureStore(async (part) => createImageBitmap(await workbookApi.image(api, part)));

/** El libro abierto, su hoja elegida y las órdenes de la pantalla. */
export function useWorkbook() {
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
  const shown = useRef({ sheet: null as OpenSheet | null, styles: 0, state: UNTOUCHED });
  const turn = useRef<Promise<unknown>>(Promise.resolve());

  const fail = useCallback((reason: unknown) => setError(messageOf(reason)), []);
  const clearError = useCallback(() => setError(null), []);

  const showSheet = useCallback((next: OpenSheet | null) => {
    shown.current.sheet = next;
    setSheet(next);
  }, []);
  const showState = useCallback((next: EditState) => {
    shown.current.state = next;
    setState(next);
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

  const loadSheet = useCallback(
    async (api: ApiSession, index: number, pictures: PictureStore): Promise<OpenSheet> => ({
      index,
      layout: await workbookApi.layout(api, index),
      store: new CellStore((area) => workbookApi.cells(api, index, area), fail),
      pictures,
    }),
    [fail],
  );

  const show = useCallback(
    async (api: ApiSession, opened: BookView) => {
      const first = opened.tabs.find((tab) => tab.has_cells);
      const pictures = picturesOf(api);
      const [next, looks, offered] = await Promise.all([
        first ? loadSheet(api, first.index, pictures) : null,
        workbookApi.styles(api),
        workbookApi.formatChoices(api),
      ]);
      setBook(opened);
      setChoices(offered);
      showState(opened.state);
      showStyles(looks);
      showSheet(next);
      clearError();
      // Las fórmulas que dependen del día se ponen al día con la hoja ya a la vista.
      const changed = await workbookApi.recalculate(api);
      if (changed.length > 0) {
        shown.current.sheet?.store.refresh();
      }
    },
    [loadSheet, showSheet, showState, showStyles, clearError],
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
      const opened = requested === null ? current : await workbookApi.open(api, requested);
      if (opened !== null && !left) {
        await inTurn(api, () => show(api, opened));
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

  const open = useCallback(
    (path: string) => command(async (api) => show(api, await workbookApi.open(api, path))),
    [command, show],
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

  /** Cambia el libro y pone la pantalla al día. null si no se pudo: el motivo queda a la vista. */
  const change = useCallback(
    (order: Order<Edited>) =>
      command(async (api) => {
        const edited = await order(api);
        showState(edited.state);
        setRevision((now) => now + 1);
        await refresh(api, edited);
        return edited;
      }),
    [command, refresh, showState],
  );

  const save = useCallback(
    async () =>
      (await command(async (api) => {
        showState(await workbookApi.save(api));
        return true;
      })) ?? false,
    [command, showState],
  );

  const readEntry = useCallback(
    async (index: number, { row, column }: Cell): Promise<CellEntry | null> =>
      session && inTurn(session, (api) => workbookApi.entry(api, index, row, column)),
    [session, inTurn],
  );

  const readEdge = useCallback(
    async (index: number, from: Cell, down: number, right: number): Promise<Cell | null> =>
      session && inTurn(session, (api) => workbookApi.edge(api, index, from, down, right)),
    [session, inTurn],
  );

  const readSummary = useCallback(
    async (index: number, area: Area, active: Cell): Promise<SummaryView | null> =>
      session && inTurn(session, (api) => workbookApi.summary(api, index, area, active)),
    [session, inTurn],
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
    open,
    choose,
    change,
    save,
    readEntry,
    readEdge,
    readSummary,
    findPlace,
    hasUnsaved,
    clearError,
  };
}

export type Workbook = ReturnType<typeof useWorkbook>;
