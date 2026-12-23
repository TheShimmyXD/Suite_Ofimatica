// Los argumentos de la función donde está el cursor, con el que se escribe marcado.
import type { FormulaHelps } from "../../api/types";
import { isFormula } from "./fixing";
import { contextAt } from "./formulaContext";

export interface Hint {
  name: string;
  /** Una por cada manera de escribir la función. at es el argumento del cursor; -1 si sobra. */
  forms: { parts: string[]; at: number }[];
}

export function hintAt(text: string, caret: number, helps: FormulaHelps): Hint | null {
  if (!isFormula(text)) {
    return null;
  }
  // En un paréntesis suelto se sigue en la función que lo contiene.
  const call = contextAt(text, caret)
    .calls.filter(({ name }) => name !== "")
    .at(-1);
  const wanted = call?.name.toUpperCase();
  const found = helps.functions.find(({ name, english }) => name === wanted || english === wanted);
  if (call === undefined || found === undefined) {
    return null;
  }
  const forms = found.forms.map((parts) => ({ parts, at: positionOf(parts, call.argument) }));
  return { name: call.name.toUpperCase(), forms };
}

function positionOf(parts: string[], argument: number): number {
  if (argument < parts.length && parts[argument] !== "...") {
    return argument;
  }
  // Los puntos suspensivos son todos los que siguen.
  return parts.at(-1) === "..." ? parts.length - 1 : -1;
}
