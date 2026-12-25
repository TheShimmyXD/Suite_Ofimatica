import { useState } from "react";
import { ProtectedSheet, workbookApi } from "../../api/client";
import type { ApiSession, Area, BookView, Edited, FillKind, PasteKind } from "../../api/types";
import { whyLocked } from "../protection/freeCells";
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
  /** Cuántas veces se había escrito: escribir o borrar lo suelta, como en Excel. */
  writes: number;
}

/** De dónde sale el formato que se está copiando. stays: hasta oprimir Escape. */
interface Brush {
  sheet: number;
  area: Area;
  book: BookView | null;
  stays: boolean;
}

/** El último relleno, mientras nada más cambie: se puede hacer de otro modo. */
export interface Filled {
  sheet: number;
  source: Area;
  target: Area;
  kind: FillKind;
  revision: number;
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
  const { ground, selection, restructure, writes } = editing;
  const range = ground ? fullRange(ground, selection, editing.range) : editing.range;
  const index = sheet?.index ?? -1;
  const [last, setLast] = useState<Copied | null>(null);
  const copied = last?.book === book && last.writes === writes ? last : null;
  const [lastBrush, setBrush] = useState<Brush | null>(null);
  const brush = lastBrush !== null && lastBrush.book === book ? lastBrush : null;
  const [lastFill, setFilled] = useState<Filled | null>(null);
  const { revision } = workbook;
  const filled = lastFill?.revision === revision && lastFill.sheet === index ? lastFill : null;

  const fail = (reason: string) => command(() => Promise.reject(new Error(reason)));

  const copy = async (isCut: boolean) => {
    const why = isCut && ground ? whyLocked(ground, range) : null;
    if (why !== null) {
      await command(() => Promise.reject(new ProtectedSheet(why)));
      return;
    }
    const mine: Copied = { sheet: index, area: range, isCut, text: null, book, writes };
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

  /** Pega lo de este libro. false si no se pudo. */
  const pasteCells = async (from: Copied, kind: PasteKind = "all", turns = false) => {
    if (!from.isCut) {
      return restructure((api) => workbookApi.paste(api, index, range, from, kind, turns));
    }
    const isDone = await slowly((api) => workbookApi.cut(api, index, range, from));
    if (isDone) {
      setLast(null);
    }
    return isDone;
  };

  /** Enter pega y suelta lo copiado. */
  const pasteOnce = async (from: Copied) => {
    if (await pasteCells(from)) {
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
    if (document.activeElement instanceof HTMLTextAreaElement && document.execCommand("paste")) {
      return;
    }
    const text = await navigator.clipboard.readText().catch(() => null);
    // Sin leerlo no se sabe si es lo que se copió aquí: no se pega una copia vieja.
    await (text === null ? fail(NOT_READ) : receive(text));
  };

  /** Oprimir el botón otra vez lo suelta. */
  const startBrush = (stays: boolean) =>
    setBrush(brush !== null && !stays ? null : { sheet: index, area: range, book, stays });

  /** Pone el formato copiado en lo que se acaba de elegir. */
  const applyBrush = () => {
    if (brush === null) {
      return;
    }
    if (!brush.stays) {
      setBrush(null);
    }
    void restructure((api) => workbookApi.brush(api, index, range, brush));
  };

  const fill = async (source: Area, target: Area, kind: FillKind, revision: number) => {
    const order = (api: ApiSession) => workbookApi.fill(api, index, source, target, kind);
    if (await restructure(order)) {
      setFilled({ sheet: index, source, target, kind, revision });
    }
  };

  /** Doble clic en el controlador. Sin nada al lado, no hace nada. */
  const fillBelow = async () => {
    let target: Area | null = null;
    const isDone = await restructure(async (api) => {
      const edited = await workbookApi.fillBelow(api, index, range);
      target = edited.area;
      return edited;
    });
    if (isDone && target !== null) {
      setFilled({ sheet: index, source: range, target, kind: "normal", revision: revision + 1 });
    }
  };

  /** Deshace el último relleno y lo hace de otro modo. */
  const refill = async ({ source, target }: Filled, kind: FillKind) => {
    if (await editing.undo()) {
      await fill(source, target, kind, revision + 2);
    }
  };

  const repeat = (isDown: boolean) =>
    restructure((api) => workbookApi.repeat(api, index, range, isDown));

  /** Devuelve si la tecla era de aquí. Ctrl+V no: llega como un pegado del sistema. */
  const press = ({ key, ctrlKey, shiftKey, altKey, metaKey }: Keystroke): boolean => {
    if (key === "Escape" && (copied !== null || brush !== null)) {
      setLast(null);
      setBrush(null);
      return true;
    }
    if (key === "Enter" && copied !== null && !(ctrlKey || shiftKey || altKey || metaKey)) {
      void pasteOnce(copied);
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
    marked: (brush ?? copied)?.sheet === index ? ((brush ?? copied)?.area ?? null) : null,
    brush,
    startBrush,
    applyBrush,
    filled,
    /** isOpposite: con Ctrl. */
    fill: (source: Area, target: Area, isOpposite: boolean) =>
      void fill(source, target, isOpposite ? "opposite" : "normal", revision + 1),
    fillBelow: () => void fillBelow(),
    /** Arrastrar el controlador hacia adentro: borra lo que no está en kept. */
    shrink: (source: Area, kept: Area) =>
      void restructure((api) => workbookApi.shrink(api, index, source, kept)),
    refill: (kind: FillKind) => filled !== null && void refill(filled, kind),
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
