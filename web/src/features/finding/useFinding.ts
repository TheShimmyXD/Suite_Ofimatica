import { useLayoutEffect, useRef, useState } from "react";
import { findingApi, type FoundCell, type Replaced } from "../../api/finding";
import type { ApiSession, Area, Edited, Spot } from "../../api/types";
import { areaAt, fullRange, same, selectionAt } from "../workbook/selection";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";
import type { Tab } from "./findTabs";
import { foundText, listedText, NOT_HERE, obstacleText, replacedText } from "./report";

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
  const { sheet, revision, command } = workbook;
  const { ground, active, selection, range } = editing;
  const index = sheet?.index ?? -1;
  const [tab, setTab] = useState<Tab | null>(null);
  const [asked, setAsked] = useState(BLANK);
  const [report, setReport] = useState<string | null>(null);
  // La lista es de esta hoja y de esta versión del libro: con otra, se quita sola.
  const now = `${revision}:${sheet?.key}`;
  // Terminar lo que se escribía ya cambia el libro: la versión se mira al llegar la respuesta.
  const latest = useRef(now);
  useLayoutEffect(() => {
    latest.current = now;
  }, [now]);
  const [listed, setListed] = useState<{ of: string; cells: FoundCell[] } | null>(null);
  const cells = listed?.of === now && listed.cells.length > 0 ? listed.cells : null;
  const search = { what: asked.what, whole: asked.whole, match_case: asked.match_case };

  const inValues = tab === "find" && asked.in_values;

  /** Con varias celdas elegidas se mira solo en ellas; null es la hoja entera. */
  const area: Area | null =
    ground === null || same(range, areaAt(ground.merged, active))
      ? null
      : fullRange(ground, selection, range);

  /** Va a la que sigue y dice cuál es. */
  const step = async (backwards: boolean) => {
    const way = { backwards, in_values: inValues };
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

  const goTo = ({ row, column }: Spot) => editing.select(selectionAt({ row, column }));

  return {
    tab,
    asked,
    report,
    active,
    /** Lo que encontró "Buscar todos"; null si no hay lista. */
    cells,
    goTo,
    /** Las lista todas y va a la primera de la hoja, que queda sola elegida, como en Excel. */
    listAll: async () => {
      if (!(await editing.finish())) {
        return;
      }
      const found = await command((api) => findingApi.findAll(api, index, search, inValues, area));
      if (found !== null) {
        setListed({ of: latest.current, cells: found.cells });
        setReport(listedText(found));
        if (found.cells.length > 0) {
          goTo(found.cells[0]);
        }
      }
    },
    /** Abre el cuadro en esa pestaña, o pasa a ella. */
    open: async (next: Tab) => {
      if (tab !== null || (await editing.finish())) {
        setTab(next);
        setReport(null);
      }
    },
    close: () => {
      setTab(null);
      setListed(null);
      editing.focusSheet();
    },
    ask: (next: Partial<Asked>) => {
      setAsked((last) => ({ ...last, ...next }));
      setReport(null);
      setListed(null);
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
