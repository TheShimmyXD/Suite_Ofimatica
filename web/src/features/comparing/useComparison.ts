import { useCallback, useMemo, useRef, useState } from "react";
import { workbookApi, type BookReader } from "../../api/client";
import { comparisonApi, type ChangeKind, type ComparisonView } from "../../api/comparing";
import type { ApiSession, SheetLayout, StyleView } from "../../api/types";
import { axesOf, type Axis } from "../workbook/axis";
import { CellStore } from "../workbook/cellStore";
import { PictureStore } from "../workbook/pictureStore";
import type { Workbook } from "../workbook/useWorkbook";
import { scaledDrawings, scaledStyles, type SheetStyle } from "../workbook/zoom";
import { KIND_ORDER, listOf, type Change, type Side } from "./changes";

/** Una hoja de una de las dos versiones, lista para pintarla. */
export interface SideSheet {
  layout: SheetLayout;
  styles: StyleView[];
  store: CellStore;
  pictures: PictureStore;
}

/** Lo que se pinta, ya con el zoom. */
export interface SideAxes {
  rows: Axis;
  columns: Axis;
  layout: SheetLayout;
  styles: SheetStyle[];
}

/** Las dos versiones de la hoja que se ve; pair es su posición en la comparación. */
export interface ShownPair {
  pair: number;
  old: SideSheet;
  new: SideSheet;
}

const READERS: Record<Side, BookReader> = { old: comparisonApi, new: workbookApi };

async function readSheet(
  api: ApiSession,
  side: Side,
  index: number,
  onError: (reason: unknown) => void,
): Promise<SideSheet> {
  const reader = READERS[side];
  const [layout, styles] = await Promise.all([reader.layout(api, index), reader.styles(api)]);
  return {
    layout,
    styles,
    store: new CellStore((area) => reader.cells(api, index, area), onError),
    pictures: new PictureStore(async (part) => createImageBitmap(await reader.image(api, part))),
  };
}

export const axesFor = (sheet: SideSheet, scale: number): SideAxes => {
  const { rows, columns } = axesOf(sheet.layout);
  return {
    rows: rows.scaled(scale),
    columns: columns.scaled(scale),
    layout: { ...sheet.layout, drawings: scaledDrawings(sheet.layout.drawings, scale) },
    styles: scaledStyles(sheet.styles, scale),
  };
};

/** La comparación que está a la vista: qué hoja, qué clases de cambio y cuál se eligió. */
export function useComparison({ command }: Pick<Workbook, "command">) {
  const [view, setView] = useState<ComparisonView | null>(null);
  const [shown, setShown] = useState<ShownPair | null>(null);
  const [kinds, setKinds] = useState<ReadonlySet<ChangeKind>>(new Set(KIND_ORDER));
  const [chosen, setChosen] = useState<Change | null>(null);
  const [isBusy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // La última hoja que se pidió: una que tarda no tapa a la siguiente.
  const asked = useRef(0);

  const loadPair = useCallback(async (api: ApiSession, found: ComparisonView, pair: number) => {
    const { old, new: now } = found.pairs[pair];
    const fail = (reason: unknown) =>
      setError(reason instanceof Error ? reason.message : String(reason));
    asked.current += 1;
    const turn = asked.current;
    const [before, after] = await Promise.all([
      readSheet(api, "old", old, fail),
      readSheet(api, "new", now, fail),
    ]);
    if (turn === asked.current) {
      setShown({ pair, old: before, new: after });
    }
  }, []);

  const start = useCallback(
    async (order: (api: ApiSession) => Promise<ComparisonView>) => {
      setBusy(true);
      await command(async (api) => {
        const found = await order(api);
        // Se empieza por la primera hoja que cambió.
        const first = found.pairs.findIndex((pair) => pair.differences.length > 0);
        if (found.pairs.length > 0) {
          await loadPair(api, found, Math.max(first, 0));
        }
        setKinds(new Set(KIND_ORDER));
        setChosen(null);
        setError(null);
        setView(found);
      });
      setBusy(false);
    },
    [command, loadPair],
  );

  const showPair = useCallback(
    async (pair: number) => {
      if (view !== null) {
        await command((api) => loadPair(api, view, pair));
      }
    },
    [command, loadPair, view],
  );

  const all = useMemo(() => (view === null ? [] : listOf(view)), [view]);
  const changes = useMemo(() => all.filter(({ kind }) => kinds.has(kind)), [all, kinds]);

  return {
    ...{ view, shown, kinds, changes, chosen, isBusy, error },
    withBackup: () => start(comparisonApi.withBackup),
    withFile: (path: string) => start((api) => comparisonApi.withFile(api, path)),
    showPair: (pair: number) => {
      setChosen(null);
      void showPair(pair);
    },
    /** Lleva a ese cambio, aunque sea de otra hoja. */
    choose: (change: Change | null) => {
      setChosen(change);
      if (change !== null && change.pair !== shown?.pair) {
        void showPair(change.pair);
      }
    },
    toggleKind: (kind: ChangeKind) => {
      setKinds((now) => new Set(KIND_ORDER.filter((one) => now.has(one) !== (one === kind))));
      setChosen(null);
    },
    close: () => {
      asked.current += 1;
      setView(null);
      setShown(null);
      setChosen(null);
      void command(comparisonApi.close);
    },
  };
}

export type ComparisonState = ReturnType<typeof useComparison>;
