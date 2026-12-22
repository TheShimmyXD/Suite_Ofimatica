// El único lugar que habla con el Python.
import { columnLetters } from "../shared/references";
import type {
  ApiSession,
  Area,
  BookView,
  CellView,
  CurrentBook,
  SheetLayout,
  StyleView,
} from "./types";

/** Un error de la API, ya en español para la pantalla. */
export class ApiError extends Error {}

const STATUS_MESSAGES: Record<number, string> = {
  401: "La API rechazó el token de esta sesión.",
  403: "La API rechazó el origen de la ventana.",
};

async function errorFor(response: Response): Promise<ApiError> {
  const known = STATUS_MESSAGES[response.status];
  if (known !== undefined) {
    return new ApiError(known);
  }
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") {
      return new ApiError(body.detail);
    }
  } catch {
    // Sin cuerpo JSON: queda el mensaje por código.
  }
  return new ApiError(`La API respondió con el código ${response.status}.`);
}

async function request<T>(session: ApiSession, path: string, body?: unknown): Promise<T> {
  if (session.port === null) {
    throw new ApiError(session.error ?? "La API de Python no está lista.");
  }
  const headers = new Headers({ Authorization: `Bearer ${session.token}` });
  const init: RequestInit = { headers };
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
    init.method = "POST";
    init.body = JSON.stringify(body);
  }
  const response = await fetch(`http://127.0.0.1:${session.port}/api/workbook${path}`, init);
  if (!response.ok) {
    throw await errorFor(response);
  }
  return (await response.json()) as T;
}

export const workbookApi = {
  current: (session: ApiSession) => request<CurrentBook>(session, ""),
  open: (session: ApiSession, path: string) => request<BookView>(session, "/open", { path }),
  /** Pone al día las fórmulas; devuelve en qué hojas cambió algo. */
  recalculate: async (session: ApiSession) =>
    (await request<{ sheets: number[] }>(session, "/recalculate", {})).sheets,
  styles: async (session: ApiSession) =>
    (await request<{ styles: StyleView[] }>(session, "/styles")).styles,
  layout: (session: ApiSession, sheet: number) => request<SheetLayout>(session, `/sheets/${sheet}`),
  cells: async (session: ApiSession, sheet: number, area: Area) => {
    const first = `${columnLetters(area.left)}${area.top}`;
    const last = `${columnLetters(area.right)}${area.bottom}`;
    const path = `/sheets/${sheet}/cells?area=${first}:${last}`;
    return (await request<{ cells: CellView[] }>(session, path)).cells;
  },
};
