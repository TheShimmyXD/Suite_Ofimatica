import { useEffect, useRef, useState } from "react";
import { workbookApi } from "../../api/client";
import { filesApi } from "../../api/files";
import type { ApiSession, Edited, Lines } from "../../api/types";
import type { CellEditing } from "./useCellEditing";
import type { Workbook } from "./useWorkbook";

/** Lo que se le puede hacer a una hoja desde su pestaña. Cada una dice false si no se pudo. */
export interface SheetOrders {
  /** Pone una hoja vacía antes de esa. */
  add: (sheet: number) => Promise<boolean>;
  remove: (sheet: number) => Promise<boolean>;
  rename: (sheet: number, name: string) => Promise<boolean>;
  /** La pone antes de esa otra; una más que la última es al final. */
  move: (sheet: number, before: number) => Promise<boolean>;
  copy: (sheet: number) => Promise<boolean>;
  show: (sheet: number, visible: boolean) => Promise<boolean>;
  /** color en RRGGBB; null lo quita. */
  paint: (sheet: number, color: string | null) => Promise<boolean>;
}

/** Los cambios del libro entero: filas, columnas, hojas y volver al respaldo. En un libro grande tarda: solo va un cambio a la vez. */
export function useStructure(workbook: Workbook, editing: CellEditing) {
  const [isBusy, setBusy] = useState(false);
  // El estado llega con la pantalla; un segundo clic puede llegar antes.
  const running = useRef(false);
  const index = workbook.sheet?.index ?? -1;

  // Lo que se teclee ahora caería en la celda de antes del cambio.
  useEffect(() => {
    if (!isBusy) {
      return;
    }
    const stop = (event: KeyboardEvent) => {
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("keydown", stop, true);
    return () => window.removeEventListener("keydown", stop, true);
  }, [isBusy]);

  const run = async (order: (api: ApiSession) => Promise<Edited>): Promise<boolean> => {
    if (running.current) {
      return false;
    }
    running.current = true;
    setBusy(true);
    try {
      return await editing.restructure(order);
    } finally {
      running.current = false;
      setBusy(false);
    }
  };

  const orders: SheetOrders = {
    add: (sheet) => run((api) => workbookApi.addSheet(api, sheet)),
    remove: (sheet) => run((api) => workbookApi.removeSheet(api, sheet)),
    rename: (sheet, name) => run((api) => workbookApi.renameSheet(api, sheet, name)),
    move: (sheet, before) => run((api) => workbookApi.moveSheet(api, sheet, before)),
    copy: (sheet) => run((api) => workbookApi.copySheet(api, sheet)),
    show: (sheet, visible) => run((api) => workbookApi.showSheet(api, sheet, visible)),
    paint: (sheet, color) => run((api) => workbookApi.paintTab(api, sheet, color)),
  };

  return {
    isBusy,
    /** Una orden que puede tardar, con las teclas frenadas mientras tanto. */
    run,
    orders,
    /** Inserta antes de esas filas o columnas tantas como son, o las borra. */
    changeLines: (lines: Lines, deletes: boolean) =>
      void run((api) => workbookApi.changeLines(api, index, lines, deletes)),
    restoreBackup: () => void run((api) => filesApi.restoreBackup(api, index)),
  };
}
