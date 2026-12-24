import { useEffect, useState } from "react";
import { validationApi, type Choices } from "../../api/validation";
import { isFormula } from "../workbook/fixing";
import type { Keystroke } from "../workbook/keys";
import type { Selection } from "../workbook/selection";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";
import { markedAfter, offered } from "./choosing";

const NONE: string[] = [];
const HELD = new Set(["Shift", "Control", "Alt", "AltGraph", "Meta", "CapsLock"]);
// Al escribir, las demás teclas de movimiento son del texto.
const WHILE_TYPING = new Set(["ArrowDown", "ArrowUp", "PageDown", "PageUp"]);

/** La lista de la celda activa: la que se despliega y la que se ofrece al escribir. */
export function useChoices(workbook: Workbook, editing: CellEditing) {
  const { sheet, revision, askSheet } = workbook;
  const { draft, rule, selection } = editing;
  const { row, column } = editing.active;
  const index = sheet?.index ?? -1;
  const hasList = rule?.has_list ?? false;

  const [found, setFound] = useState<{ of: string; choices: Choices } | null>(null);
  // Los elementos son de esta celda y de esta versión del libro.
  const wanted = `${revision}:${index}:${row}:${column}`;
  useEffect(() => {
    if (!hasList) {
      return;
    }
    let left = false;
    void askSheet(index, (api) => validationApi.choices(api, index, row, column)).then((seen) => {
      if (seen !== null && !left) {
        setFound({ of: wanted, choices: seen });
      }
    });
    return () => {
      left = true;
    };
  }, [hasList, askSheet, index, row, column, wanted]);
  const choices = hasList && found?.of === wanted ? found.choices : null;

  // Desplegada solo mientras no se elija otra cosa. picked es null hasta que se mueve lo marcado.
  const [opened, setOpened] = useState<{ on: Selection; picked: number | null } | null>(null);
  const isOpen = draft === null && opened !== null && opened.on === selection && choices !== null;
  const isOffering =
    draft !== null &&
    draft.place === "cell" &&
    draft.sheet === index &&
    draft.listAt === draft.caret.end &&
    !isFormula(draft.text);

  const all = choices?.items ?? NONE;
  const items = isOpen ? all : isOffering ? offered(all, draft.text) : NONE;
  const marked = isOpen ? (opened.picked ?? choices.picked) : (draft?.picked ?? 0);
  const picked = Math.min(marked, Math.max(items.length - 1, 0));

  const close = () => setOpened(null);
  const open = () => setOpened({ on: selection, picked: null });

  const pressOpen = (key: string): boolean => {
    const next = markedAfter(key, picked, items.length);
    if (next !== null) {
      setOpened({ on: selection, picked: next });
      return true;
    }
    close();
    if (key === "Enter" || key === "Tab") {
      if (items.length > 0) {
        editing.put(items[picked]);
      }
      return true;
    }
    // Una letra cierra la lista y empieza a escribir.
    return key === "Escape";
  };

  const pressOffering = ({ key, shiftKey }: Keystroke): boolean => {
    const by = shiftKey ? -1 : 1;
    const next = WHILE_TYPING.has(key) ? markedAfter(key, picked, items.length) : null;
    if (next !== null) {
      editing.pick(next);
    } else if (key === "Enter") {
      editing.complete(by, 0, items[picked]);
    } else if (key === "Tab") {
      editing.complete(0, by, items[picked]);
    } else if (key === "Escape") {
      editing.closeList();
    } else {
      return false;
    }
    return true;
  };

  return {
    /** Si la celda lleva la flecha al lado. */
    hasList,
    items,
    picked,
    /** Por qué la lista no se puede mostrar; solo al desplegarla. */
    note: isOpen ? choices.note : null,
    /** Devuelve si la tecla era de la lista. */
    press: (stroke: Keystroke): boolean => {
      const { key, altKey, ctrlKey, metaKey } = stroke;
      if (HELD.has(key)) {
        return false;
      }
      if (altKey && !ctrlKey && !metaKey && draft === null) {
        if (isOpen && (key === "ArrowDown" || key === "ArrowUp")) {
          close();
          return true;
        }
        if (key === "ArrowDown") {
          // Recién llegado a la celda quizá no se sepa si tiene lista: se despliega al saberlo.
          open();
          return true;
        }
      }
      if (altKey || ctrlKey || metaKey) {
        close();
        return false;
      }
      if (isOpen) {
        return pressOpen(key);
      }
      return items.length > 0 && pressOffering(stroke);
    },
    /** El clic en la flecha. Lo que se escribía queda antes en su celda. */
    toggle: async () => {
      if (isOpen) {
        close();
      } else if (await editing.finish()) {
        open();
      }
    },
    /** El clic en un elemento. */
    choose: (item: string) => {
      close();
      editing.put(item);
    },
  };
}

export type SheetChoices = ReturnType<typeof useChoices>;
