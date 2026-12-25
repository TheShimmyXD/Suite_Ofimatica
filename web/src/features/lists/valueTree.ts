// La lista de valores de una flecha: su árbol de fechas, sus marcas y lo que se filtra con ellas.
// Sin React. Medida en tests/fixtures/excel_filter_lists.json.
import type { ChosenValues, FilterValues } from "../../api/lists";

export const BLANKS = "(Vacías)";

const MONTHS = [
  ...["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio"],
  ...["agosto", "septiembre", "octubre", "noviembre", "diciembre"],
];

/** Un valor que se puede marcar. id es su lugar en la lista entera y en las marcas. */
export interface Leaf {
  id: number;
  /** Solo si es una fecha. */
  date: number[] | null;
  /** null en las vacías. */
  text: string | null;
}

/** Un renglón: un valor, o un año, un mes, un día o una hora con lo que tiene dentro. */
export interface Branch {
  /** No se repite, tampoco al buscar. */
  key: string;
  depth: number;
  label: string;
  /** Los valores de la lista que tiene, desde first hasta antes de end. */
  first: number;
  end: number;
  isLeaf: boolean;
}

/** all y none se ven como una casilla marcada y una vacía; some, a medias. */
export type Mark = "all" | "some" | "none";

export const leavesOf = ({ dates, texts, blanks }: FilterValues): Leaf[] =>
  [
    ...dates.map(({ parts }) => ({ date: parts, text: null })),
    ...texts.map(({ text }) => ({ date: null, text })),
    ...(blanks === null ? [] : [{ date: null, text: null }]),
  ].map((leaf, id) => ({ id, ...leaf }));

/** Las marcas con las que llega, una por valor. */
export const marksOf = ({ dates, texts, blanks }: FilterValues): boolean[] => [
  ...[...dates, ...texts].map((item) => item.is_marked),
  ...(blanks === null ? [] : [blanks]),
];

function partLabel(depth: number, part: number): string {
  if (depth === 0) {
    return String(part);
  }
  if (depth === 1) {
    return MONTHS[part - 1];
  }
  const digits = String(part).padStart(2, "0");
  return depth < 4 ? digits : `:${digits}`;
}

/** Todos los renglones de esos valores. Las fechas llegan ordenadas: lo de un año va seguido. */
export function branchesOf(leaves: Leaf[]): Branch[] {
  const branches: Branch[] = [];
  // El año, el mes, el día... que siguen abiertos.
  let open: Branch[] = [];
  leaves.forEach(({ id, date, text }, place) => {
    if (date === null) {
      const [key, label] = [`v${id}`, text ?? BLANKS];
      branches.push({ key, depth: 0, label, first: place, end: place + 1, isLeaf: true });
      return;
    }
    date.forEach((part, depth) => {
      const key = `d${date.slice(0, depth + 1).join("-")}`;
      if (open[depth]?.key === key) {
        open[depth].end = place + 1;
        return;
      }
      const isLeaf = depth === date.length - 1;
      const label = partLabel(depth, part);
      const branch = { key, depth, label, first: place, end: place + 1, isLeaf };
      open = [...open.slice(0, depth), branch];
      branches.push(branch);
    });
  });
  return branches;
}

/** Los renglones que se ven con esos abiertos. */
export function visibleBranches(branches: Branch[], opened: ReadonlySet<string>): Branch[] {
  // Hasta qué profundidad se ve; lo de más adentro está en un renglón cerrado.
  let limit = 0;
  return branches.filter(({ key, depth }) => {
    if (depth > limit) {
      return false;
    }
    limit = opened.has(key) ? depth + 1 : depth;
    return true;
  });
}

type Span = Pick<Branch, "first" | "end">;

export function markOf(leaves: Leaf[], marks: boolean[], { first, end }: Span): Mark {
  const start = marks[leaves[first]?.id];
  for (let i = first + 1; i < end; i++) {
    if (marks[leaves[i].id] !== start) {
      return "some";
    }
  }
  return start ? "all" : "none";
}

/** Marca todo lo de un renglón; si ya lo estaba, lo desmarca. */
export function toggled(leaves: Leaf[], marks: boolean[], span: Span): boolean[] {
  const next = [...marks];
  const mark = markOf(leaves, marks, span) !== "all";
  for (const { id } of leaves.slice(span.first, span.end)) {
    next[id] = mark;
  }
  return next;
}

/**
 * Lo que se filtra con esas marcas; null si están todas, que es no filtrar. leaves es la lista
 * entera: un año con todo marcado va solo, y así entran también sus fechas que no se ven.
 */
export function chosenValues(leaves: Leaf[], marks: boolean[]): ChosenValues | null {
  if (leaves.every(({ id }) => marks[id])) {
    return null;
  }
  const chosen: ChosenValues = { texts: [], has_blanks: false, dates: [] };
  let covered = 0;
  for (const branch of branchesOf(leaves)) {
    if (branch.first < covered || markOf(leaves, marks, branch) !== "all") {
      continue;
    }
    covered = branch.end;
    const { date, text } = leaves[branch.first];
    if (date !== null) {
      chosen.dates.push(date.slice(0, branch.depth + 1));
    } else if (text !== null) {
      chosen.texts.push(text);
    } else {
      chosen.has_blanks = true;
    }
  }
  return chosen;
}
