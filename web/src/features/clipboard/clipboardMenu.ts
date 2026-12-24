import type { Clipboard } from "./useClipboard";

/** Lo del portapapeles en el menú del clic derecho. */
export function clipboardOptions({
  copied,
  copy,
  cut,
  askPaste,
  pasteSpecial,
}: Clipboard): { label: string; pick: () => void }[] {
  const options = [
    { label: "Cortar", pick: cut },
    { label: "Copiar", pick: copy },
    { label: "Pegar", pick: askPaste },
  ];
  if (copied === null || copied.isCut) {
    // Lo cortado va siempre entero, como en Excel.
    return options;
  }
  return [
    ...options,
    { label: "Pegar valores", pick: () => pasteSpecial("values") },
    { label: "Pegar fórmulas", pick: () => pasteSpecial("formulas") },
    { label: "Pegar formato", pick: () => pasteSpecial("formats") },
    { label: "Pegar traspuesto", pick: () => pasteSpecial("all", true) },
  ];
}
