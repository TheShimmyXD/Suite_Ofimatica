// Lo que la ventana pide de archivos: libro nuevo, guardar como, recientes, copias y respaldo.
import { request } from "./client";
import type { ApiSession, BookView, Edited, TextFormat } from "./types";

/** Un libro abierto hace poco. when es hora local, en ISO 8601. */
export interface RecentFile {
  path: string;
  name: string;
  folder: string;
  when: string;
}

/** Un libro con cambios sin guardar de una sesión que se cerró de golpe. */
export interface LostBook {
  key: string;
  name: string;
  folder: string;
  when: string;
}

export interface KnownFiles {
  recent: RecentFile[];
  lost: LostBook[];
}

export interface Backup {
  name: string;
  when: string;
}

const FILES = "/files";

export const filesApi = {
  list: (session: ApiSession) => request<KnownFiles>(session, "", undefined, FILES),
  recover: (session: ApiSession, key: string) =>
    request<BookView>(session, "/recover", { key }, FILES),
  /** Borra para siempre una copia. Devuelve las que quedan. */
  discard: (session: ApiSession, key: string) =>
    request<KnownFiles>(session, "/discard", { key }, FILES),
  /** Un libro nuevo, que no tiene archivo hasta Guardar como. */
  create: (session: ApiSession) => request<BookView>(session, "/new", {}),
  /** Abre un CSV que está escrito así, sin buscarlo. */
  openText: (session: ApiSession, path: string, text: TextFormat) =>
    request<BookView>(session, "/open", { path, text }),
  /**
   * El diálogo de guardar ya preguntó si se pisa el archivo que haya en path. Con text, o con
   * nombre de CSV, solo guarda sheet, la hoja a la vista.
   */
  saveAs: (session: ApiSession, path: string, sheet: number, text: TextFormat | null = null) =>
    request<BookView>(session, "/save-as", { path, sheet, text }),
  /** Se va a cerrar sin guardar, a sabiendas: no se ofrecerá recuperarlo. */
  discardChanges: (session: ApiSession) => request<object>(session, "/discard-changes", {}),
  backup: async (session: ApiSession) =>
    (await request<{ backup: Backup | null }>(session, "/backup")).backup,
  /** Trae al libro abierto lo de su respaldo, sin guardarlo. sheet es la hoja a la vista. */
  restoreBackup: (session: ApiSession, sheet: number) =>
    request<Edited>(session, "/backup/restore", { sheet }),
};
