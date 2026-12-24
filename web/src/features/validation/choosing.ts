// La lista de una celda: qué se ofrece al escribir y cómo se mueve lo marcado. Sin React.
// Medido en Excel: "listas" de tests/fixtures/excel_validation.json.

// Lo que baja AvPág: se ven 12.
const PAGE = 11;
const STEPS: Record<string, number | undefined> = {
  ArrowDown: 1,
  ArrowRight: 1,
  ArrowUp: -1,
  ArrowLeft: -1,
  PageDown: PAGE,
  PageUp: -PAGE,
  Home: -Infinity,
  End: Infinity,
};
const IN_WORD = /[\p{L}\p{N}]/u;

/** A cuál lleva esa tecla, sin salirse de la lista; null si no la mueve. */
export function markedAfter(key: string, picked: number, count: number): number | null {
  const step = STEPS[key];
  return step === undefined ? null : Math.min(Math.max(picked + step, 0), count - 1);
}

/** Los elementos con una palabra que empieza por lo escrito, sin mirar mayúsculas. */
export function offered(items: string[], text: string): string[] {
  const wanted = text.toLowerCase();
  return wanted === "" ? [] : items.filter((item) => startsAWord(item.toLowerCase(), wanted));
}

function startsAWord(item: string, wanted: string): boolean {
  let at = item.indexOf(wanted);
  while (at > 0 && IN_WORD.test(item[at - 1])) {
    at = item.indexOf(wanted, at + 1);
  }
  return at >= 0;
}
