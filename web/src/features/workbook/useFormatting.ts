import { workbookApi } from "../../api/client";
import type { FormatChange, MergeKind } from "../../api/types";
import { letterOf, pressLetter } from "./formatButtons";
import { fullRange } from "./selection";
import type { CellEditing } from "./useCellEditing";
import type { Workbook } from "./useWorkbook";

/** El formato de la celda activa y cómo se cambia el de lo elegido. */
export function useFormatting(workbook: Workbook, editing: CellEditing) {
  const { sheet, styles, choices, change } = workbook;
  const { ground, selection, active, draft } = editing;
  // Las filas o columnas enteras van hasta el final de la hoja, no hasta donde llega la vista.
  const range = ground ? fullRange(ground, selection, editing.range) : editing.range;
  const style = styles[editing.style];
  // Mientras se escribe en una celda, Excel también los apaga.
  const isReady = sheet !== null && style !== undefined && draft === null;
  const index = sheet?.index ?? -1;

  const format = (wanted: FormatChange) => {
    void change((api) => workbookApi.format(api, index, range, wanted));
  };
  return {
    style,
    choices,
    isReady,
    format,
    changeDecimals: (step: 1 | -1) => {
      void change((api) => workbookApi.decimals(api, index, range, active, step));
    },
    merge: (kind: MergeKind) => {
      // Combinar una columna entera hasta el final no se admite: va hasta lo que se ve.
      void change((api) => workbookApi.merge(api, index, editing.range, kind));
    },
    /** Devuelve si Ctrl con esa tecla era un botón de la letra. */
    shortcut: (key: string): boolean => {
      const letter = letterOf(key);
      if (letter === undefined || !isReady) {
        return false;
      }
      format(pressLetter(style, letter));
      return true;
    },
  };
}

export type Formatting = ReturnType<typeof useFormatting>;
