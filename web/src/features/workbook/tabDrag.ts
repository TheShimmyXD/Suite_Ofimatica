/** A dónde va una pestaña que se arrastra. Sin React. */

export interface TabEdge {
  /** Posición de la hoja en el libro. */
  index: number;
  left: number;
  right: number;
}

// Menos es un clic con la mano poco firme.
export const LEAST_DRAG = 5;

/**
 * Antes de qué hoja queda al soltarla en x. Medido en Excel: antes de la pestaña que esté debajo,
 * sin importar en qué mitad, y a la derecha de todas, después de la última a la vista.
 */
export function placeAt(edges: TabEdge[], x: number): number {
  const under = edges.find((edge) => x < edge.right);
  return under?.index ?? edges[edges.length - 1].index + 1;
}

/** Si dejarla antes de esa hoja la cambia de lugar. */
export const isMove = (index: number, before: number): boolean =>
  before !== index && before !== index + 1;
