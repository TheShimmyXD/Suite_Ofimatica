// Lo que la ventana pide de la validación de datos de una celda (app/validation.py).
import { cellName } from "../shared/references";
import { request } from "./client";
import type { ApiSession, Edited } from "./types";

/** El aviso de un valor que la regla de su celda no admite. notice solo informa: lo pone la ventana. */
export interface AlertView {
  severity: "stop" | "warning" | "information" | "notice";
  title: string;
  text: string;
}

/** Lo que se muestra al elegir la celda: la flecha de su lista y su mensaje. */
export interface CellRule {
  has_list: boolean;
  title: string;
  text: string;
}

/** Los elementos de la lista, cuál tiene puesto la celda y, si no se muestra, por qué. */
export interface Choices {
  items: string[];
  picked: number;
  note: string | null;
}

export const validationApi = {
  choices: (session: ApiSession, sheet: number, row: number, column: number) =>
    request<Choices>(session, `/sheets/${sheet}/choices?cell=${cellName(row, column)}`),
  /** Escribe en la celda un elemento de su lista: queda el valor de donde sale, no lo que se ve. */
  pick: (session: ApiSession, sheet: number, row: number, column: number, item: string) =>
    request<Edited>(session, `/sheets/${sheet}/choices`, { row, column, item }),
};
