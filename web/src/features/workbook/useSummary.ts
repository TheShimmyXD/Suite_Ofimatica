import { useEffect, useState } from "react";
import type { SummaryView } from "../../api/types";
import type { CellEditing } from "./useCellEditing";
import type { Workbook } from "./useWorkbook";

// Al arrastrar, el rango cambia muchas veces por segundo: se pide cuando se queda quieto.
const REST_MS = 60;

/** Lo que dice la barra de estado de lo elegido; null si todavía no se sabe. */
export function useSummary(workbook: Workbook, editing: CellEditing): SummaryView | null {
  const { sheet, revision, readSummary } = workbook;
  const [summary, setSummary] = useState<SummaryView | null>(null);
  const index = sheet?.index ?? -1;
  const { top, left, bottom, right } = editing.range;
  const { row, column } = editing.active;

  useEffect(() => {
    if (index < 0) {
      return;
    }
    let gone = false;
    const wait = setTimeout(() => {
      const area = { top, left, bottom, right };
      void readSummary(index, area, { row, column }).then((found) => {
        if (!gone) {
          setSummary(found);
        }
      });
    }, REST_MS);
    return () => {
      gone = true;
      clearTimeout(wait);
    };
    // Con otra revisión del libro, las mismas celdas pueden sumar otra cosa.
  }, [readSummary, index, revision, top, left, bottom, right, row, column]);

  return summary;
}
