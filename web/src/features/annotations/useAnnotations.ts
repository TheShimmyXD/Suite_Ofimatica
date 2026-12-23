import { message } from "@tauri-apps/plugin-dialog";
import { workbookApi } from "../../api/client";
import type { Area, LinkView } from "../../api/types";
import type { Cell } from "../workbook/selection";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";
import { NO_ANNOTATIONS } from "./notes";

const OPENING = { ok: "Abrir", cancel: "Cancelar" };

/** Las notas y los enlaces de la hoja a la vista, y lo que se puede hacer con ellos. */
export function useAnnotations(workbook: Workbook, editing: CellEditing) {
  const { sheet, change, command } = workbook;
  const index = sheet?.index ?? -1;

  /** Un enlace del libro lleva a su celda; uno de afuera se abre si el autor acepta la dirección. */
  const follow = async (link: LinkView, cell: Cell): Promise<void> => {
    if (link.kind === "place") {
      await editing.goTo(link.address);
      return;
    }
    if (link.kind === "other") {
      await message(`${link.address}\n\nLa suite solo abre páginas web y correos.`, {
        title: "Este enlace no se abre desde aquí",
        kind: "warning",
      });
      return;
    }
    const answer = await message(link.address, { title: "¿Abrir este enlace?", buttons: OPENING });
    // Cerrar la pregunta sin responder es cancelar.
    if (answer === OPENING.ok) {
      await command((api) => workbookApi.openLink(api, index, cell, link.address));
    }
  };

  return {
    ...(sheet?.annotations ?? NO_ANNOTATIONS),
    follow,
    /** No mueve lo elegido: al terminar una nota, el clic ya llevó a otra celda. */
    write: (cell: Cell, text: string) =>
      void change((api) => workbookApi.writeNote(api, index, cell, text)),
    remove: (area: Area) => void change((api) => workbookApi.removeNotes(api, index, area)),
  };
}

export type SheetNotes = ReturnType<typeof useAnnotations>;
