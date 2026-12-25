// Lo que la ventana sabe de una hoja protegida (app/sheet_layout.py), y cómo se le quita.
import { request } from "./client";
import type { ApiSession, Area, Edited } from "./types";

export interface SheetProtection {
  selects_locked: boolean;
  selects_free: boolean;
  /** Todas las celdas que se pueden editar, sin repetir. No cambia mientras siga protegida. */
  free: Area[];
  /** Lo que se dice al escribir en las demás. */
  why: string;
}

export const protectionApi = {
  unprotect: (session: ApiSession, sheet: number, password: string) =>
    request<Edited>(session, `/sheets/${sheet}/unprotect`, { password }),
};
