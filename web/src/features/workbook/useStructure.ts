import { useEffect, useRef, useState } from "react";
import { workbookApi } from "../../api/client";
import { filesApi } from "../../api/files";
import type { ApiSession, Edited, Lines } from "../../api/types";
import type { CellEditing } from "./useCellEditing";
import type { Workbook } from "./useWorkbook";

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

  const run = async (order: (api: ApiSession) => Promise<Edited>) => {
    if (running.current) {
      return;
    }
    running.current = true;
    setBusy(true);
    try {
      await editing.restructure(order);
    } finally {
      running.current = false;
      setBusy(false);
    }
  };

  return {
    isBusy,
    /** Inserta antes de esas filas o columnas tantas como son, o las borra. */
    changeLines: (lines: Lines, deletes: boolean) =>
      void run((api) => workbookApi.changeLines(api, index, lines, deletes)),
    /** Pone una hoja vacía antes de esa. */
    addSheet: (sheet: number) => void run((api) => workbookApi.addSheet(api, sheet)),
    removeSheet: (sheet: number) => void run((api) => workbookApi.removeSheet(api, sheet)),
    restoreBackup: () => void run((api) => filesApi.restoreBackup(api, index)),
  };
}
