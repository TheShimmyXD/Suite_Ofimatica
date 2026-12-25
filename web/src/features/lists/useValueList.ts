import { useMemo, useState } from "react";
import type { FilterRule, FilterValues } from "../../api/lists";
import { acceptedMarks, foundLeaves } from "./searching";
import {
  branchesOf,
  chosenValues,
  leavesOf,
  markOf,
  marksOf,
  toggled,
  visibleBranches,
  type Leaf,
  type Mark,
} from "./valueTree";

/** Unos valores a la vista, con lo que tienen marcado y los renglones abiertos. */
interface Listed {
  leaves: Leaf[];
  marks: boolean[];
  opened: ReadonlySet<string>;
}

/** Un renglón de la lista, listo para pintarse. */
export interface ValueRow {
  key: string;
  label: string;
  depth: number;
  mark: Mark;
  /** null si no tiene nada dentro. */
  isOpen: boolean | null;
}

const NOTHING: ReadonlySet<string> = new Set();

/** La lista de valores de una flecha mientras se elige: marcas, árbol y cuadro "Buscar". */
export function useValueList(values: FilterValues) {
  const before = useMemo(() => marksOf(values), [values]);
  const [whole, setWhole] = useState<Listed>(() => ({
    leaves: leavesOf(values),
    marks: before,
    opened: NOTHING,
  }));
  const [found, setFound] = useState<Listed | null>(null);
  const [search, setSearch] = useState("");
  const [adds, setAdds] = useState(false);

  const listed = found ?? whole;
  const change = (next: Partial<Listed>) =>
    found === null ? setWhole({ ...whole, ...next }) : setFound({ ...found, ...next });
  const { leaves, marks, opened } = listed;
  const branches = useMemo(
    () => visibleBranches(branchesOf(leaves), opened),
    // Marcar no cambia los renglones.
    [leaves, opened],
  );
  const every = { first: 0, end: leaves.length };
  const spanOf = (index: number) => (index === 0 ? every : branches[index - 1]);

  return {
    search,
    seek: (text: string) => {
      setSearch(text);
      if (text === "") {
        setFound(null);
        return;
      }
      const some = foundLeaves(whole.leaves, text);
      const inner = branchesOf(some).filter(({ isLeaf }) => !isLeaf);
      setFound({
        leaves: some,
        marks: before.map(() => true),
        opened: new Set(inner.map(({ key }) => key)),
      });
    },
    adds,
    setAdds,
    /** Con el de "todo", que va primero. Sin valores no hay ninguno. */
    count: leaves.length === 0 ? 0 : branches.length + 1,
    rowAt: (index: number): ValueRow => {
      const mark = markOf(leaves, marks, spanOf(index));
      if (index === 0) {
        const label =
          found === null ? "(Seleccionar todo)" : "(Seleccionar todos los resultados de búsqueda)";
        return { key: "all", label, depth: 0, mark, isOpen: null };
      }
      const { key, label, depth, isLeaf } = branches[index - 1];
      return { key, label, depth, mark, isOpen: isLeaf ? null : opened.has(key) };
    },
    toggle: (index: number) => change({ marks: toggled(leaves, marks, spanOf(index)) }),
    /** Abre o cierra un año, un mes, un día o una hora. */
    unfold: (index: number, isOpen: boolean) => {
      const next = new Set(opened);
      const { key } = branches[index - 1];
      if (isOpen) {
        next.add(key);
      } else {
        next.delete(key);
      }
      change({ opened: next });
    },
    /** El renglón que contiene a ese; -1 si ninguno. */
    parentOf: (index: number): number => {
      const { depth } = branches[index - 1];
      let place = depth === 0 ? -1 : index - 1;
      while (place > 0 && branches[place - 1].depth >= depth) {
        place -= 1;
      }
      return place;
    },
    /** Sin nada marcado no hay qué aceptar. */
    canAccept: leaves.some(({ id }) => marks[id]),
    /** Lo que se filtra con lo marcado; {} si es todo, que es dejar de filtrar. */
    rule: (): FilterRule => {
      const next = found === null ? marks : acceptedMarks(before, leaves, marks, adds);
      const chosen = chosenValues(whole.leaves, next);
      return chosen === null ? {} : { values: chosen };
    },
  };
}

export type ValueList = ReturnType<typeof useValueList>;
