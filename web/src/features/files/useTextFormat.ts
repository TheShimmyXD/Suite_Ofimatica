import { useState } from "react";
import { filesApi } from "../../api/files";
import type { TextFormat } from "../../api/types";
import type { Workbook } from "../workbook/useWorkbook";
import { EXCEL_FORMAT } from "./textFormat";
import type { Saving } from "./useSaving";

const READING = {
  title: "Leer el CSV de otra forma",
  note: "El archivo se vuelve a abrir. No cambia hasta que guardes.",
};
const SAVING = {
  title: "Guardar como CSV",
  note:
    "Se guardan solo los valores de la hoja a la vista. Para conservar los formatos, las " +
    "fórmulas y las demás hojas, guarda también el libro de Excel.",
};

/** El cuadro que pregunta con qué está escrito un CSV. mayLeave: si se puede dejar el libro. */
export function useTextFormat(
  { book, load }: Workbook,
  saving: Saving,
  mayLeave: () => Promise<boolean>,
) {
  const [isAsking, setAsking] = useState<"read" | "save" | null>(null);
  const close = () => setAsking(null);
  const format = book?.text ?? EXCEL_FORMAT;

  const reread = async (chosen: TextFormat) => {
    const path = book?.path;
    if (path !== undefined && (await mayLeave())) {
      await load((api) => filesApi.openText(api, path, chosen));
    }
  };

  return {
    /** Cómo está escrito el CSV abierto; null si es un libro. */
    open: book?.text ?? null,
    askToRead: () => setAsking("read"),
    askToSave: () => setAsking("save"),
    dialog: isAsking && {
      ...(isAsking === "read" ? READING : SAVING),
      format,
      onClose: close,
      onAccept: (chosen: TextFormat) => {
        close();
        void (isAsking === "read" ? reread(chosen) : saving.saveAsText(chosen));
      },
    },
  };
}
