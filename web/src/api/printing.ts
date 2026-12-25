// Lo que la ventana pide para imprimir (app/printing_desk.py).
import { request, requestBytes } from "./client";
import type { ApiSession, Edited } from "./types";

/** En pulgadas. header y footer van del borde del papel al encabezado y al pie. */
export interface Margins {
  left: number;
  right: number;
  top: number;
  bottom: number;
  header: number;
  footer: number;
}

/** fit son las páginas de ancho y de alto; 0, las que hagan falta. null usa la escala. */
export interface PageSettings {
  paper: number;
  is_landscape: boolean;
  scale: number;
  fit: [number, number] | null;
  margins: Margins;
}

/** scale es con la que sale, ya con el ajuste a páginas. */
export interface SheetPages {
  sheet: number;
  pages: number;
  scale: number;
}

export interface Printer {
  name: string;
  is_ready: boolean;
  is_default: boolean;
}

/** Qué hojas; null son todas las que están a la vista. */
export type Sheets = number[] | null;

const PRINTING = "/printing";

export const printingApi = {
  settings: (session: ApiSession, sheet: number) =>
    request<PageSettings>(session, `/sheets/${sheet}/settings`, undefined, PRINTING),
  setSettings: (session: ApiSession, sheet: number, settings: PageSettings) =>
    request<Edited>(session, `/sheets/${sheet}/settings`, settings, PRINTING),
  pages: async (session: ApiSession, sheets: Sheets) =>
    (await request<{ sheets: SheetPages[] }>(session, "/pages", { sheets }, PRINTING)).sheets,
  /** Una página en PDF, contando desde 1 entre las de todas esas hojas. */
  preview: (session: ApiSession, sheets: Sheets, page: number) =>
    requestBytes(session, "/preview", { sheets, page }, PRINTING),
  printers: async (session: ApiSession) =>
    (await request<{ printers: Printer[] }>(session, "/printers", undefined, PRINTING)).printers,
  print: (session: ApiSession, printer: string, copies: number, sheets: Sheets) =>
    request<{ printer: string; pages: number }>(
      session,
      "/print",
      { printer, copies, sheets },
      PRINTING,
    ),
  exportPdf: (session: ApiSession, path: string, sheets: Sheets) =>
    request<{ name: string; pages: number }>(session, "/pdf", { path, sheets }, PRINTING),
};
