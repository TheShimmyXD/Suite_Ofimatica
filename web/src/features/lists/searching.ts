// El cuadro "Buscar" de la flecha de un filtro. Sin React. Medido en excel_filter_search.json.
import { branchesOf, type Leaf } from "./valueTree";

const isWild = (text: string): boolean => /[*?]/.test(text.replace(/~./g, ""));
// Una ~ solo le quita su significado a lo que sigue.
const plain = (text: string): string => text.replace(/~(.?)/g, "$1");
const quoted = (text: string): string => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Si un texto es lo buscado: lo contiene o, con comodines, lo cumple entero. */
function testOf(search: string): (label: string) => boolean {
  if (!isWild(search)) {
    const wanted = plain(search).toLowerCase();
    return (label) => label.toLowerCase().includes(wanted);
  }
  const parts = search.match(/~.|[^~]|~$/gs) ?? [];
  const pattern = parts.map((part) =>
    part === "*" ? ".*" : part === "?" ? "." : quoted(plain(part)),
  );
  const whole = new RegExp(`^${pattern.join("")}$`, "is");
  return (label) => whole.test(label);
}

/**
 * Los valores encontrados, por lo que se ve en su renglón. En una fecha se miran por separado su
 * año, su mes, su día y su hora: si uno lo es, va con todo lo que tiene dentro.
 */
export function foundLeaves(leaves: Leaf[], search: string): Leaf[] {
  const isFound = testOf(search);
  const found = new Set<Leaf>();
  for (const { label, first, end } of branchesOf(leaves)) {
    if (isFound(label)) {
      leaves.slice(first, end).forEach((leaf) => found.add(leaf));
    }
  }
  return leaves.filter((leaf) => found.has(leaf));
}

/**
 * Las marcas al aceptar una búsqueda: solo lo encontrado que quedó marcado o, si se agrega al
 * filtro, también lo que ya lo estaba.
 */
export function acceptedMarks(
  before: boolean[],
  found: Leaf[],
  marks: boolean[],
  adds: boolean,
): boolean[] {
  const next = before.map((mark) => adds && mark);
  for (const { id } of found) {
    next[id] ||= marks[id];
  }
  return next;
}
