import { useState } from "react";
import { workbookApi } from "../../api/client";
import type { ApiSession, Area, BookView, Edited, PasteKind } from "../../api/types";
import { fullRange } from "../workbook/selection";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Keystroke } from "../workbook/keys";
import type { Workbook } from "../workbook/useWorkbook";
import { isSameText, writeText } from "./systemClipboard";

/** Lo que se copió o se cortó en este libro. */
export interface Copied {
  sheet: number;
  area: Area;
  isCut: boolean;
  /** Lo que se mandó al sistema; null mientras llega. */
  text: string | null;
  /** De qué libro es: si entran o salen filas u hojas, el sitio ya no vale. */
  book: BookView | null;
}

const NOT_COPIED = "El portapapeles del sistema no recibió lo copiado. Vuelve a intentarlo.";
const NOT_READ = "Lo que hay en el portapapeles viene de otro programa: pégalo con Ctrl+V.";

/** Copiar, cortar, pegar y rellenar. slowly corre una orden que puede tardar. */
export function useClipboard(
  workbook: Workbook,
  editing: CellEditing,
  slowly: (order: (api: ApiSession) => Promise<Edited>) => Promise<boolean>,
) {
  const { book, sheet, command } = workbook;
  const { ground, selection, restructure } = editing;
  const range = ground ? fullRange(ground, selection, editing.range) : editing.range;
  const index = sheet?.index ?? -1;
  const [last, setLast] = useState<Copied | null>(null);
  const copied = last !== null && last.book === book ? last : null;

  const fail = (reason: string) => command(() => Promise.reject(new Error(reason)));

  const copy = async (isCut: boolean) => {
    const mine: Copied = { sheet: index, area: range, isCut, text: null, book };
    setLast(mine);
    const asked = command((api) => workbookApi.copiedText(api, index, range));
    // El sistema acepta un texto que aún no llega, pero hay que ofrecérselo en la misma tecla.
    const isWritten = writeText(asked);
    const text = await asked;
    const isDone = await isWritten;
    if (text !== null && !isDone) {
      await fail(NOT_COPIED);
    }
    // Si el sistema se quedó con lo de antes, pegar traería otra cosa.
    setLast((now) => (now !== mine ? now : isDone && text !== null ? { ...mine, text } : null));
  };

  /** Pega lo de este libro. */
  const pasteCells = async (from: Copied, kind: PasteKind = "all", turns = false) => {
    if (!from.isCut) {
      await restructure((api) => workbookApi.paste(api, index, range, from, kind, turns));
    } else if (await slowly((api) => workbookApi.cut(api, index, range, from))) {
      setLast(null);
    }
  };

  /** Pega lo que tiene el sistema: si es lo que se copió aquí, con sus fórmulas y formatos. */
  const receive = async (text: string) => {
    if (copied !== null && (copied.text === null || isSameText(copied.text, text))) {
      await pasteCells(copied);
    } else if (text !== "") {
      await restructure((api) => workbookApi.pasteText(api, index, range, text));
    }
  };

  /** Pegar desde un menú, con el teclado ya en la hoja. */
  const askPaste = async () => {
    // WebKitGTK lo deja con lo que copió esta ventana, y llega como un Ctrl+V. WebView2 solo deja
    // leer el texto, y con permiso.
    if (document.execCommand("paste")) {
      return;
    }
    const text = await navigator.clipboard.readText().catch(() => null);
    // Sin leerlo no se sabe si es lo que se copió aquí: no se pega una copia vieja.
    await (text === null ? fail(NOT_READ) : receive(text));
  };

  const repeat = (isDown: boolean) =>
    restructure((api) => workbookApi.repeat(api, index, range, isDown));

  /** Devuelve si la tecla era de aquí. Ctrl+V no: llega como un pegado del sistema. */
  const press = ({ key, ctrlKey, shiftKey, altKey, metaKey }: Keystroke): boolean => {
    if (key === "Escape" && copied !== null) {
      setLast(null);
      return true;
    }
    if (!ctrlKey || shiftKey || altKey || metaKey) {
      return false;
    }
    switch (key.toLowerCase()) {
      case "c":
      case "x":
        void copy(key.toLowerCase() === "x");
        return true;
      case "d":
      case "j":
        void repeat(key.toLowerCase() === "d");
        return true;
      default:
        return false;
    }
  };

  return {
    copied,
    /** Lo copiado, si es de la hoja a la vista: lleva un borde punteado. */
    marked: copied?.sheet === index ? copied.area : null,
    copy: () => void copy(false),
    cut: () => void copy(true),
    askPaste: () => void askPaste(),
    receive: (text: string) => void receive(text),
    /** Pegado especial de lo copiado en este libro. */
    pasteSpecial: (kind: PasteKind, turns = false) =>
      copied !== null && void pasteCells(copied, kind, turns),
    press,
  };
}

export type Clipboard = ReturnType<typeof useClipboard>;
