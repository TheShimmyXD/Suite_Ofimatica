import type { Clipboard } from "./useClipboard";

interface Option {
  label: string;
  pick: () => void;
}

/** El pegado especial de lo copiado en este libro; nada si no lo hay. */
export function specialOptions({ copied, pasteSpecial }: Clipboard): Option[] {
  if (copied === null || copied.isCut) {
    // Lo cortado va siempre entero, como en Excel.
    return [];
  }
  return [
    { label: "Pegar valores", pick: () => pasteSpecial("values") },
    { label: "Pegar fórmulas", pick: () => pasteSpecial("formulas") },
    { label: "Pegar formato", pick: () => pasteSpecial("formats") },
    { label: "Pegar traspuesto", pick: () => pasteSpecial("all", true) },
  ];
}

/** Lo del portapapeles en el menú del clic derecho. */
export function clipboardOptions(clipboard: Clipboard): Option[] {
  return [
    { label: "Cortar", pick: clipboard.cut },
    { label: "Copiar", pick: clipboard.copy },
    { label: "Pegar", pick: clipboard.askPaste },
    ...specialOptions(clipboard),
  ];
}
