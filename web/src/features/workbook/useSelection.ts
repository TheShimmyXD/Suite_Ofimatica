import { useEffect, useMemo, useRef, useState } from "react";
import { canSelect, steppedBy } from "../protection/freeCells";
import { axesOf } from "./axis";
import {
  activeCell,
  reached,
  reaching,
  selectionAt,
  within,
  type Ground,
  type Movement,
  type Selection,
} from "./selection";
import type { Workbook } from "./useWorkbook";

const START = selectionAt({ row: 1, column: 1 });

/**
 * Lo elegido en cada hoja y cómo se mueve. aimed es lo que señala la fórmula a medias, que
 * también tiene que caber en lo que ofrece la hoja.
 */
export function useSelection(workbook: Workbook, aimed: Selection | null) {
  const { sheet, keyOf, readEdge } = workbook;
  // Por la clave de la hoja: sigue siendo de ella aunque cambie de posición.
  const [marks, setMarks] = useState<Record<string, Selection>>({});

  // Quien espera una respuesta conserva lo elegido al preguntar; aquí está lo de ahora.
  const latest = useRef(marks);
  useEffect(() => {
    latest.current = marks;
  }, [marks]);

  const index = sheet?.index ?? -1;
  const layout = sheet?.layout;
  const usual = useMemo<Ground | undefined>(
    () => layout && { ...axesOf(layout), merged: layout.merged, protection: layout.protection },
    [layout],
  );
  const chosen = marks[sheet?.key ?? ""] ?? START;
  const own = usual && reaching(usual, chosen);
  const wide = own && aimed ? reaching(own, aimed) : own;
  // Mientras ofrezca lo mismo es la misma: así la hoja no se pinta entera a cada paso.
  const [lastRow, lastColumn] = [wide?.rows.count, wide?.columns.count];
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const ground = useMemo(() => wide ?? null, [usual, lastRow, lastColumn]);
  const selection = useMemo(() => (ground ? within(ground, chosen) : chosen), [ground, chosen]);

  const mark = (on: number, next: (old: Selection) => Selection) => {
    const key = keyOf(on);
    setMarks((now) => ({ ...now, [key]: next(now[key] ?? START) }));
  };
  const select = (next: Selection, on = index) => mark(on, () => next);

  /** Lleva lo elegido. from es de dónde sale. */
  const move = async (by: Movement, from = selection) => {
    if (ground === null) {
      return;
    }
    if (by.do !== "jump") {
      select(steppedBy(ground, from, by));
      return;
    }
    const start = by.extend ? from.corner : activeCell(ground.merged, from);
    const edge = await readEdge(index, start, by.down, by.right);
    if (edge !== null) {
      // La ventana ofrece pocas filas y columnas después de lo usado, no las de toda la hoja.
      const row = Math.min(edge.row, ground.rows.count);
      const column = Math.min(edge.column, ground.columns.count);
      const next = reached(from, { row, column }, by.extend);
      if (canSelect(ground, next)) {
        select(next);
      }
    }
  };

  return {
    /** Lo que ofrece la hoja, con sus medidas al 100 %; null sin hoja. */
    ground,
    selection,
    markOf: (on: number) => marks[keyOf(on)] ?? START,
    /** Lo elegido en este momento, aunque haya cambiado desde que se pintó. */
    markNow: (on: number) => latest.current[keyOf(on)] ?? START,
    select,
    /** Lo mismo, elegido otra vez: así el teclado vuelve a la hoja. */
    focusSheet: () => mark(index, (old) => ({ ...old })),
    move,
  };
}
