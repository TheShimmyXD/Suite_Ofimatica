// Las condiciones que ofrece la flecha de un filtro. "Contiene" y las suyas no existen en el
// archivo: son "igual a" con comodines. Sin React.
import type { Comparison, Condition } from "../../api/lists";

interface Kind {
  label: string;
  comparison: Comparison;
  /** Lo que se le pone al texto delante y detrás. */
  before: "" | "*";
  after: "" | "*";
}

const kind = (label: string, comparison: Comparison, before: "" | "*" = "", after = before) => ({
  ...{ label, comparison, before, after },
});

export const KINDS = {
  equal: kind("es igual a", "equal"),
  not_equal: kind("no es igual a", "notEqual"),
  greater: kind("es mayor que", "greaterThan"),
  greater_or_equal: kind("es mayor o igual a", "greaterThanOrEqual"),
  less: kind("es menor que", "lessThan"),
  less_or_equal: kind("es menor o igual a", "lessThanOrEqual"),
  begins: kind("comienza por", "equal", "", "*"),
  not_begins: kind("no comienza por", "notEqual", "", "*"),
  ends: kind("termina con", "equal", "*", ""),
  not_ends: kind("no termina con", "notEqual", "*", ""),
  contains: kind("contiene", "equal", "*"),
  not_contains: kind("no contiene", "notEqual", "*"),
} satisfies Record<string, Kind>;

export type KindName = keyof typeof KINDS;

/** Una condición como se ve en el cuadro. */
export interface Line {
  kind: KindName;
  text: string;
}

export const KIND_NAMES = Object.keys(KINDS) as KindName[];
// Primero las que llevan más comodines: "*a*" también termina en "*".
const BY_STARS = [...KIND_NAMES].sort((one, other) => starsOf(other) - starsOf(one));
// Un comodín suelto en medio: el texto se deja como está.
const PLAIN = /^(?:[^*?~]|~.)+$/;

function starsOf(name: KindName): number {
  return KINDS[name].before.length + KINDS[name].after.length;
}

export function conditionOf({ kind: name, text }: Line): Condition {
  const { comparison, before, after } = KINDS[name];
  return { comparison, text: before + text + after };
}

export function lineOf({ comparison, text }: Condition): Line {
  for (const name of BY_STARS) {
    const { comparison: own, before, after } = KINDS[name];
    const inner = text.slice(before.length, text.length - after.length);
    const isMade = text === before + inner + after && (starsOf(name) === 0 || PLAIN.test(inner));
    if (own === comparison && isMade) {
      return { kind: name, text: inner };
    }
  }
  return { kind: "equal", text };
}
