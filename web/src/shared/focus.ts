// Quién tiene el teclado cuando hay un cuadro abierto que deja trabajar en la hoja.

/** Lo que lleva un cuadro así: mientras esté en él, la hoja no le quita el teclado. */
export const KEEPS_FOCUS = { "data-keeps-focus": true };

export const isFocusKept = (): boolean =>
  document.activeElement?.closest("[data-keeps-focus]") != null;
