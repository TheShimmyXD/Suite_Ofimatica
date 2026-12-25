import { save as askWhereToSave } from "@tauri-apps/plugin-dialog";
import { useCallback, useRef, useState } from "react";
import { printingApi, type PageSettings, type Printer, type Sheets } from "../../api/printing";
import type { ApiSession } from "../../api/types";
import type { CellEditing } from "../workbook/useCellEditing";
import type { Workbook } from "../workbook/useWorkbook";

export type Scope = "sheet" | "book";

/** Lo que se ve. count son las páginas de lo elegido, y page, la que se muestra, desde 1. */
interface Shown {
  sheet: number;
  scope: Scope;
  settings: PageSettings;
  count: number;
  page: number;
  /** null si no hay nada que imprimir. */
  raw: Uint8Array | null;
}

const sheetsOf = (scope: Scope, sheet: number): Sheets => (scope === "book" ? null : [sheet]);
const pdfPath = (path: string) => `${path.replace(/\.[^./\\]*$/, "")}.pdf`;

/** La pantalla de imprimir: qué sale, cómo se ve y a dónde va. */
export function usePrinting(workbook: Workbook, editing: CellEditing) {
  const { book, sheet, command, change } = workbook;
  const [shown, setShown] = useState<Shown | null>(null);
  const [printers, setPrinters] = useState<Printer[]>([]);
  const [printer, setPrinter] = useState("");
  const [isBusy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  // Lo último que se pidió: una página que tarda no tapa a la siguiente.
  const asked = useRef(0);

  const load = useCallback(
    async (api: ApiSession, index: number, scope: Scope, page: number, turn: number) => {
      const sheets = sheetsOf(scope, index);
      const [settings, found] = await Promise.all([
        printingApi.settings(api, index),
        printingApi.pages(api, sheets),
      ]);
      const count = found.reduce((sum, { pages }) => sum + pages, 0);
      const kept = Math.min(Math.max(page, 1), Math.max(count, 1));
      const raw = count > 0 ? await printingApi.preview(api, sheets, kept) : null;
      if (turn === asked.current) {
        setShown({ sheet: index, scope, settings, count, page: kept, raw });
      }
    },
    [],
  );

  /** Una orden de esta pantalla. false si no se pudo: el motivo queda a la vista. */
  const run = async (order: (api: ApiSession, turn: number) => Promise<unknown>) => {
    asked.current += 1;
    const turn = asked.current;
    setBusy(true);
    setNotice(null);
    const done = await command(async (api) => {
      await order(api, turn);
      return true;
    });
    if (turn === asked.current) {
      setBusy(false);
    }
    return done ?? false;
  };

  const close = () => {
    asked.current += 1;
    setBusy(false);
    setShown(null);
  };

  const open = async () => {
    if (!sheet || !(await editing.finish())) {
      return;
    }
    await run(async (api, turn) => {
      const [found] = await Promise.all([
        printingApi.printers(api),
        load(api, sheet.index, "sheet", 1, turn),
      ]);
      setPrinters(found);
      // Se sigue con la que ya se eligió, si todavía está.
      setPrinter((now) => {
        const known = found.some(({ name }) => name === now);
        return known ? now : ((found.find((one) => one.is_default) ?? found[0])?.name ?? "");
      });
    });
  };

  const setSettings = async (settings: PageSettings) => {
    if (shown === null) {
      return;
    }
    const { sheet: index, scope, page } = shown;
    // El menú cambia ya; si no se puede, vuelve a lo que tiene la hoja.
    setShown({ ...shown, settings });
    asked.current += 1;
    const turn = asked.current;
    setBusy(true);
    setNotice(null);
    const done = await change((api) => printingApi.setSettings(api, index, settings));
    if (turn !== asked.current) {
      return;
    }
    if (done === null) {
      setShown(shown);
      setBusy(false);
      return;
    }
    await run((api, next) => load(api, index, scope, page, next));
  };

  const show = (scope: Scope, page: number) =>
    shown && run((api, turn) => load(api, shown.sheet, scope, page, turn));

  const print = async (copies: number) => {
    if (shown === null) {
      return;
    }
    const sheets = sheetsOf(shown.scope, shown.sheet);
    if (await run((api) => printingApi.print(api, printer, copies, sheets))) {
      // Como Excel: al mandar a imprimir vuelve a la hoja.
      close();
    }
  };

  const exportPdf = async () => {
    if (shown === null || book === null) {
      return;
    }
    const target = await askWhereToSave({
      title: "Exportar a PDF",
      defaultPath: pdfPath(book.path),
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (target === null) {
      return;
    }
    const path = target.toLowerCase().endsWith(".pdf") ? target : `${target}.pdf`;
    const sheets = sheetsOf(shown.scope, shown.sheet);
    let said = "";
    const done = await run(async (api) => {
      const { name, pages } = await printingApi.exportPdf(api, path, sheets);
      said = `Se guardó ${name}, con ${pages === 1 ? "1 página" : `${pages} páginas`}.`;
    });
    if (done) {
      setNotice(said);
    }
  };

  return {
    ...{ shown, printers, printer, isBusy, notice, open, close, setPrinter, setSettings },
    ...{ print, exportPdf },
    setScope: (scope: Scope) => void show(scope, 1),
    setPage: (page: number) => void (shown && show(shown.scope, page)),
  };
}

export type Printing = ReturnType<typeof usePrinting>;
