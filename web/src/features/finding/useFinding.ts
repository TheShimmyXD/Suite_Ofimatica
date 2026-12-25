import { useState } from "react";
import { findingApi, type Replaced } from "../../api/finding";
import type { ApiSession, Area, Edited } from "../../api/types";
import { areaAt, fullRange, same, selectionAt } from "../workbook/selection";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";
import type { Tab } from "./findTabs";
import { foundText, NOT_HERE, obstacleText, replacedText } from "./report";

/** Un cambio que deja lo elegido como estaba. */
type Keep = (order: (api: ApiSession) => Promise<Edited | null>) => Promise<boolean>;

/** Lo que hay escrito y marcado en el cuadro. Queda para la próxima vez que se abra. */
export interface Asked {
  what: string;
  text: string;
  whole: boolean;
  match_case: boolean;
  /** Busca en lo que se ve. Al reemplazar no cuenta: solo cambia lo que muestra la barra. */
  in_values: boolean;
}

const BLANK: Asked = { what: "", text: "", whole: false, match_case: false, in_values: false };

/** Buscar y reemplazar en la hoja a la vista, sin dejar de poder trabajar en ella. */
export function useFinding(workbook: Workbook, editing: CellEditing, keep: Keep) {
  const { sheet, command } = workbook;
  const { ground, active, selection, range } = editing;
  const index = sheet?.index ?? -1;
  const [tab, setTab] = useState<Tab | null>(null);
  const [asked, setAsked] = useState(BLANK);
  const [report, setReport] = useState<string | null>(null);
  const search = { what: asked.what, whole: asked.whole, match_case: asked.match_case };

  /** Con varias celdas elegidas se mira solo en ellas; null es la hoja entera. */
  const area: Area | null =
    ground === null || same(range, areaAt(ground.merged, active))
      ? null
      : fullRange(ground, selection, range);

  /** Va a la que sigue y dice cuál es. */
  const step = async (backwards: boolean) => {
    const way = { backwards, in_values: tab === "find" && asked.in_values };
    const found = await command((api) => findingApi.find(api, index, search, active, way, area));
    if (found === null) {
      return;
    }
    if (found.spot !== null) {
      // Dentro de lo elegido solo se mueve la celda activa.
      editing.select(
        area === null ? selectionAt(found.spot) : { ...selection, active: found.spot },
      );
    }
    setReport(foundText(found));
  };

  /** Reemplaza ahí y devuelve qué pasó; null si no se pudo. */
  const change = async (within: Area | null): Promise<Replaced | null> => {
    let done: Replaced | null = null;
    await keep(async (api) => {
      done = await findingApi.replace(api, index, search, asked.text, within);
      return done.edited;
    });
    return done;
  };

  return {
    tab,
    asked,
    report,
    /** Abre el cuadro en esa pestaña, o pasa a ella. */
    open: async (next: Tab) => {
      if (tab !== null || (await editing.finish())) {
        setTab(next);
        setReport(null);
      }
    },
    close: () => {
      setTab(null);
      editing.focusSheet();
    },
    ask: (next: Partial<Asked>) => {
      setAsked((now) => ({ ...now, ...next }));
      setReport(null);
    },
    findNext: async (backwards: boolean) => {
      if (await editing.finish()) {
        await step(backwards);
      }
    },
    /** En la celda activa, y va a la que sigue. Si no lo tiene, no se mueve, como en Excel. */
    replaceOne: async () => {
      const { row, column } = active;
      const done = await change({ top: row, left: column, bottom: row, right: column });
      if (done === null) {
        return;
      }
      if (done.count === 0) {
        setReport(obstacleText(done) ?? NOT_HERE);
      } else {
        await step(false);
      }
    },
    replaceAll: async () => {
      const done = await change(area);
      if (done !== null) {
        setReport(replacedText(done));
      }
    },
  };
}

export type Finding = ReturnType<typeof useFinding>;
