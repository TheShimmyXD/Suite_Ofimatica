import { useCallback, useEffect, useMemo, useState } from "react";
import { workbookApi } from "../../api/client";
import { waitForSession } from "../../api/session";
import type { ApiSession, BookView, SheetLayout, StyleView } from "../../api/types";
import { CellStore } from "./cellStore";

interface OpenSheet {
  index: number;
  layout: SheetLayout;
}

const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** El libro abierto, su hoja elegida y las órdenes de la pantalla. */
export function useWorkbook() {
  const [session, setSession] = useState<ApiSession | null>(null);
  const [book, setBook] = useState<BookView | null>(null);
  const [sheet, setSheet] = useState<OpenSheet | null>(null);
  const [styles, setStyles] = useState<StyleView[]>([]);
  // Sube cuando un recálculo cambia valores: las celdas ya traídas dejan de servir.
  const [version, setVersion] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const fail = useCallback((reason: unknown) => setError(messageOf(reason)), []);

  const show = useCallback(async (api: ApiSession, opened: BookView) => {
    const first = opened.tabs.find((tab) => tab.has_cells);
    const [layout, looks] = await Promise.all([
      first && workbookApi.layout(api, first.index),
      workbookApi.styles(api),
    ]);
    setBook(opened);
    setStyles(looks);
    setSheet(first && layout ? { index: first.index, layout } : null);
    setVersion((now) => now + 1);
    setError(null);
    // Las fórmulas que dependen del día se ponen al día con la hoja ya a la vista.
    const changed = await workbookApi.recalculate(api);
    if (changed.length > 0) {
      setVersion((now) => now + 1);
    }
  }, []);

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
        await show(api, opened);
      }
    };
    start().catch(fail);
    return () => {
      left = true;
    };
  }, [show, fail]);

  const open = useCallback(
    async (path: string) => {
      if (session === null) {
        return;
      }
      try {
        await show(session, await workbookApi.open(session, path));
      } catch (reason) {
        fail(reason);
      }
    },
    [session, show, fail],
  );

  const choose = useCallback(
    async (index: number) => {
      if (session === null) {
        return;
      }
      try {
        setSheet({ index, layout: await workbookApi.layout(session, index) });
        setError(null);
      } catch (reason) {
        fail(reason);
      }
    },
    [session, fail],
  );

  const index = sheet?.index;
  const store = useMemo(() => {
    if (session === null || index === undefined) {
      return null;
    }
    // La versión no viaja: solo obliga a empezar con un almacén vacío.
    void version;
    return new CellStore((area) => workbookApi.cells(session, index, area), fail);
  }, [session, index, version, fail]);

  return {
    ready: session !== null && session.port !== null,
    book,
    sheet,
    styles,
    store,
    error,
    open,
    choose,
  };
}
