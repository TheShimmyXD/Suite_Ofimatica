import { useEffect, useMemo, useState } from "react";
import { workbookApi } from "../../api/client";
import type { FormulaHelps } from "../../api/types";
import { hintAt, type Hint } from "./argumentHint";
import type { Draft } from "./drafting";
import { isFormula } from "./fixing";
import { suggest, type Suggestion } from "./suggesting";
import type { Workbook } from "./useWorkbook";

/** Lo que se muestra junto a una fórmula mientras se escribe. */
export interface ShownHelps {
  list: Suggestion | null;
  hint: Hint | null;
}

/** La lista que se abre al escribir y los argumentos de la función donde está el cursor. */
export function useFormulaHelps(workbook: Workbook, draft: Draft | null) {
  const { book, revision, ask } = workbook;
  const [found, setFound] = useState<{ of: string; helps: FormulaHelps } | null>(null);

  // Los nombres y las tablas cambian con el libro: se piden al empezar una fórmula.
  const wanted = `${book?.path}:${revision}`;
  const isNeeded = draft !== null && isFormula(draft.text) && found?.of !== wanted;
  useEffect(() => {
    if (!isNeeded) {
      return;
    }
    let gone = false;
    void ask(workbookApi.helps).then((helps) => {
      if (helps !== null && !gone) {
        setFound({ of: wanted, helps });
      }
    });
    return () => {
      gone = true;
    };
  }, [isNeeded, wanted, ask]);

  // Mientras llegan las nuevas valen las anteriores.
  const all = found?.helps ?? null;
  const listOf = (now: Draft): Suggestion | null =>
    all !== null && now.listAt === now.caret.end && now.caret.start === now.caret.end
      ? suggest(now.text, now.caret.end, all, now)
      : null;

  const shown = useMemo<ShownHelps>(
    () => ({
      list: draft && listOf(draft),
      hint: draft && all && hintAt(draft.text, draft.caret.end, all),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [all, draft?.text, draft?.caret, draft?.listAt],
  );
  return { helps: shown, listOf };
}
