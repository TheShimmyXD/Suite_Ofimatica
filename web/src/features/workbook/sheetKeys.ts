/** Una clave por hoja, que sigue siendo la suya aunque cambie de posición o de nombre. */

/** Por nombre de hoja. Guarda también las que se quitaron: al deshacer, vuelven con la suya. */
export type SheetKeys = ReadonlyMap<string, string>;

/**
 * Las claves tras un cambio. before y after son los nombres de todas las hojas, también las
 * ocultas. Si se fue un nombre y llegó otro, la hoja es la misma.
 */
export function keysAfter(
  keys: SheetKeys,
  before: string[],
  after: string[],
  create: () => string,
): SheetKeys {
  const next = new Map(keys);
  const gone = before.filter((name) => !after.includes(name));
  const fresh = after.filter((name) => !before.includes(name));
  const own = gone.length === 1 && fresh.length === 1 ? keys.get(gone[0]) : undefined;
  if (own !== undefined) {
    next.delete(gone[0]);
    next.set(fresh[0], own);
  }
  for (const name of after) {
    if (!next.has(name)) {
      next.set(name, create());
    }
  }
  return next;
}
