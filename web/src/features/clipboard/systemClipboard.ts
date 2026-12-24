// El portapapeles del sistema.

/** Lo deja en el portapapeles cuando llegue. false si el sistema no lo admitió o no hubo texto. */
export async function writeText(coming: Promise<string | null>): Promise<boolean> {
  const blob = coming.then((text) => {
    if (text === null) {
      throw new Error("Sin texto que copiar");
    }
    return new Blob([text], { type: "text/plain" });
  });
  try {
    await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
    return true;
  } catch {
    return false;
  }
}

/** Cada sistema devuelve el salto de línea a su manera. */
const plain = (text: string) => text.replace(/\r\n?/g, "\n").replace(/\n$/, "");

export const isSameText = (one: string, other: string): boolean => plain(one) === plain(other);
