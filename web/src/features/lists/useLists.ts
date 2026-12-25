import { useLayoutEffect, useRef, useState } from "react";
import {
  listsApi,
  type ColumnView,
  type FilterRule,
  type FilterView,
  type ListView,
  type SortKey,
} from "../../api/lists";
import type { ApiSession, Area, Edited } from "../../api/types";
import type { Keystroke } from "../workbook/keys";
import type { Cell } from "../workbook/selection";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";

const NONE: FilterView[] = [];

/** Un cambio que deja lo elegido como estaba. */
type Keep = (order: (api: ApiSession) => Promise<Edited | null>) => Promise<boolean>;

/** Una flecha desplegada. */
interface Opened {
  area: Area;
  column: number;
  view: ColumnView;
}

/** Se eligió una columna de una lista más ancha: falta saber si se ordena entera. */
interface Doubt {
  area: Area;
  active: Cell;
  descends: boolean;
  wider: Area;
}

/** Lo que está a la vista: una sola cosa a la vez. */
interface Shown {
  arrow?: Opened;
  doubt?: Doubt;
  sorting?: ListView;
}

/** Ordenar y filtrar: las flechas de los filtros, los botones de la cinta y el cuadro de ordenar. */
export function useLists(workbook: Workbook, editing: CellEditing, keep: Keep) {
  const { sheet, revision, command } = workbook;
  const { range, active, draft } = editing;
  const index = sheet?.index ?? -1;
  const filters = sheet?.layout.filters ?? NONE;

  // El filtro que cambian los botones: el de la tabla donde se está o, si no, el de la hoja.
  const holds = ({ top, left, bottom, right }: Area) =>
    top <= active.row && active.row <= bottom && left <= active.column && active.column <= right;
  const own =
    filters.find(({ area, in_table }) => in_table && holds(area)) ??
    filters.find(({ in_table }) => !in_table) ??
    null;

  // Lo que se abrió es de esta hoja y de esta versión del libro: con otra, se cierra solo.
  const now = `${revision}:${sheet?.key}`;
  // Terminar lo que se escribía ya cambia el libro: la versión se mira al llegar la respuesta.
  const latest = useRef(now);
  useLayoutEffect(() => {
    latest.current = now;
  }, [now]);
  const [shown, setShown] = useState<(Shown & { of: string }) | null>(null);
  const current = shown?.of === now ? shown : null;
  const close = () => setShown(null);
  const show = (next: Shown) => setShown({ of: latest.current, ...next });

  const sortBy = async (area: Area, from: Cell, descends: boolean, widens: boolean | null) => {
    let wider: Area | null = null;
    close();
    await keep(async (api) => {
      const done = await listsApi.sortByCell(api, index, area, from, descends, widens);
      wider = done.wider;
      return done.edited;
    });
    if (wider !== null) {
      show({ doubt: { area, active: from, descends, wider } });
    }
  };
  const order = (send: (api: ApiSession) => Promise<Edited>) => {
    close();
    return keep(send);
  };

  /** El clic en una flecha: la despliega, o la cierra si ya lo estaba. */
  const toggleArrow = async (area: Area, column: number) => {
    const isSame = current?.arrow?.area === area && current.arrow.column === column;
    close();
    if (isSame || !(await editing.finish())) {
      return;
    }
    const view = await command((api) => listsApi.column(api, index, area, column));
    if (view !== null) {
      show({ arrow: { area, column, view } });
    }
  };

  return {
    filters,
    own,
    arrow: current?.arrow ?? null,
    doubt: current?.doubt ?? null,
    sorting: current?.sorting ?? null,
    close,
    toggleArrow,
    /** Alt+Abajo en una celda con flecha la despliega. Devuelve si la tecla era de aquí. */
    press: ({ key, altKey, ctrlKey, metaKey }: Keystroke): boolean => {
      if (draft !== null || key !== "ArrowDown" || !altKey || ctrlKey || metaKey) {
        return false;
      }
      const { row, column } = active;
      const isHere = ({ top, left, right }: Area) =>
        top === row && left <= column && column <= right;
      const filter = filters.find(({ area }) => isHere(area));
      if (filter !== undefined) {
        void toggleArrow(filter.area, column);
      }
      return filter !== undefined;
    },
    /** Lo que se eligió en una flecha. */
    filterBy: ({ area, column }: Opened, rule: FilterRule) =>
      void order((api) => listsApi.filter(api, index, area, column, rule)),
    sortArrow: ({ area, column }: Opened, descends: boolean) =>
      void order((api) =>
        listsApi.sort(api, index, { area, has_heading: true }, [{ column, descends }], false),
      ),
    /** Los botones de ordenar, por la columna de la celda activa. */
    sortCell: (descends: boolean) => void sortBy(range, active, descends, null),
    /** Si se amplía a la lista entera o solo se ordena lo elegido. */
    answer: ({ area, active: from, descends }: Doubt, widens: boolean) =>
      void sortBy(area, from, descends, widens),
    /** Abre el cuadro de ordenar. */
    askSort: async () => {
      if (await editing.finish()) {
        const list = await command((api) => listsApi.list(api, index, range));
        if (list !== null) {
          show({ sorting: list });
        }
      }
    },
    sort: (list: Pick<ListView, "area" | "has_heading">, keys: SortKey[], exact: boolean) =>
      void order((api) => listsApi.sort(api, index, list, keys, exact)),
    toggleFilter: () => void order((api) => listsApi.toggle(api, index, range)),
    clear: () => void order((api) => listsApi.clear(api, index, range)),
    reapply: () => void order((api) => listsApi.reapply(api, index, range)),
  };
}

export type Lists = ReturnType<typeof useLists>;
